import sqlite3
from datetime import datetime, timezone

import pytest
from werkzeug.security import generate_password_hash

import library_app.routes as routes_module
import library_app.services as services_module
from library_app.db import connect_database, get_db, init_db
from library_app.domain import Conflict, Forbidden
from library_app.services import borrow_copy, create_reservation


def _login(client, username: str = "student", password: str = "student123") -> None:
    response = client.post(
        "/auth/login", data={"username": username, "password": password}
    )
    assert response.status_code == 302


def _user_id(app, username: str = "student") -> int:
    with app.app_context():
        return get_db().execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        ).fetchone()["id"]


def _book_without_copies(app):
    with app.app_context():
        return get_db().execute(
            """
            SELECT books.*
            FROM books
            LEFT JOIN copies ON copies.book_id = books.id
            WHERE copies.id IS NULL
            ORDER BY books.id
            LIMIT 1
            """
        ).fetchone()


def _book_with_available_copy(app):
    with app.app_context():
        return get_db().execute(
            """
            SELECT books.id AS book_id, copies.id AS copy_id
            FROM books
            JOIN copies ON copies.book_id = books.id
            WHERE copies.is_active = 1
            ORDER BY books.id, copies.id
            LIMIT 1
            """
        ).fetchone()


def _add_student(app, username: str) -> int:
    with app.app_context():
        connection = get_db()
        user_id = connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'student')",
            (username, generate_password_hash("password")),
        ).lastrowid
        connection.commit()
    return user_id


def _reservation_count(app, book_id: int) -> int:
    with app.app_context():
        return get_db().execute(
            "SELECT COUNT(*) FROM reservations WHERE book_id = ?", (book_id,)
        ).fetchone()[0]


def test_student_reserves_book_without_available_copy(client, app):
    book = _book_without_copies(app)
    _login(client)

    response = client.post(f"/books/{book['id']}/reservations")

    assert response.status_code == 303
    assert response.headers["Location"].endswith(f"/books/{book['id']}")
    with app.app_context():
        reservation = get_db().execute(
            "SELECT * FROM reservations WHERE book_id = ?", (book["id"],)
        ).fetchone()
    assert reservation["user_id"] == _user_id(app)
    assert reservation["status"] == "queued"
    assert reservation["created_at"] == reservation["updated_at"]
    detail = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "预约成功，当前排队位置：1" in detail


def test_available_copy_rejects_reservation_and_suggests_borrowing(client, app):
    target = _book_with_available_copy(app)
    _login(client)

    response = client.post(f"/books/{target['book_id']}/reservations")

    assert response.status_code == 409
    assert "仍有可借副本，请直接借阅" in response.get_data(as_text=True)
    assert _reservation_count(app, target["book_id"]) == 0


def test_duplicate_active_reservation_is_rejected(app):
    book = _book_without_copies(app)
    student_id = _user_id(app)
    with app.app_context():
        create_reservation(app.config["DATABASE"], student_id, book["id"])
        with pytest.raises(Conflict, match="已经在该书目的预约队列"):
            create_reservation(app.config["DATABASE"], student_id, book["id"])

    assert _reservation_count(app, book["id"]) == 1


def test_active_loan_of_same_book_rejects_reservation(app):
    book = _book_without_copies(app)
    student_id = _user_id(app)
    with app.app_context():
        connection = get_db()
        copy_id = connection.execute(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, 'RES-OWN-LOAN', 1)",
            (book["id"],),
        ).lastrowid
        connection.commit()
        borrow_copy(app.config["DATABASE"], student_id, copy_id)

        with pytest.raises(Conflict, match="已经借阅了这本书"):
            create_reservation(app.config["DATABASE"], student_id, book["id"])

    assert _reservation_count(app, book["id"]) == 0


@pytest.mark.parametrize("book_id", [999999, 9223372036854775808])
def test_missing_book_returns_safe_404(client, book_id):
    _login(client)

    response = client.post(f"/books/{book_id}/reservations")

    text = response.get_data(as_text=True)
    assert response.status_code == 404
    assert "书目不存在" in text
    assert "sqlite" not in text.lower()
    assert "traceback" not in text.lower()


def test_reservation_requires_post(client, app):
    book = _book_without_copies(app)
    _login(client)

    response = client.get(f"/books/{book['id']}/reservations")

    assert response.status_code == 405
    assert _reservation_count(app, book["id"]) == 0


def test_anonymous_redirected_admin_forbidden_and_service_rechecks_role(client, app):
    book = _book_without_copies(app)
    assert client.post(f"/books/{book['id']}/reservations").status_code == 302

    _login(client, "admin", "admin123")
    assert client.post(f"/books/{book['id']}/reservations").status_code == 403
    with app.app_context(), pytest.raises(Forbidden):
        create_reservation(
            app.config["DATABASE"], _user_id(app, "admin"), book["id"]
        )
    assert _reservation_count(app, book["id"]) == 0


