import sqlite3
from datetime import datetime, timezone

import library_app.admin as admin_module
from library_app.circulation import list_admin_loans
from library_app.db import get_db


def _login(client, username: str = "admin", password: str = "admin123") -> None:
    response = client.post(
        "/auth/login", data={"username": username, "password": password}
    )
    assert response.status_code == 302


def _seed_status_records(app):
    with app.app_context():
        connection = get_db()
        student_id = connection.execute(
            "SELECT id FROM users WHERE username = 'student'"
        ).fetchone()["id"]
        books = connection.execute(
            "SELECT id, title FROM books ORDER BY id LIMIT 3"
        ).fetchall()
        copy_ids = []
        for index, book in enumerate(books, start=1):
            copy_ids.append(
                connection.execute(
                    "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, ?, 1)",
                    (book["id"], f"ADMIN-LOAN-{index}"),
                ).lastrowid
            )
        overdue_id = connection.execute(
            """
            INSERT INTO loans (user_id, copy_id, borrowed_at, due_at)
            VALUES (?, ?, '2000-01-01T00:00:00Z', '2000-01-31T00:00:00Z')
            """,
            (student_id, copy_ids[0]),
        ).lastrowid
        active_id = connection.execute(
            """
            INSERT INTO loans (user_id, copy_id, borrowed_at, due_at)
            VALUES (?, ?, '2099-01-01T00:00:00Z', '2099-01-31T00:00:00Z')
            """,
            (student_id, copy_ids[1]),
        ).lastrowid
        returned_id = connection.execute(
            """
            INSERT INTO loans (
                user_id, copy_id, borrowed_at, due_at, returned_at
            ) VALUES (
                ?, ?, '2026-01-01T00:00:00Z', '2026-01-31T00:00:00Z',
                '2026-01-02T00:00:00Z'
            )
            """,
            (student_id, copy_ids[2]),
        ).lastrowid
        connection.commit()
    return {
        "overdue": (overdue_id, books[0]["title"], "ADMIN-LOAN-1"),
        "active": (active_id, books[1]["title"], "ADMIN-LOAN-2"),
        "returned": (returned_id, books[2]["title"], "ADMIN-LOAN-3"),
    }


def test_admin_active_filter_shows_all_unreturned_with_required_fields(client, app):
    records = _seed_status_records(app)
    _login(client)

    response = client.get("/admin/loans", query_string={"status": "active"})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "student" in text
    assert records["overdue"][1] in text
    assert records["active"][1] in text
    assert records["returned"][1] not in text
    assert "ADMIN-LOAN-1" in text
    assert "2000-01-01T00:00:00Z" in text
    assert "2000-01-31T00:00:00Z" in text
    assert 'href="/admin/loans?status=active" aria-current="page"' in text


def test_admin_returned_filter_only_shows_history_and_return_time(client, app):
    records = _seed_status_records(app)
    _login(client)

    response = client.get("/admin/loans", query_string={"status": "returned"})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert records["returned"][1] in text
    assert records["overdue"][1] not in text
    assert records["active"][1] not in text
    assert "2026-01-02T00:00:00Z" in text


def test_admin_overdue_filter_uses_current_utc_and_excludes_returned(client, app):
    records = _seed_status_records(app)
    _login(client)

    response = client.get("/admin/loans", query_string={"status": "overdue"})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert records["overdue"][1] in text
    assert records["active"][1] not in text
    assert records["returned"][1] not in text
    assert "逾期判断时间（UTC）" in text


def test_due_time_equal_to_now_is_not_overdue(app):
    records = _seed_status_records(app)
    boundary = datetime(2099, 1, 31, tzinfo=timezone.utc)
    with app.app_context():
        result = list_admin_loans(get_db(), "overdue", now=boundary)

    ids = [item.id for item in result.items]
    assert records["overdue"][0] in ids
    assert records["active"][0] not in ids
    assert records["returned"][0] not in ids
    assert result.as_of == "2099-01-31T00:00:00Z"


def test_admin_results_sort_by_borrowed_time_then_id_desc(app):
    with app.app_context():
        connection = get_db()
        student_id = connection.execute(
            "SELECT id FROM users WHERE username = 'student'"
        ).fetchone()["id"]
        book_ids = [
            row["id"]
            for row in connection.execute(
                "SELECT id FROM books ORDER BY id LIMIT 2"
            ).fetchall()
        ]
        loan_ids = []
        for index, book_id in enumerate(book_ids, start=1):
            copy_id = connection.execute(
                "INSERT INTO copies (book_id, barcode) VALUES (?, ?)",
                (book_id, f"ADMIN-SORT-{index}"),
            ).lastrowid
            loan_ids.append(
                connection.execute(
                    """
                    INSERT INTO loans (user_id, copy_id, borrowed_at, due_at)
                    VALUES (?, ?, '2026-01-01T00:00:00Z', '2099-01-01T00:00:00Z')
                    """,
                    (student_id, copy_id),
                ).lastrowid
            )
        connection.commit()
        result = list_admin_loans(get_db(), "active")

    assert [item.id for item in result.items] == list(reversed(loan_ids))


def test_invalid_status_falls_back_to_active(client, app):
    records = _seed_status_records(app)
    _login(client)

    response = client.get("/admin/loans", query_string={"status": "all-secrets"})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert records["active"][1] in text
    assert records["returned"][1] not in text
    assert 'href="/admin/loans?status=active" aria-current="page"' in text


def test_empty_filter_has_explicit_state(client):
    _login(client)

    response = client.get("/admin/loans", query_string={"status": "returned"})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "当前筛选没有借阅记录" in text
    assert "<tbody>" not in text


def test_admin_loans_rejects_anonymous_and_student_without_data(client, app):
    records = _seed_status_records(app)
    assert client.get("/admin/loans").status_code == 302

    _login(client, "student", "student123")
    response = client.get("/admin/loans")

    text = response.get_data(as_text=True)
    assert response.status_code == 403
    assert records["active"][1] not in text
    assert "ADMIN-LOAN" not in text


def test_admin_dashboard_links_to_all_loans(client):
    _login(client)

    page = client.get("/admin/").get_data(as_text=True)

    assert 'href="/admin/loans"' in page
    assert "查看全部借阅记录" in page


def test_admin_loans_database_failure_returns_safe_500(monkeypatch, client):
    _login(client)

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("no such table D:\\private\\loans")

    monkeypatch.setattr(admin_module, "list_admin_loans", fail)
    response = client.get("/admin/loans")

    text = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "系统暂时无法读取借阅记录" in text
    assert "private" not in text
    assert "no such table" not in text
