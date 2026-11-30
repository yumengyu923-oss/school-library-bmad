import sqlite3

import pytest

import library_app.admin as admin_module
import library_app.services as services_module
from library_app.db import connect_database, get_db, init_db
from library_app.services import create_copy, deactivate_copy


def _login(client, username: str = "admin", password: str = "admin123") -> None:
    response = client.post(
        "/auth/login", data={"username": username, "password": password}
    )
    assert response.status_code == 302


def _first_book(app):
    with app.app_context():
        return get_db().execute("SELECT * FROM books ORDER BY id LIMIT 1").fetchone()


def _second_book(app):
    with app.app_context():
        return get_db().execute(
            "SELECT * FROM books ORDER BY id LIMIT 1 OFFSET 1"
        ).fetchone()


def _first_active_copy(app):
    with app.app_context():
        return get_db().execute(
            "SELECT * FROM copies WHERE is_active = 1 ORDER BY id LIMIT 1"
        ).fetchone()


def _copy_counts(app, book_id: int) -> tuple[int, int]:
    with app.app_context():
        row = get_db().execute(
            """
            SELECT COUNT(*) AS total, COALESCE(SUM(is_active), 0) AS available
            FROM copies
            WHERE book_id = ?
            """,
            (book_id,),
        ).fetchone()
    return row["total"], row["available"]


def test_admin_creates_active_copy_and_detail_counts_update(client, app):
    book = _first_book(app)
    before_total, before_available = _copy_counts(app, book["id"])
    _login(client)

    response = client.post(
        f"/admin/books/{book['id']}/copies/new",
        data={"barcode": "  SCHOOL-NEW-001  "},
    )

    assert response.status_code == 303
    assert response.headers["Location"].endswith(f"/books/{book['id']}")
    with app.app_context():
        copy = get_db().execute(
            "SELECT * FROM copies WHERE barcode = 'SCHOOL-NEW-001'"
        ).fetchone()
    assert copy["book_id"] == book["id"]
    assert copy["is_active"] == 1
    assert _copy_counts(app, book["id"]) == (
        before_total + 1,
        before_available + 1,
    )

    detail = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "馆藏副本已新增" in detail
    assert "SCHOOL-NEW-001" in detail
    assert f'data-summary="total">{before_total + 1}' in detail
    assert f'data-summary="available">{before_available + 1}' in detail


def test_duplicate_barcode_is_global_and_rolls_back(client, app):
    existing = _first_active_copy(app)
    other_book = _second_book(app)
    before = _copy_counts(app, other_book["id"])
    _login(client)

    response = client.post(
        f"/admin/books/{other_book['id']}/copies/new",
        data={"barcode": existing["barcode"]},
    )

    text = response.get_data(as_text=True)
    assert response.status_code == 409
    assert "馆藏条码已存在" in text
    assert f'value="{existing["barcode"]}"' in text
    assert _copy_counts(app, other_book["id"]) == before


@pytest.mark.parametrize("barcode", ["", "\t\u3000\n", "\u00a0"])
def test_empty_or_unicode_whitespace_barcode_is_rejected(
    client, app, barcode
):
    book = _first_book(app)
    before = _copy_counts(app, book["id"])
    _login(client)

    response = client.post(
        f"/admin/books/{book['id']}/copies/new", data={"barcode": barcode}
    )

    assert response.status_code == 400
    assert "馆藏条码为必填项" in response.get_data(as_text=True)
    assert _copy_counts(app, book["id"]) == before


@pytest.mark.parametrize("book_id", [999999, 9223372036854775808])
def test_missing_book_copy_form_and_submit_return_safe_404(client, book_id):
    _login(client)

    responses = (
        client.get(f"/admin/books/{book_id}/copies/new"),
        client.post(
            f"/admin/books/{book_id}/copies/new",
            data={"barcode": "MISSING-BOOK-COPY"},
        ),
    )

    for response in responses:
        text = response.get_data(as_text=True)
        assert response.status_code == 404
        assert "书目不存在" in text
        assert "sqlite" not in text.lower()
        assert "traceback" not in text.lower()


def test_missing_book_takes_precedence_over_invalid_copy_input(client):
    _login(client)

    response = client.post(
        "/admin/books/999999/copies/new", data={"barcode": "\u3000"}
    )

    assert response.status_code == 404
    assert "书目不存在" in response.get_data(as_text=True)


def test_deactivate_copy_updates_available_once_and_is_idempotent(client, app):
    copy = _first_active_copy(app)
    book_id = copy["book_id"]
    before_total, before_available = _copy_counts(app, book_id)
    _login(client)

    first = client.post(f"/admin/copies/{copy['id']}/deactivate")
    second = client.post(f"/admin/copies/{copy['id']}/deactivate")

    assert first.status_code == 303
    assert second.status_code == 303
    assert first.headers["Location"].endswith(f"/books/{book_id}")
    assert second.headers["Location"].endswith(f"/books/{book_id}")
    with app.app_context():
        stored = get_db().execute(
            "SELECT is_active FROM copies WHERE id = ?", (copy["id"],)
        ).fetchone()
    assert stored["is_active"] == 0
    assert _copy_counts(app, book_id) == (before_total, before_available - 1)

    detail = client.get(second.headers["Location"]).get_data(as_text=True)
    assert "馆藏副本已停用" in detail
    assert f'data-copy-id="{copy["id"]}" data-copy-status="inactive"' in detail


