import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from werkzeug.security import generate_password_hash

import library_app.routes as routes_module
import library_app.services as services_module
from library_app.db import connect_database, get_db, init_db
from library_app.domain import Conflict, Forbidden
from library_app.services import borrow_copy, return_loan


def _login(client, username: str = "student", password: str = "student123") -> None:
    response = client.post(
        "/auth/login", data={"username": username, "password": password}
    )
    assert response.status_code == 302


def _student_id(app) -> int:
    with app.app_context():
        return get_db().execute(
            "SELECT id FROM users WHERE username = 'student'"
        ).fetchone()["id"]


def _active_copy(app):
    with app.app_context():
        return get_db().execute(
            "SELECT * FROM copies WHERE is_active = 1 ORDER BY id LIMIT 1"
        ).fetchone()


def _borrow(app, copy_id: int, user_id: int | None = None, *, now=None):
    with app.app_context():
        return borrow_copy(
            app.config["DATABASE"], user_id or _student_id(app), copy_id, now=now
        )


def _loan(app, loan_id: int):
    with app.app_context():
        return get_db().execute(
            "SELECT * FROM loans WHERE id = ?", (loan_id,)
        ).fetchone()


def test_student_returns_own_active_loan_and_copy_becomes_available(client, app):
    copy = _active_copy(app)
    receipt = _borrow(app, copy["id"])
    _login(client)

    response = client.post(f"/loans/{receipt.loan_id}/return")

    assert response.status_code == 303
    assert response.headers["Location"].endswith(f"/books/{copy['book_id']}")
    loan = _loan(app, receipt.loan_id)
    assert loan["returned_at"] is not None
    detail = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "归还成功" in detail
    assert loan["returned_at"] in detail
    assert f'data-copy-id="{copy["id"]}" data-copy-status="available"' in detail
    assert f'action="/copies/{copy["id"]}/borrow"' in detail


def test_return_time_is_injected_and_normalized_to_utc(app):
    copy = _active_copy(app)
    borrowed_at = datetime(2026, 11, 1, 8, 0, tzinfo=timezone.utc)
    loan = _borrow(app, copy["id"], now=borrowed_at)
    supplied = datetime(
        2026, 11, 25, 9, 30, 15, 999999, tzinfo=timezone(timedelta(hours=8))
    )

    with app.app_context():
        receipt = return_loan(
            app.config["DATABASE"], _student_id(app), loan.loan_id, now=supplied
        )

    assert receipt.returned_at == "2026-11-25T01:30:15Z"
    assert _loan(app, loan.loan_id)["returned_at"] == receipt.returned_at


def test_return_before_borrow_time_is_rejected_without_write(app):
    copy = _active_copy(app)
    loan = _borrow(
        app, copy["id"], now=datetime(2026, 11, 25, 2, 0, tzinfo=timezone.utc)
    )

    with app.app_context(), pytest.raises(ValueError, match="不得早于"):
        return_loan(
            app.config["DATABASE"],
            _student_id(app),
            loan.loan_id,
            now=datetime(2026, 11, 25, 1, 59, tzinfo=timezone.utc),
        )

    assert _loan(app, loan.loan_id)["returned_at"] is None


def test_repeated_return_is_conflict_and_keeps_original_timestamp(client, app):
    copy = _active_copy(app)
    loan = _borrow(
        app, copy["id"], now=datetime(2026, 11, 1, tzinfo=timezone.utc)
    )
    first_return = datetime(2026, 11, 2, tzinfo=timezone.utc)
    with app.app_context():
        return_loan(
            app.config["DATABASE"], _student_id(app), loan.loan_id, now=first_return
        )
    original = _loan(app, loan.loan_id)["returned_at"]
    _login(client)

    response = client.post(f"/loans/{loan.loan_id}/return")

    assert response.status_code == 409
    assert "不能重复归还" in response.get_data(as_text=True)
    assert _loan(app, loan.loan_id)["returned_at"] == original


def test_student_cannot_return_another_students_loan_or_see_button(client, app):
    copy = _active_copy(app)
    with app.app_context():
        connection = get_db()
        other_id = connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'student')",
            ("other-student", generate_password_hash("other-password")),
        ).lastrowid
        connection.commit()
    loan = _borrow(app, copy["id"], user_id=other_id)
    _login(client)

    detail = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert f'action="/loans/{loan.loan_id}/return"' not in detail
    response = client.post(f"/loans/{loan.loan_id}/return")

    text = response.get_data(as_text=True)
    assert response.status_code == 403
    assert "other-student" not in text
    assert _loan(app, loan.loan_id)["returned_at"] is None


