import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest
from werkzeug.security import generate_password_hash

import library_app.routes as routes_module
import library_app.services as services_module
from library_app.db import connect_database, get_db, init_db
from library_app.domain import Conflict, Forbidden, NotFound, ValidationError
from library_app.services import borrow_copy as implementation_borrow_copy
from types import SimpleNamespace

def borrow_copy(database_path, user_id, copy_id, **kwargs):
    implementation_borrow_copy(database_path, user_id=user_id, copy_id=copy_id, **kwargs)
    row = get_db().execute("SELECT * FROM loans WHERE user_id = ? AND copy_id = ? ORDER BY id DESC LIMIT 1", (user_id, copy_id)).fetchone()
    return SimpleNamespace(loan_id=row["id"], borrowed_at=row["borrowed_at"], due_at=row["due_at"])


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


def _active_copy(app):
    with app.app_context():
        return get_db().execute(
            "SELECT * FROM copies WHERE is_active = 1 ORDER BY id LIMIT 1"
        ).fetchone()


def _inactive_copy(app):
    with app.app_context():
        return get_db().execute(
            "SELECT * FROM copies WHERE is_active = 0 ORDER BY id LIMIT 1"
        ).fetchone()


def _loan_count(app, copy_id: int | None = None) -> int:
    with app.app_context():
        if copy_id is None:
            return get_db().execute("SELECT COUNT(*) FROM loans").fetchone()[0]
        return get_db().execute(
            "SELECT COUNT(*) FROM loans WHERE copy_id = ?", (copy_id,)
        ).fetchone()[0]


def test_student_borrows_available_copy_and_detail_shows_due_date(client, app):
    copy = _active_copy(app)
    _login(client)

    response = client.post(f"/copies/{copy['id']}/borrow")

    assert response.status_code == 303
    assert response.headers["Location"].endswith(f"/books/{copy['book_id']}")
    with app.app_context():
        loan = get_db().execute(
            "SELECT * FROM loans WHERE copy_id = ?", (copy["id"],)
        ).fetchone()
    assert loan["user_id"] == _user_id(app)
    assert loan["returned_at"] is None
    borrowed = datetime.strptime(loan["borrowed_at"], "%Y-%m-%dT%H:%M:%SZ")
    due = datetime.strptime(loan["due_at"], "%Y-%m-%dT%H:%M:%SZ")
    assert due - borrowed == timedelta(days=30)

    detail = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "借阅成功" in detail
    assert loan["due_at"][:10] in detail
    assert f'data-copy-id="{copy["id"]}" data-copy-status="borrowed"' in detail
    assert ">已借出</span>" in detail
    assert f'action="/copies/{copy["id"]}/borrow"' not in detail


def test_injected_time_is_converted_to_second_precision_utc(app):
    copy = _active_copy(app)
    student_id = _user_id(app)
    supplied = datetime(
        2026, 11, 25, 9, 30, 15, 987654, tzinfo=timezone(timedelta(hours=8))
    )

    with app.app_context():
        receipt = borrow_copy(
            app.config["DATABASE"], student_id, copy["id"], now=supplied
        )

    assert receipt.borrowed_at == "2026-11-25T01:30:15Z"
    assert receipt.due_at == "2026-12-25T01:30:15Z"


def test_naive_injected_time_is_rejected_before_database_write(app):
    copy = _active_copy(app)

    with app.app_context(), pytest.raises((ValueError, ValidationError), match="时区"):
        borrow_copy(
            app.config["DATABASE"],
            _user_id(app),
            copy["id"],
            now=datetime(2026, 11, 25, 9, 30),
        )

    assert _loan_count(app) == 0


def test_borrowed_copy_rejects_second_loan_without_leaking_borrower(client, app):
    copy = _active_copy(app)
    with app.app_context():
        connection = get_db()
        cursor = connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'student')",
            ("other-student", generate_password_hash("other-password")),
        )
        connection.commit()
        borrow_copy(app.config["DATABASE"], cursor.lastrowid, copy["id"])
    _login(client)

    response = client.post(f"/copies/{copy['id']}/borrow")

    text = response.get_data(as_text=True)
    assert response.status_code == 409
    assert "借" in text
    assert "other-student" not in text
    assert "借阅人" not in text
    assert _loan_count(app, copy["id"]) == 1


def test_inactive_copy_cannot_be_borrowed(client, app):
    copy = _inactive_copy(app)
    _login(client)

    response = client.post(f"/copies/{copy['id']}/borrow")

    assert response.status_code == 409
    assert "停用" in response.get_data(as_text=True) or "不可借" in response.get_data(as_text=True)
    assert _loan_count(app, copy["id"]) == 0


@pytest.mark.parametrize("copy_id", [999999, 9223372036854775808])
def test_missing_copy_returns_safe_404(client, copy_id):
    _login(client)

    response = client.post(f"/copies/{copy_id}/borrow")

    text = response.get_data(as_text=True)
    assert response.status_code == 404
    assert "馆藏副本不存在" in text
    assert "sqlite" not in text.lower()
    assert "traceback" not in text.lower()


def test_borrow_requires_post(client, app):
    copy = _active_copy(app)
    _login(client)

    response = client.get(f"/copies/{copy['id']}/borrow")

    assert response.status_code == 405
    assert _loan_count(app) == 0


