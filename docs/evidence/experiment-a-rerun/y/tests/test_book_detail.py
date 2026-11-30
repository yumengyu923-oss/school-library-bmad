import sqlite3

import pytest

import library_app.db as db_module
import library_app.routes as routes_module
from library_app.db import get_db, init_db


def _login(client) -> None:
    response = client.post(
        "/auth/login", data={"username": "student", "password": "student123"}
    )
    assert response.status_code == 302


def _first_book_id(app) -> int:
    with app.app_context():
        return get_db().execute("SELECT id FROM books ORDER BY id LIMIT 1").fetchone()[
            "id"
        ]


def _replace_copies(app, book_id: int, copies: list[tuple[str, int]]) -> None:
    with app.app_context():
        connection = get_db()
        connection.execute("DELETE FROM copies")
        connection.executemany(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, ?, ?)",
            [(book_id, barcode, is_active) for barcode, is_active in copies],
        )
        connection.commit()


def test_detail_shows_book_summary_and_stably_sorted_copy_states(client, app):
    book_id = _first_book_id(app)
    _replace_copies(
        app,
        book_id,
        [
            ("b-002", 1),
            ("ß-code", 1),
            ("SS-CODE", 1),
            ("A-003", 1),
            ("a-001", 0),
        ],
    )
    _login(client)

    response = client.get(f"/books/{book_id}")

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "软件项目管理导论（课程演示）" in text
    assert "课程项目组" in text
    assert "978-7-300-00001-5" in text
    assert 'data-summary="total">5<' in text
    assert 'data-summary="available">4<' in text
    assert text.index("a-001") < text.index("A-003") < text.index("b-002")
    assert text.index("ß-code") < text.index("SS-CODE")
    assert text.count('data-copy-status="inactive"') == 1
    assert text.count('data-copy-status="available"') == 4
    assert text.count(">已停用</span>") == 1
    assert text.count(">可借</span>") == 4


def test_book_without_copies_has_zero_counts_and_empty_state(client, app):
    book_id = _first_book_id(app)
    _replace_copies(app, book_id, [])
    _login(client)

    response = client.get(f"/books/{book_id}")

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'data-summary="total">0<' in text
    assert 'data-summary="available">0<' in text
    assert "该书目目前没有馆藏副本" in text


def test_missing_book_returns_safe_chinese_404(client):
    _login(client)

    response = client.get("/books/999999")

    text = response.get_data(as_text=True)
    assert response.status_code == 404
    assert "书目不存在" in text
    assert "SELECT" not in text
    assert "sqlite" not in text.lower()
    assert "traceback" not in text.lower()


def test_oversized_book_id_returns_safe_chinese_404(client):
    _login(client)

    response = client.get("/books/9223372036854775808")

    text = response.get_data(as_text=True)
    assert response.status_code == 404
    assert "书目不存在" in text
    assert "traceback" not in text.lower()


def test_anonymous_detail_redirects_to_login_and_preserves_next(client, app):
    book_id = _first_book_id(app)

    response = client.get(f"/books/{book_id}")

    assert response.status_code == 302
    assert response.headers["Location"].endswith(
        f"/auth/login?next=/books/{book_id}"
    )

    login = client.post(
        "/auth/login",
        query_string={"next": f"/books/{book_id}"},
        data={"username": "student", "password": "student123"},
    )
    assert login.status_code == 302
    assert login.headers["Location"].endswith(f"/books/{book_id}")


def test_detail_database_error_returns_safe_500(monkeypatch, client, app):
    book_id = _first_book_id(app)
    _login(client)

    def fail_detail(*_args, **_kwargs):
        raise sqlite3.OperationalError("no such table: copies D:\\private\\library.db")

    monkeypatch.setattr(routes_module, "get_book_detail", fail_detail)

    response = client.get(f"/books/{book_id}")

    text = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "系统暂时无法读取书目信息" in text
    assert "no such table" not in text
    assert "private" not in text
    assert "sqlite" not in text.lower()