def test_owner_sees_return_button(client, app):
    copy = _active_copy(app)
    loan = _borrow(app, copy["id"])
    _login(client)

    detail = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)

    assert f'action="/loans/{loan.loan_id}/return"' in detail


@pytest.mark.parametrize("loan_id", [999999, 9223372036854775808])
def test_missing_loan_returns_safe_404(client, loan_id):
    _login(client)

    response = client.post(f"/loans/{loan_id}/return")

    text = response.get_data(as_text=True)
    assert response.status_code == 404
    assert "借阅记录不存在" in text
    assert "sqlite" not in text.lower()
    assert "traceback" not in text.lower()


def test_return_requires_post(client, app):
    copy = _active_copy(app)
    loan = _borrow(app, copy["id"])
    _login(client)

    response = client.get(f"/loans/{loan.loan_id}/return")

    assert response.status_code == 405
    assert _loan(app, loan.loan_id)["returned_at"] is None


def test_anonymous_redirected_and_admin_forbidden(client, app):
    copy = _active_copy(app)
    loan = _borrow(app, copy["id"])

    assert client.post(f"/loans/{loan.loan_id}/return").status_code == 302
    _login(client, "admin", "admin123")
    assert client.post(f"/loans/{loan.loan_id}/return").status_code == 403
    assert _loan(app, loan.loan_id)["returned_at"] is None


def test_return_releases_fifth_slot_for_another_book(app):
    student_id = _student_id(app)
    with app.app_context():
        connection = get_db()
        books = connection.execute(
            "SELECT id FROM books ORDER BY id LIMIT 6"
        ).fetchall()
        copy_ids = []
        for book in books:
            copy_ids.append(
                connection.execute(
                    "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, ?, 1)",
                    (book["id"], f"RETURN-SLOT-{book['id']}"),
                ).lastrowid
            )
        connection.commit()
        loans = [
            borrow_copy(app.config["DATABASE"], student_id, copy_id)
            for copy_id in copy_ids[:5]
        ]

        with pytest.raises(Conflict, match="5 本借阅上限"):
            borrow_copy(app.config["DATABASE"], student_id, copy_ids[5])
        return_loan(app.config["DATABASE"], student_id, loans[0].loan_id)
        new_loan = borrow_copy(app.config["DATABASE"], student_id, copy_ids[5])

    assert new_loan.copy_id == copy_ids[5]


def test_return_write_lock_timeout_becomes_conflict(app):
    copy = _active_copy(app)
    loan = _borrow(app, copy["id"])
    with app.app_context():
        locker = connect_database(app.config["DATABASE"])
        locker.execute("BEGIN IMMEDIATE")
        try:
            with pytest.raises(Conflict, match="系统正忙"):
                return_loan(
                    app.config["DATABASE"], _student_id(app), loan.loan_id
                )
        finally:
            locker.rollback()
            locker.close()

    assert _loan(app, loan.loan_id)["returned_at"] is None


def test_return_database_failure_is_safe(monkeypatch, client, app):
    copy = _active_copy(app)
    loan = _borrow(app, copy["id"])
    _login(client)

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("no such table D:\\private\\loans")

    monkeypatch.setattr(routes_module, "return_loan", fail)
    response = client.post(f"/loans/{loan.loan_id}/return")

    text = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "系统暂时无法读取书目信息" in text
    assert "private" not in text
    assert "no such table" not in text


def test_return_service_uses_begin_immediate(monkeypatch, app):
    copy = _active_copy(app)
    loan = _borrow(app, copy["id"])
    statements: list[str] = []

    def tracked_connect(path):
        connection = connect_database(path)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(services_module, "connect_database", tracked_connect)
    with app.app_context():
        return_loan(app.config["DATABASE"], _student_id(app), loan.loan_id)

    assert statements[0] == "BEGIN IMMEDIATE"
    assert statements[-1] == "COMMIT"
    assert any("UPDATE loans SET returned_at" in statement for statement in statements)


def test_repeated_init_preserves_returned_loan(app):
    copy = _active_copy(app)
    loan = _borrow(
        app, copy["id"], now=datetime(2026, 11, 1, tzinfo=timezone.utc)
    )
    with app.app_context():
        receipt = return_loan(
            app.config["DATABASE"],
            _student_id(app),
            loan.loan_id,
            now=datetime(2026, 11, 2, tzinfo=timezone.utc),
        )
        init_db()
        init_db()

    assert _loan(app, loan.loan_id)["returned_at"] == receipt.returned_at
