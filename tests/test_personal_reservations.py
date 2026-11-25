import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from werkzeug.security import generate_password_hash

import library_app.routes as routes_module
import library_app.services as services_module
from library_app.db import connect_database, get_db
from library_app.domain import Conflict
from library_app.services import cancel_reservation, create_reservation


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
            FROM books LEFT JOIN copies ON copies.book_id = books.id
            WHERE copies.id IS NULL
            ORDER BY books.id LIMIT 1
            """
        ).fetchone()


def _add_student(app, username: str, password: str = "password") -> int:
    with app.app_context():
        connection = get_db()
        user_id = connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'student')",
            (username, generate_password_hash(password)),
        ).lastrowid
        connection.commit()
    return user_id


def _reservation(app, reservation_id: int):
    with app.app_context():
        return get_db().execute(
            "SELECT * FROM reservations WHERE id = ?", (reservation_id,)
        ).fetchone()


def test_personal_reservation_shows_dynamic_queue_position(client, app):
    book = _book_without_copies(app)
    first_user = _add_student(app, "queue-first", "first-password")
    student_id = _user_id(app)
    same_time = datetime(2026, 11, 26, 1, 0, tzinfo=timezone.utc)
    with app.app_context():
        first = create_reservation(
            app.config["DATABASE"], first_user, book["id"], now=same_time
        )
        second = create_reservation(
            app.config["DATABASE"], student_id, book["id"], now=same_time
        )
    _login(client)

    page = client.get("/reservations").get_data(as_text=True)

    assert book["title"] in page
    assert second.created_at in page
    assert f'data-reservation-id="{second.reservation_id}"' in page
    assert "<td>2</td>" in page
    assert f"/reservations/{second.reservation_id}/cancel" in page
    assert f'data-reservation-id="{first.reservation_id}"' not in page
    assert f"/reservations/{first.reservation_id}/cancel" not in page


def test_cancelling_queue_head_updates_next_position(client, app):
    book = _book_without_copies(app)
    first_user = _add_student(app, "head-user", "head-password")
    student_id = _user_id(app)
    same_time = datetime(2026, 11, 26, 1, 0, tzinfo=timezone.utc)
    with app.app_context():
        first = create_reservation(
            app.config["DATABASE"], first_user, book["id"], now=same_time
        )
        second = create_reservation(
            app.config["DATABASE"], student_id, book["id"], now=same_time
        )
        cancel_reservation(
            app.config["DATABASE"],
            first_user,
            first.reservation_id,
            now=same_time + timedelta(hours=1),
        )
    _login(client)

    page = client.get("/reservations").get_data(as_text=True)

    assert f'data-reservation-id="{second.reservation_id}"' in page
    assert "<td>1</td>" in page


def test_student_cancels_own_queued_reservation(client, app):
    book = _book_without_copies(app)
    with app.app_context():
        receipt = create_reservation(
            app.config["DATABASE"], _user_id(app), book["id"]
        )
    _login(client)

    response = client.post(f"/reservations/{receipt.reservation_id}/cancel")

    assert response.status_code == 303
    assert response.headers["Location"].endswith("/reservations")
    stored = _reservation(app, receipt.reservation_id)
    assert stored["status"] == "cancelled"
    assert stored["updated_at"] >= stored["created_at"]
    page = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "预约已取消" in page
    assert "你目前没有有效预约" in page


def test_cancel_time_is_injected_and_normalized(app):
    book = _book_without_copies(app)
    created = datetime(2026, 11, 1, tzinfo=timezone.utc)
    supplied = datetime(
        2026, 11, 26, 9, 0, 0, 999999, tzinfo=timezone(timedelta(hours=8))
    )
    with app.app_context():
        reservation = create_reservation(
            app.config["DATABASE"], _user_id(app), book["id"], now=created
        )
        result = cancel_reservation(
            app.config["DATABASE"],
            _user_id(app),
            reservation.reservation_id,
            now=supplied,
        )

    assert result.cancelled_at == "2026-11-26T01:00:00Z"
    assert _reservation(app, reservation.reservation_id)["updated_at"] == result.cancelled_at


def test_cancel_before_creation_is_rejected_without_state_change(app):
    book = _book_without_copies(app)
    with app.app_context():
        reservation = create_reservation(
            app.config["DATABASE"],
            _user_id(app),
            book["id"],
            now=datetime(2026, 11, 26, 2, 0, tzinfo=timezone.utc),
        )
        with pytest.raises(ValueError, match="不得早于"):
            cancel_reservation(
                app.config["DATABASE"],
                _user_id(app),
                reservation.reservation_id,
                now=datetime(2026, 11, 26, 1, 59, tzinfo=timezone.utc),
            )

    assert _reservation(app, reservation.reservation_id)["status"] == "queued"


def test_held_reservation_is_not_cancelled_by_queued_only_service(app):
    book = _book_without_copies(app)
    with app.app_context():
        reservation = create_reservation(
            app.config["DATABASE"], _user_id(app), book["id"]
        )
        connection = get_db()
        connection.execute(
            "UPDATE reservations SET status = 'held' WHERE id = ?",
            (reservation.reservation_id,),
        )
        connection.commit()

        with pytest.raises(Conflict, match="当前不能取消"):
            cancel_reservation(
                app.config["DATABASE"], _user_id(app), reservation.reservation_id
            )

    assert _reservation(app, reservation.reservation_id)["status"] == "held"


def test_other_student_cannot_cancel_or_see_reservation(client, app):
    book = _book_without_copies(app)
    other_id = _add_student(app, "private-queue")
    with app.app_context():
        reservation = create_reservation(
            app.config["DATABASE"], other_id, book["id"]
        )
    _login(client)

    page = client.get(
        "/reservations", query_string={"user_id": other_id}
    ).get_data(as_text=True)
    response = client.post(f"/reservations/{reservation.reservation_id}/cancel")

    assert "private-queue" not in page
    assert book["title"] not in page
    assert response.status_code == 403
    assert "private-queue" not in response.get_data(as_text=True)
    assert _reservation(app, reservation.reservation_id)["status"] == "queued"


def test_repeated_cancel_is_conflict_and_keeps_terminal_state(client, app):
    book = _book_without_copies(app)
    with app.app_context():
        reservation = create_reservation(
            app.config["DATABASE"], _user_id(app), book["id"]
        )
        first = cancel_reservation(
            app.config["DATABASE"], _user_id(app), reservation.reservation_id
        )
    _login(client)

    response = client.post(f"/reservations/{reservation.reservation_id}/cancel")

    assert response.status_code == 409
    assert "当前不能取消" in response.get_data(as_text=True)
    stored = _reservation(app, reservation.reservation_id)
    assert stored["status"] == "cancelled"
    assert stored["updated_at"] == first.cancelled_at


@pytest.mark.parametrize("reservation_id", [999999, 9223372036854775808])
def test_missing_reservation_returns_safe_404(client, reservation_id):
    _login(client)

    response = client.post(f"/reservations/{reservation_id}/cancel")

    text = response.get_data(as_text=True)
    assert response.status_code == 404
    assert "预约不存在" in text
    assert "sqlite" not in text.lower()


def test_cancel_requires_post_and_student_role(client, app):
    book = _book_without_copies(app)
    with app.app_context():
        reservation = create_reservation(
            app.config["DATABASE"], _user_id(app), book["id"]
        )

    assert client.get("/reservations").status_code == 302
    assert client.post(f"/reservations/{reservation.reservation_id}/cancel").status_code == 302
    _login(client, "admin", "admin123")
    assert client.get("/reservations").status_code == 403
    assert client.post(f"/reservations/{reservation.reservation_id}/cancel").status_code == 403

    client.post("/auth/logout")
    _login(client)
    assert client.get(f"/reservations/{reservation.reservation_id}/cancel").status_code == 405
    assert _reservation(app, reservation.reservation_id)["status"] == "queued"


def test_empty_state_and_navigation_are_student_only(client):
    _login(client)
    page = client.get("/reservations").get_data(as_text=True)
    home = client.get("/").get_data(as_text=True)
    assert "你目前没有有效预约" in page
    assert 'href="/reservations"' in home

    client.post("/auth/logout")
    _login(client, "admin", "admin123")
    assert 'href="/reservations"' not in client.get("/").get_data(as_text=True)


def test_read_and_write_database_failures_are_safe(monkeypatch, client, app):
    book = _book_without_copies(app)
    with app.app_context():
        reservation = create_reservation(
            app.config["DATABASE"], _user_id(app), book["id"]
        )
    _login(client)

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("no such table D:\\private\\reservations")

    monkeypatch.setattr(routes_module, "list_personal_reservations", fail)
    read_response = client.get("/reservations")
    monkeypatch.setattr(routes_module, "cancel_reservation", fail)
    write_response = client.post(
        f"/reservations/{reservation.reservation_id}/cancel"
    )

    for response in (read_response, write_response):
        text = response.get_data(as_text=True)
        assert response.status_code == 500
        assert "系统暂时无法读取预约信息" in text
        assert "private" not in text


def test_cancel_write_lock_timeout_becomes_conflict(app):
    book = _book_without_copies(app)
    with app.app_context():
        reservation = create_reservation(
            app.config["DATABASE"], _user_id(app), book["id"]
        )
        locker = connect_database(app.config["DATABASE"])
        locker.execute("BEGIN IMMEDIATE")
        try:
            with pytest.raises(Conflict, match="系统正忙"):
                cancel_reservation(
                    app.config["DATABASE"],
                    _user_id(app),
                    reservation.reservation_id,
                )
        finally:
            locker.rollback()
            locker.close()

    assert _reservation(app, reservation.reservation_id)["status"] == "queued"


def test_cancel_service_uses_begin_immediate(monkeypatch, app):
    book = _book_without_copies(app)
    with app.app_context():
        reservation = create_reservation(
            app.config["DATABASE"], _user_id(app), book["id"]
        )
    statements: list[str] = []

    def tracked_connect(path):
        connection = connect_database(path)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(services_module, "connect_database", tracked_connect)
    with app.app_context():
        cancel_reservation(
            app.config["DATABASE"], _user_id(app), reservation.reservation_id
        )

    assert statements[0] == "BEGIN IMMEDIATE"
    assert statements[-1] == "COMMIT"
    assert any("UPDATE reservations" in statement for statement in statements)