def test_anonymous_is_redirected_and_admin_is_forbidden(client, app):
    copy = _active_copy(app)

    anonymous = client.post(f"/copies/{copy['id']}/borrow")
    assert anonymous.status_code == 302

    _login(client, "admin", "admin123")
    admin = client.post(f"/copies/{copy['id']}/borrow")
    assert admin.status_code == 403
    assert "无权访问" in admin.get_data(as_text=True)
    assert _loan_count(app) == 0


def test_service_rechecks_user_role_and_existence(app):
    copy = _active_copy(app)

    with app.app_context():
        with pytest.raises(Forbidden):
            borrow_copy(
                app.config["DATABASE"], _user_id(app, "admin"), copy["id"]
            )
        with pytest.raises((NotFound, Forbidden)):
            borrow_copy(app.config["DATABASE"], 999999, copy["id"])

    assert _loan_count(app) == 0


def test_student_sees_borrow_action_but_admin_does_not(client, app):
    copy = _active_copy(app)
    _login(client)

    student_detail = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert f'action="/copies/{copy["id"]}/borrow"' in student_detail

    client.post("/auth/logout")
    _login(client, "admin", "admin123")
    admin_detail = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert f'action="/copies/{copy["id"]}/borrow"' not in admin_detail
    assert f'action="/admin/copies/{copy["id"]}/deactivate"' in admin_detail


def test_admin_cannot_deactivate_copy_with_active_loan(client, app):
    copy = _active_copy(app)
    with app.app_context():
        borrow_copy(app.config["DATABASE"], _user_id(app), copy["id"])
    _login(client, "admin", "admin123")

    response = client.post(f"/admin/copies/{copy['id']}/deactivate")

    text = response.get_data(as_text=True)
    assert response.status_code == 409
    assert "借" in text and "停用" in text
    with app.app_context():
        assert get_db().execute(
            "SELECT is_active FROM copies WHERE id = ?", (copy["id"],)
        ).fetchone()[0] == 1


def test_non_lock_database_failure_returns_safe_500(monkeypatch, client, app):
    copy = _active_copy(app)
    _login(client)

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("no such table D:\\private\\loans")

    monkeypatch.setattr(routes_module, "borrow_copy", fail)
    response = client.post(f"/copies/{copy['id']}/borrow")

    text = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "系统暂时无法读取书目信息" in text
    assert "private" not in text
    assert "no such table" not in text
    assert "sqlite" not in text.lower()


def test_write_lock_timeout_becomes_domain_conflict(app):
    copy = _active_copy(app)
    student_id = _user_id(app)
    with app.app_context():
        locker = connect_database(app.config["DATABASE"])
        locker.execute("BEGIN IMMEDIATE")
        try:
            with pytest.raises(Conflict):
                borrow_copy(app.config["DATABASE"], student_id, copy["id"])
        finally:
            locker.rollback()
            locker.close()

    assert _loan_count(app) == 0


def test_twenty_independent_connections_compete_for_one_copy(app):
    copy = _active_copy(app)
    student_id = _user_id(app)
    barrier = Barrier(20)

    def attempt(_number: int) -> str:
        with app.app_context():
            barrier.wait(timeout=10)
            try:
                borrow_copy(app.config["DATABASE"], student_id, copy["id"])
            except Conflict:
                return "conflict"
            return "success"

    with ThreadPoolExecutor(max_workers=20) as executor:
        results = list(executor.map(attempt, range(20)))

    assert results.count("success") == 1
    assert results.count("conflict") == 19
    with app.app_context():
        active_loans = get_db().execute(
            """
            SELECT COUNT(*)
            FROM loans
            WHERE copy_id = ? AND returned_at IS NULL
            """,
            (copy["id"],),
        ).fetchone()[0]
    assert active_loans == 1


def test_borrow_service_uses_begin_immediate(monkeypatch, app):
    copy = _active_copy(app)
    statements: list[str] = []

    def tracked_connect(path):
        connection = connect_database(path)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(services_module, "connect_database", tracked_connect)
    with app.app_context():
        borrow_copy(app.config["DATABASE"], _user_id(app), copy["id"])

    assert statements[0] == "BEGIN IMMEDIATE"
    assert statements[-1] == "COMMIT"
    assert statements.index("BEGIN IMMEDIATE") < next(
        index for index, statement in enumerate(statements) if "INSERT INTO loans" in statement
    )


def test_active_loan_unique_index_is_database_backstop(app):
    copy = _active_copy(app)
    student_id = _user_id(app)
    with app.app_context():
        connection = get_db()
        connection.execute(
            """
            INSERT INTO loans (user_id, copy_id, borrowed_at, due_at)
            VALUES (?, ?, '2026-11-25T00:00:00Z', '2026-12-25T00:00:00Z')
            """,
            (student_id, copy["id"]),
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO loans (user_id, copy_id, borrowed_at, due_at)
                VALUES (?, ?, '2026-11-25T00:00:01Z', '2026-12-25T00:00:01Z')
                """,
                (student_id, copy["id"]),
            )


def test_repeated_init_preserves_loan(app):
    copy = _active_copy(app)
    with app.app_context():
        receipt = borrow_copy(app.config["DATABASE"], _user_id(app), copy["id"])
        init_db()
        init_db()
        row = get_db().execute(
            "SELECT user_id, copy_id, returned_at FROM loans WHERE id = ?",
            (receipt.loan_id,),
        ).fetchone()

    assert tuple(row) == (_user_id(app), copy["id"], None)