def test_search_result_title_links_to_detail(client, app):
    book_id = _first_book_id(app)
    _login(client)

    response = client.get("/", query_string={"q": "软件项目管理"})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert f'href="/books/{book_id}"' in text


def test_copy_barcode_is_globally_unique(app):
    with app.app_context():
        connection = get_db()
        book_ids = [
            row["id"]
            for row in connection.execute(
                "SELECT id FROM books ORDER BY id LIMIT 2"
            ).fetchall()
        ]
        connection.execute("DELETE FROM copies")
        connection.execute(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, 'UNIQUE-1', 1)",
            (book_ids[0],),
        )

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, 'UNIQUE-1', 1)",
                (book_ids[1],),
            )


def test_copy_requires_existing_book(app):
    with app.app_context(), pytest.raises(sqlite3.IntegrityError):
        get_db().execute(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (999999, 'ORPHAN-1', 1)"
        )


def test_copy_active_flag_is_boolean(app):
    book_id = _first_book_id(app)
    with app.app_context(), pytest.raises(sqlite3.IntegrityError):
        get_db().execute(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, 'BAD-ACTIVE', 2)",
            (book_id,),
        )


def test_copy_barcode_cannot_be_only_ascii_whitespace(app):
    book_id = _first_book_id(app)
    with app.app_context(), pytest.raises(sqlite3.IntegrityError):
        get_db().execute(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, ?, 1)",
            (book_id, "\t\n\r"),
        )


def test_copy_seed_assigns_expected_books_and_initial_states(app):
    with app.app_context():
        rows = get_db().execute(
            """
            SELECT b.normalized_isbn, c.barcode, c.is_active
            FROM copies AS c
            JOIN books AS b ON b.id = c.book_id
            WHERE c.barcode LIKE 'DEMO-%'
            ORDER BY c.barcode ASC
            """
        ).fetchall()

    assert [tuple(row) for row in rows] == [
        ("9787300000015", "DEMO-001-A", 1),
        ("9787300000015", "DEMO-001-B", 1),
        ("9787300000015", "DEMO-001-C", 0),
        ("9787300000022", "DEMO-002-A", 1),
        ("9787300000022", "DEMO-002-B", 1),
        ("9787300000039", "DEMO-003-A", 1),
    ]


def test_copy_seed_is_idempotent_and_preserves_existing_state(app):
    with app.app_context():
        connection = get_db()
        initial_count = connection.execute("SELECT COUNT(*) FROM copies").fetchone()[0]
        initial_inactive_state = connection.execute(
            "SELECT is_active FROM copies WHERE barcode = 'DEMO-001-C'"
        ).fetchone()[0]
        connection.execute(
            "UPDATE copies SET is_active = 1 WHERE barcode = 'DEMO-001-C'"
        )
        connection.execute(
            """
            INSERT INTO copies (book_id, barcode, is_active)
            SELECT id, 'CUSTOM-COPY', 0 FROM books ORDER BY id LIMIT 1
            """
        )
        connection.commit()

        init_db()
        init_db()

        final_count = connection.execute("SELECT COUNT(*) FROM copies").fetchone()[0]
        modified_state = connection.execute(
            "SELECT is_active FROM copies WHERE barcode = 'DEMO-001-C'"
        ).fetchone()[0]
        custom_state = connection.execute(
            "SELECT is_active FROM copies WHERE barcode = 'CUSTOM-COPY'"
        ).fetchone()[0]

    assert initial_count == 6
    assert initial_inactive_state == 0
    assert final_count == initial_count + 1
    assert modified_state == 1
    assert custom_state == 0


def test_copy_seed_does_not_ignore_unexpected_constraint_errors(monkeypatch, app):
    monkeypatch.setattr(
        db_module,
        "_DEMO_COPIES",
        (("9787300000015", "INVALID-ACTIVE", 2),),
    )

    with app.app_context(), pytest.raises(sqlite3.IntegrityError):
        db_module.init_db()
