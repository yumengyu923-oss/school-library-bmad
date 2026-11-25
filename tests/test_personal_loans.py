import sqlite3
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

import library_app.routes as routes_module
from library_app.db import get_db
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


def _copies_for_distinct_books(app, count: int = 3):
    with app.app_context():
        connection = get_db()
        books = connection.execute(
            "SELECT id, title FROM books ORDER BY id LIMIT ?", (count,)
        ).fetchall()
        copies = []
        for book in books:
            copy_id = connection.execute(
                "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, ?, 1)",
                (book["id"], f"PERSONAL-{book['id']}"),
            ).lastrowid
            copies.append((copy_id, book["id"], book["title"]))
        connection.commit()
    return copies


def test_current_loans_show_required_fields_in_stable_order(client, app):
    copies = _copies_for_distinct_books(app, 2)
    student_id = _student_id(app)
    same_time = datetime(2026, 11, 25, 1, 0, tzinfo=timezone.utc)
    with app.app_context():
        first = borrow_copy(
            app.config["DATABASE"], student_id, copies[0][0], now=same_time
        )
        second = borrow_copy(
            app.config["DATABASE"], student_id, copies[1][0], now=same_time
        )
    _login(client)

    response = client.get("/loans", query_string={"view": "current"})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "当前借阅" in text
    for copy_id, _book_id, title in copies:
        assert title in text
        assert f"PERSONAL-{_book_id}" in text
    assert first.borrowed_at in text
    assert first.due_at in text
    assert text.index(f'data-loan-id="{second.loan_id}"') < text.index(
        f'data-loan-id="{first.loan_id}"'
    )
    assert "归还时间</th>" not in text


def test_history_shows_returned_record_and_current_excludes_it(client, app):
    copy = _copies_for_distinct_books(app, 1)[0]
    student_id = _student_id(app)
    with app.app_context():
        loan = borrow_copy(
            app.config["DATABASE"],
            student_id,
            copy[0],
            now=datetime(2026, 11, 1, tzinfo=timezone.utc),
        )
        returned = return_loan(
            app.config["DATABASE"],
            student_id,
            loan.loan_id,
            now=datetime(2026, 11, 2, tzinfo=timezone.utc),
        )
    _login(client)

    current = client.get("/loans", query_string={"view": "current"}).get_data(
        as_text=True
    )
    history = client.get("/loans", query_string={"view": "history"}).get_data(
        as_text=True
    )

    assert copy[2] not in current
    assert "你目前没有正在借阅" in current
    assert copy[2] in history
    assert returned.returned_at in history
    assert "归还时间</th>" in history


def test_forged_user_parameter_is_ignored_and_other_student_is_not_exposed(
    client, app
):
    own_copy, other_copy = _copies_for_distinct_books(app, 2)
    student_id = _student_id(app)
    with app.app_context():
        connection = get_db()
        other_id = connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'student')",
            ("private-student", generate_password_hash("private-password")),
        ).lastrowid
        connection.commit()
        borrow_copy(app.config["DATABASE"], student_id, own_copy[0])
        borrow_copy(app.config["DATABASE"], other_id, other_copy[0])
    _login(client)

    response = client.get(
        "/loans", query_string={"view": "current", "user_id": other_id}
    )

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert own_copy[2] in text
    assert other_copy[2] not in text
    assert "private-student" not in text


def test_empty_current_and_history_views_have_explicit_messages(client):
    _login(client)

    current = client.get("/loans").get_data(as_text=True)
    history = client.get("/loans", query_string={"view": "history"}).get_data(
        as_text=True
    )

    assert "你目前没有正在借阅的馆藏副本" in current
    assert "你目前没有已归还的历史借阅记录" in history
    assert "<tbody>" not in current
    assert "<tbody>" not in history


def test_invalid_view_falls_back_to_current(client, app):
    copy = _copies_for_distinct_books(app, 1)[0]
    with app.app_context():
        borrow_copy(app.config["DATABASE"], _student_id(app), copy[0])
    _login(client)

    response = client.get("/loans", query_string={"view": "someone-else"})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'href="/loans?view=current" aria-current="page"' in text
    assert copy[2] in text


def test_personal_loans_requires_student_role(client):
    assert client.get("/loans").status_code == 302
    _login(client, "admin", "admin123")
    response = client.get("/loans")
    assert response.status_code == 403
    assert "当前账户没有访问此学生功能的权限" in response.get_data(as_text=True)


def test_navigation_link_is_visible_only_to_student(client):
    _login(client)
    student_home = client.get("/").get_data(as_text=True)
    assert 'href="/loans"' in student_home

    client.post("/auth/logout")
    _login(client, "admin", "admin123")
    admin_home = client.get("/").get_data(as_text=True)
    assert 'href="/loans"' not in admin_home


def test_personal_loans_database_failure_returns_safe_500(monkeypatch, client):
    _login(client)

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("no such table D:\\private\\loans")

    monkeypatch.setattr(routes_module, "list_personal_loans", fail)
    response = client.get("/loans")

    text = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "系统暂时无法读取借阅记录" in text
    assert "private" not in text
    assert "no such table" not in text