@pytest.mark.parametrize("copy_id", [999999, 9223372036854775808])
def test_missing_copy_deactivation_returns_safe_404(client, copy_id):
    _login(client)

    response = client.post(f"/admin/copies/{copy_id}/deactivate")

    text = response.get_data(as_text=True)
    assert response.status_code == 404
    assert "馆藏副本不存在" in text
    assert "sqlite" not in text.lower()
    assert "traceback" not in text.lower()


def test_deactivation_requires_post(client, app):
    copy = _first_active_copy(app)
    _login(client)

    response = client.get(f"/admin/copies/{copy['id']}/deactivate")

    assert response.status_code == 405
    with app.app_context():
        assert get_db().execute(
            "SELECT is_active FROM copies WHERE id = ?", (copy["id"],)
        ).fetchone()[0] == 1


def test_anonymous_and_student_cannot_manage_copies(client, app):
    book = _first_book(app)
    copy = _first_active_copy(app)
    before_count = _copy_counts(app, book["id"])
    paths = (
        ("get", f"/admin/books/{book['id']}/copies/new", None),
        (
            "post",
            f"/admin/books/{book['id']}/copies/new",
            {"barcode": "FORBIDDEN-COPY"},
        ),
        ("post", f"/admin/copies/{copy['id']}/deactivate", None),
    )

    for method, path, data in paths:
        assert getattr(client, method)(path, data=data).status_code == 302

    _login(client, "student", "student123")
    for method, path, data in paths:
        assert getattr(client, method)(path, data=data).status_code == 403

    assert _copy_counts(app, book["id"]) == before_count
    with app.app_context():
        assert get_db().execute(
            "SELECT is_active FROM copies WHERE id = ?", (copy["id"],)
        ).fetchone()[0] == 1


def test_database_failures_return_safe_500(monkeypatch, client, app):
    book = _first_book(app)
    copy = _first_active_copy(app)
    _login(client)

    def fail(*_args, **_kwargs):
        raise sqlite3.OperationalError("locked D:\\private\\library.db copies")

    monkeypatch.setattr(admin_module, "create_copy", fail)
    create_response = client.post(
        f"/admin/books/{book['id']}/copies/new", data={"barcode": "DRAFT-COPY"}
    )
    monkeypatch.setattr(admin_module, "deactivate_copy", fail)
    deactivate_response = client.post(f"/admin/copies/{copy['id']}/deactivate")

    for response in (create_response, deactivate_response):
        text = response.get_data(as_text=True)
        assert response.status_code == 500
        assert "暂时无法读取书目" in text
        assert "private" not in text
        assert "locked" not in text
        assert "sqlite" not in text.lower()


def test_copy_management_controls_are_visible_only_to_admin(client, app):
    book = _first_book(app)
    active_copy = _first_active_copy(app)
    _login(client)

    admin_detail = client.get(f"/books/{book['id']}").get_data(as_text=True)
    assert f'href="/admin/books/{book["id"]}/copies/new"' in admin_detail
    if active_copy["book_id"] == book["id"]:
        assert f'action="/admin/copies/{active_copy["id"]}/deactivate"' in admin_detail

    client.post("/auth/logout")
    _login(client, "student", "student123")
    student_detail = client.get(f"/books/{book['id']}").get_data(as_text=True)
    assert f'href="/admin/books/{book["id"]}/copies/new"' not in student_detail
    assert "/deactivate" not in student_detail


def test_copy_services_use_begin_immediate(monkeypatch, app):
    statements: list[str] = []

    def tracked_connect(path):
        connection = connect_database(path)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(services_module, "connect_database", tracked_connect)
    with app.app_context():
        book = get_db().execute("SELECT id FROM books ORDER BY id LIMIT 1").fetchone()
        copy_id = create_copy(app.config["DATABASE"], book["id"], "TRACE-COPY")
        create_statements = list(statements)
        statements.clear()
        deactivate_copy(app.config["DATABASE"], copy_id)

    assert create_statements[0] == "BEGIN IMMEDIATE"
    assert create_statements[-1] == "COMMIT"
    assert statements[0] == "BEGIN IMMEDIATE"
    assert statements[-1] == "COMMIT"


def test_repeated_init_preserves_managed_copy(app):
    with app.app_context():
        book = get_db().execute("SELECT id FROM books ORDER BY id LIMIT 1").fetchone()
        copy_id = create_copy(app.config["DATABASE"], book["id"], "MANAGED-COPY")
        init_db()
        init_db()
        row = get_db().execute(
            "SELECT book_id, barcode, is_active FROM copies WHERE id = ?", (copy_id,)
        ).fetchone()

    assert tuple(row) == (book["id"], "MANAGED-COPY", 1)
