import sqlite3

import pytest

import library_app.admin as admin_module
import library_app.services as services_module
from library_app.db import connect_database, get_db, init_db
from library_app.services import create_book


def _login(client, username: str = "admin", password: str = "admin123") -> None:
    response = client.post(
        "/auth/login", data={"username": username, "password": password}
    )
    assert response.status_code == 302


def _book_count(app) -> int:
    with app.app_context():
        return get_db().execute("SELECT COUNT(*) FROM books").fetchone()[0]


def _first_book(app):
    with app.app_context():
        return get_db().execute("SELECT * FROM books ORDER BY id LIMIT 1").fetchone()


def test_admin_creates_book_and_search_and_detail_use_derived_values(client, app):
    _login(client)

    response = client.post(
        "/admin/books/new",
        data={
            "title": "  Distributed Systems  ",
            "author": "  Grace Hopper  ",
            "isbn": " 978-0-306-40615-7 ",
        },
    )

    assert response.status_code == 303
    assert "/books/" in response.headers["Location"]
    detail = client.get(response.headers["Location"])
    detail_text = detail.get_data(as_text=True)
    assert detail.status_code == 200
    assert "书目已新增" in detail_text
    assert "Distributed Systems" in detail_text
    assert "Grace Hopper" in detail_text
    assert "978-0-306-40615-7" in detail_text

    with app.app_context():
        row = get_db().execute(
            "SELECT * FROM books WHERE normalized_isbn = '9780306406157'"
        ).fetchone()
        assert row["title"] == "Distributed Systems"
        assert row["author"] == "Grace Hopper"
        assert row["isbn"] == "978-0-306-40615-7"
        assert row["search_title"] == "distributed systems"
        assert row["search_author"] == "grace hopper"

    for query in ("distributed", "GRACE HOP", "978 0 306 40615 7"):
        search = client.get("/", query_string={"q": query})
        assert search.status_code == 200
        assert "Distributed Systems" in search.get_data(as_text=True)


@pytest.mark.parametrize(
    ("isbn", "normalized"),
    [
        ("0-8044-2957-x", "080442957X"),
        ("979-1-2345-6789-6", "9791234567896"),
    ],
)
def test_valid_isbn10_and_979_isbn13_can_be_created(client, app, isbn, normalized):
    _login(client)

    response = client.post(
        "/admin/books/new",
        data={"title": f"ISBN {normalized}", "author": "Author", "isbn": isbn},
    )

    assert response.status_code == 303
    with app.app_context():
        row = get_db().execute(
            "SELECT isbn, normalized_isbn FROM books WHERE normalized_isbn = ?",
            (normalized,),
        ).fetchone()
    assert tuple(row) == (isbn, normalized)


def test_admin_edit_updates_search_and_detail_without_moving_copies(client, app):
    original = _first_book(app)
    book_id = original["id"]
    with app.app_context():
        original_copy_ids = [
            row["id"]
            for row in get_db().execute(
                "SELECT id FROM copies WHERE book_id = ? ORDER BY id", (book_id,)
            ).fetchall()
        ]
    _login(client)

    response = client.post(
        f"/admin/books/{book_id}/edit",
        data={
            "title": "  修订后的软件项目管理  ",
            "author": " Straße Curator ",
            "isbn": "978 7 300 00001 5",
        },
    )

    assert response.status_code == 303
    assert response.headers["Location"].endswith(f"/books/{book_id}")
    detail = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "书目已更新" in detail
    assert "修订后的软件项目管理" in detail
    assert "Straße Curator" in detail

    with app.app_context():
        revised = get_db().execute(
            "SELECT * FROM books WHERE id = ?", (book_id,)
        ).fetchone()
        revised_copy_ids = [
            row["id"]
            for row in get_db().execute(
                "SELECT id FROM copies WHERE book_id = ? ORDER BY id", (book_id,)
            ).fetchall()
        ]
    assert revised["normalized_isbn"] == original["normalized_isbn"]
    assert revised["search_title"] == "修订后的软件项目管理"
    assert revised["search_author"] == "strasse curator"
    assert revised_copy_ids == original_copy_ids

    assert "修订后的软件项目管理" in client.get(
        "/", query_string={"q": "strasse"}
    ).get_data(as_text=True)
    assert "软件项目管理导论（课程演示）" not in client.get(
        "/", query_string={"q": "软件项目管理导论"}
    ).get_data(as_text=True)


def test_duplicate_isbn_create_is_rejected_without_new_row(client, app):
    before = _book_count(app)
    _login(client)

    response = client.post(
        "/admin/books/new",
        data={
            "title": "Duplicate Draft",
            "author": "Draft Author",
            "isbn": "978 7-300-00001 5",
        },
    )

    text = response.get_data(as_text=True)
    assert response.status_code == 409
    assert "ISBN 已存在" in text
    assert 'value="Duplicate Draft"' in text
    assert _book_count(app) == before