def test_same_second_queue_uses_reservation_id_as_tiebreaker(app):
    book = _book_without_copies(app)
    first_user = _user_id(app)
    second_user = _add_student(app, "queue-second")
    same_time = datetime(2026, 11, 25, 2, 0, tzinfo=timezone.utc)

    with app.app_context():
        first = create_reservation(
            app.config["DATABASE"], first_user, book["id"], now=same_time
        )
        second = create_reservation(
            app.config["DATABASE"], second_user, book["id"], now=same_time
        )

    assert first.queue_position == 1
    assert second.queue_position == 2
    assert first.reservation_id < second.reservation_id


def test_cancelled_history_does_not_block_new_active_reservation(app):
    book = _book_without_copies(app)
    student_id = _user_id(app)
    with app.app_context():
        first = create_reservation(app.config["DATABASE"], student_id, book["id"])
        connection = get_db()
        connection.execute(
            "UPDATE reservations SET status = 'cancelled' WHERE id = ?",
            (first.reservation_id,),
        )
        connection.commit()
        second = create_reservation(app.config["DATABASE"], student_id, book["id"])

    assert second.reservation_id != first.reservation_id
    assert second.queue_position == 1


def test_active_reservation_unique_index_is_database_backstop(app):
    book = _book_without_copies(app)
    student_id = _user_id(app)
    with app.app_context():
        connection = get_db()
        connection.execute(
            """
            INSERT INTO reservations (
                user_id, book_id, status, created_at, updated_at
            ) VALUES (?, ?, 'queued', '2026-11-25T00:00:00Z', '2026-11-25T00:00:00Z')
            """,
            (student_id, book["id"]),
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO reservations (
                    user_id, book_id, status, created_at, updated_at
                ) VALUES (?, ?, 'held', '2026-11-25T00:00:01Z', '2026-11-25T00:00:01Z')
                """,
                (student_id, book["id"]),
            )


def test_detail_shows_reservation_action_only_when_unavailable_to_student(client, app):
    unavailable = _book_without_copies(app)
    available = _book_with_available_copy(app)
    _login(client)

    unavailable_page = client.get(f"/books/{unavailable['id']}").get_data(
        as_text=True
    )
    available_page = client.get(f"/books/{available['book_id']}").get_data(
        as_text=True
    )
    assert f'action="/books/{unavailable["id"]}/reservations"' in unavailable_page
    assert f'action="/books/{available["book_id"]}/reservations"' not in available_page

    client.post("/auth/logout")
    _login(client, "admin", "admin123")
    admin_page = client.get(f"/books/{unavailable['id']}").get_data(as_text=True)
    assert "/reservations" not in admin_page


def test_write_lock_timeout_becomes_conflict(app):
    book = _book_without_copies(app)
    with app.app_context():
        locker = connect_database(app.config["DATABASE"])
        locker.execute("BEGIN IMMEDIATE")
        try:
            with pytest.raises(Conflict, match="系统正忙"):
                create_reservation(
                    app.config["DATABASE"], _user_id(app), book["id"]
                )
        finally:
            locker.rollback()
            locker.close()
    assert _reservation_count(app, book["id"]) == 0


def test_database_failure_returns_safe_500(monkeypatch, client, app):
    book = _book_without_copies(app)
    _login(client)

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("no such table D:\\private\\reservations")

    monkeypatch.setattr(routes_module, "create_reservation", fail)
    response = client.post(f"/books/{book['id']}/reservations")

    text = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "系统暂时无法读取书目信息" in text
    assert "private" not in text
    assert "no such table" not in text


def test_reservation_service_uses_begin_immediate(monkeypatch, app):
    book = _book_without_copies(app)
    statements: list[str] = []

    def tracked_connect(path):
        connection = connect_database(path)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(services_module, "connect_database", tracked_connect)
    with app.app_context():
        create_reservation(app.config["DATABASE"], _user_id(app), book["id"])

    assert statements[0] == "BEGIN IMMEDIATE"
    assert statements[-1] == "COMMIT"
    assert any("INSERT INTO reservations" in statement for statement in statements)


def test_repeated_init_preserves_reservation(app):
    book = _book_without_copies(app)
    with app.app_context():
        receipt = create_reservation(
            app.config["DATABASE"],
            _user_id(app),
            book["id"],
            now=datetime(2026, 11, 25, tzinfo=timezone.utc),
        )
        init_db()
        init_db()
        row = get_db().execute(
            "SELECT status, created_at FROM reservations WHERE id = ?",
            (receipt.reservation_id,),
        ).fetchone()

    assert tuple(row) == ("queued", "2026-11-25T00:00:00Z")