def test_duplicate_isbn_edit_rolls_back_all_fields(client, app):
    with app.app_context():
        rows = get_db().execute("SELECT * FROM books ORDER BY id LIMIT 2").fetchall()
        first, target = rows
        original = tuple(target)
    _login(client)

    response = client.post(
        f"/admin/books/{target['id']}/edit",
        data={
            "title": "Should Not Persist",
            "author": "Should Not Persist",
            "isbn": first["isbn"],
        },
    )

    assert response.status_code == 409
    assert "ISBN 已存在" in response.get_data(as_text=True)
    with app.app_context():
        unchanged = get_db().execute(
            "SELECT * FROM books WHERE id = ?", (target["id"],)
        ).fetchone()
    assert tuple(unchanged) == original


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("title", "\t\u3000", "题名为必填项"),
        ("author", "\n\u00a0", "作者为必填项"),
        ("isbn", "\t\u3000", "ISBN为必填项"),
    ],
)
def test_unicode_whitespace_only_fields_are_rejected(
    client, app, field, value, message
):
    before = _book_count(app)
    data = {
        "title": "Draft Title",
        "author": "Draft Author",
        "isbn": "978-0-306-40615-7",
    }
    data[field] = value
    _login(client)

    response = client.post("/admin/books/new", data=data)

    text = response.get_data(as_text=True)
    assert response.status_code == 400
    assert message in text
    assert 'value="Draft Title"' in text if field != "title" else True
    assert _book_count(app) == before


@pytest.mark.parametrize(
    "isbn",
    [
        "978-0-306-40615-8",
        "9770306406157",
        "978-0-306-40A15-7",
        "123456789",
    ],
)
def test_invalid_isbn_is_rejected_and_form_values_are_preserved(client, app, isbn):
    before = _book_count(app)
    _login(client)

    response = client.post(
        "/admin/books/new",
        data={
            "title": "<Draft & Title>",
            "author": "Draft Author",
            "isbn": isbn,
        },
    )

    text = response.get_data(as_text=True)
    assert response.status_code == 400
    assert "请输入有效的 ISBN-10 或 ISBN-13" in text
    assert 'value="&lt;Draft &amp; Title&gt;"' in text
    assert _book_count(app) == before


@pytest.mark.parametrize("book_id", [999999, 9223372036854775808])
def test_missing_book_edit_get_and_post_return_safe_404(client, book_id):
    _login(client)
    responses = (
        client.get(f"/admin/books/{book_id}/edit"),
        client.post(
            f"/admin/books/{book_id}/edit",
            data={
                "title": "Missing",
                "author": "Author",
                "isbn": "978-0-306-40615-7",
            },
        ),
    )

    for response in responses:
        text = response.get_data(as_text=True)
        assert response.status_code == 404
        assert "书目不存在" in text
        assert "sqlite" not in text.lower()
        assert "traceback" not in text.lower()


def test_anonymous_and_student_cannot_reach_book_management(client, app):
    book = _first_book(app)
    original_count = _book_count(app)
    paths = ("/admin/books/new", f"/admin/books/{book['id']}/edit")
    valid_data = {
        "title": "Forbidden",
        "author": "Author",
        "isbn": "978-0-306-40615-7",
    }

    for path in paths:
        assert client.get(path).status_code == 302
        assert client.post(path, data=valid_data).status_code == 302

    _login(client, "student", "student123")
    for path in paths:
        assert client.get(path).status_code == 403
        assert client.post(path, data=valid_data).status_code == 403

    assert _book_count(app) == original_count
    with app.app_context():
        assert get_db().execute(
            "SELECT title FROM books WHERE id = ?", (book["id"],)
        ).fetchone()[0] == book["title"]


def test_database_failures_return_safe_500(monkeypatch, client, app):
    book_id = _first_book(app)["id"]
    _login(client)

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("no such table: books D:\\private\\library.db")

    monkeypatch.setattr(admin_module, "create_book", fail)
    create_response = client.post(
        "/admin/books/new",
        data={"title": "Draft", "author": "Author", "isbn": "0-8044-2957-X"},
    )
    monkeypatch.setattr(admin_module, "get_book_detail", fail)
    read_response = client.get(f"/admin/books/{book_id}/edit")

    for response in (create_response, read_response):
        text = response.get_data(as_text=True)
        assert response.status_code == 500
        assert "暂时无法读取书目" in text
        assert "no such table" not in text
        assert "private" not in text
        assert "sqlite" not in text.lower()


def test_admin_entry_points_are_visible_only_to_admin(client, app):
    book_id = _first_book(app)["id"]
    _login(client)

    admin_page = client.get("/admin/").get_data(as_text=True)
    admin_detail = client.get(f"/books/{book_id}").get_data(as_text=True)
    assert 'href="/admin/books/new"' in admin_page
    assert f'href="/admin/books/{book_id}/edit"' in admin_detail

    client.post("/auth/logout")
    _login(client, "student", "student123")
    student_detail = client.get(f"/books/{book_id}").get_data(as_text=True)
    assert f'href="/admin/books/{book_id}/edit"' not in student_detail


def test_write_service_uses_begin_immediate(monkeypatch, app):
    statements: list[str] = []

    def tracked_connect(path):
        connection = connect_database(path)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(services_module, "connect_database", tracked_connect)
    with app.app_context():
        create_book(
            app.config["DATABASE"],
            "Transaction Book",
            "Transaction Author",
            "978-0-306-40615-7",
        )

    assert statements[0] == "BEGIN IMMEDIATE"
    assert statements[-1] == "COMMIT"


def test_repeated_init_preserves_managed_book(app):
    with app.app_context():
        book_id = create_book(
            app.config["DATABASE"],
            "Managed Book",
            "Managed Author",
            "978-0-306-40615-7",
        )
        init_db()
        init_db()
        row = get_db().execute(
            "SELECT title, author FROM books WHERE id = ?", (book_id,)
        ).fetchone()

    assert tuple(row) == ("Managed Book", "Managed Author")
