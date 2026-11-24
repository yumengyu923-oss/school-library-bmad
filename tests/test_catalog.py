import re
import sqlite3

import pytest

import library_app.db as db_module
import library_app.routes as routes_module
from library_app.catalog import fold_search_text, normalize_isbn
from library_app.db import get_db, init_db
from scripts.benchmark_search import (
    _percentile_nearest_rank,
    _seed_performance_books,
    _verify_workload,
)


def _login(client) -> None:
    response = client.post(
        "/auth/login", data={"username": "student", "password": "student123"}
    )
    assert response.status_code == 302


def _replace_books(app, books: list[tuple[str, str, str]]) -> None:
    with app.app_context():
        connection = get_db()
        connection.execute("DELETE FROM copies")
        connection.execute("DELETE FROM books")
        connection.executemany(
            """
            INSERT INTO books (
                title, author, isbn, normalized_isbn, search_title, search_author
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    title,
                    author,
                    isbn,
                    normalize_isbn(isbn),
                    fold_search_text(title),
                    fold_search_text(author),
                )
                for title, author, isbn in books
            ],
        )
        connection.commit()


def _book_rows(page_text: str) -> int:
    return page_text.count('data-book-id="')


def test_anonymous_user_must_log_in_before_search(client):
    response = client.get("/", query_string={"q": "数据库"})

    assert response.status_code == 302
    assert "/auth/login?next=/?q%3D" in response.headers["Location"]


def test_title_and_author_search_are_casefolded_and_stably_sorted(client, app):
    _replace_books(
        app,
        [
            ("Straße Patterns", "First Author", "9780000000002"),
            ("STRASSE Patterns", "Second Author", "9780000000019"),
            ("Other Book", "Grace Hopper", "9780000000026"),
        ],
    )
    _login(client)

    title_page = client.get("/", query_string={"q": "strasse"})
    author_page = client.get("/", query_string={"q": "GRACE HOP"})

    assert title_page.status_code == 200
    title_text = title_page.get_data(as_text=True)
    assert title_text.index("Straße Patterns") < title_text.index("STRASSE Patterns")
    assert "Other Book" not in title_text
    assert author_page.status_code == 200
    assert "Other Book" in author_page.get_data(as_text=True)


def test_complete_formatted_isbn_uses_exact_isbn_mode(client, app):
    _replace_books(
        app,
        [
            ("Target Book", "Author", "978-0-00-000003-3"),
            ("Title mentions 9780000000033", "Author", "9780000000040"),
        ],
    )
    _login(client)

    response = client.get("/", query_string={"q": "978 0-00-000003-3"})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Target Book" in text
    assert "Title mentions" not in text


def test_isbn_10_with_lowercase_x_is_normalized(client, app):
    _replace_books(
        app,
        [("ISBN Ten Book", "Author", "0-8044-2957-X")],
    )
    _login(client)

    response = client.get("/", query_string={"q": "0 8044 2957 x"})

    assert response.status_code == 200
    assert "ISBN Ten Book" in response.get_data(as_text=True)


def test_non_ascii_digits_remain_a_text_query(client, app):
    fullwidth_digits = "１２３４５６７８９０１２３"
    _replace_books(
        app,
        [(f"Archive {fullwidth_digits}", "Author", "9780000000118")],
    )
    _login(client)

    response = client.get("/", query_string={"q": fullwidth_digits})

    assert response.status_code == 200
    assert f"Archive {fullwidth_digits}" in response.get_data(as_text=True)


@pytest.mark.parametrize(
    ("query", "expected", "unexpected"),
    [
        ("%", "100% Coverage", "Plain Book"),
        ("_", "Under_score", "Plain Book"),
        ("\\", "Back\\slash", "Plain Book"),
        ("' OR 1=1 --", "没有找到", "Plain Book"),
    ],
)
def test_like_special_characters_are_literal(client, app, query, expected, unexpected):
    _replace_books(
        app,
        [
            ("100% Coverage", "Author", "9780000000057"),
            ("Under_score", "Author", "9780000000064"),
            ("Back\\slash", "Author", "9780000000071"),
            ("Plain Book", "Author", "9780000000088"),
        ],
    )
    _login(client)

    response = client.get("/", query_string={"q": query})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert expected in text
    assert unexpected not in text


def test_empty_query_is_paginated_to_twenty_and_links_keep_query(client, app):
    books = [
        (f"Book {number:02d}", "Author", f"979{number:010d}")
        for number in range(25)
    ]
    _replace_books(app, books)
    _login(client)

    first = client.get("/")
    second = client.get("/", query_string={"page": 2})

    first_text = first.get_data(as_text=True)
    second_text = second.get_data(as_text=True)
    assert _book_rows(first_text) == 20
    assert _book_rows(second_text) == 5
    assert "page=2" in first_text
    assert "page=1" in second_text


def test_whitespace_only_query_behaves_as_empty_query(client, app):
    books = [
        (f"Book {number:02d}", "Author", f"9781{number:09d}")
        for number in range(21)
    ]
    _replace_books(app, books)
    _login(client)

    response = client.get("/", query_string={"q": "  \t  "})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert _book_rows(text) == 20
    assert 'value=""' in text
    assert "下一页" in text


def test_search_pagination_link_preserves_query(client, app):
    books = [
        (f"Searchable {number:02d}", "Author", f"9791{number:09d}")
        for number in range(21)
    ]
    _replace_books(app, books)
    _login(client)

    response = client.get("/", query_string={"q": "Searchable"})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "q=Searchable" in text
    assert "page=2" in text


def test_results_are_sorted_by_folded_title_then_id_across_pages(client, app):
    books = [
        ("Zulu", "Shared Author", "9792000000006"),
        *[
            ("Same", "Shared Author", f"9782{number:09d}")
            for number in range(1, 22)
        ],
        ("Alpha", "Shared Author", "9782999999995"),
    ]
    _replace_books(app, books)
    with app.app_context():
        expected_ids = [
            str(row["id"])
            for row in get_db().execute(
                "SELECT id FROM books ORDER BY search_title ASC, id ASC"
            ).fetchall()
        ]
    _login(client)

    for query in ("", "Shared Author"):
        first = client.get("/", query_string={"q": query, "page": 1})
        second = client.get("/", query_string={"q": query, "page": 2})
        observed_ids = re.findall(
            r'data-book-id="([0-9]+)"',
            first.get_data(as_text=True) + second.get_data(as_text=True),
        )
        assert observed_ids == expected_ids


@pytest.mark.parametrize("page", ["abc", "0", "-9", ""])
def test_invalid_page_uses_first_page(client, app, page):
    _replace_books(app, [("First Book", "Author", "9780000000095")])
    _login(client)

    response = client.get("/", query_string={"page": page})

    assert response.status_code == 200
    assert "第 1 页" in response.get_data(as_text=True)
    assert "First Book" in response.get_data(as_text=True)


def test_page_beyond_last_page_has_clear_empty_state(client, app):
    _replace_books(app, [("Only Book", "Author", "9780000000101")])
    _login(client)

    response = client.get("/", query_string={"page": 999})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "本页没有书目" in text
    assert "返回第一页" in text


def test_filtered_page_beyond_last_does_not_claim_no_global_matches(client, app):
    _replace_books(app, [("Target Book", "Author", "9780000000125")])
    _login(client)

    response = client.get("/", query_string={"q": "Target", "page": 999})

    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "本页没有书目" in text
    assert "没有找到与" not in text
    assert "返回第一页" in text


def test_empty_catalog_has_clear_empty_state(client, app):
    _replace_books(app, [])
    _login(client)

    response = client.get("/")

    assert response.status_code == 200
    assert "图书馆目前暂无书目" in response.get_data(as_text=True)


def test_book_seed_is_idempotent_and_preserves_existing_data(app):
    with app.app_context():
        connection = get_db()
        initial_count = connection.execute("SELECT COUNT(*) FROM books").fetchone()[0]
        first_isbn = connection.execute(
            "SELECT normalized_isbn FROM books ORDER BY id LIMIT 1"
        ).fetchone()[0]
        connection.execute(
            "UPDATE books SET title = '人工修订的题名' WHERE normalized_isbn = ?",
            (first_isbn,),
        )
        connection.commit()

        init_db()
        init_db()

        final_count = connection.execute("SELECT COUNT(*) FROM books").fetchone()[0]
        revised_title = connection.execute(
            "SELECT title FROM books WHERE normalized_isbn = ?", (first_isbn,)
        ).fetchone()[0]

    assert initial_count == 8
    assert final_count == initial_count
    assert revised_title == "人工修订的题名"


def test_normalized_isbn_is_unique(app):
    with app.app_context():
        connection = get_db()
        existing = connection.execute(
            "SELECT normalized_isbn FROM books LIMIT 1"
        ).fetchone()[0]

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO books (
                    title, author, isbn, normalized_isbn, search_title, search_author
                ) VALUES ('Duplicate', 'Author', 'duplicate', ?, 'duplicate', 'author')
                """,
                (existing,),
            )


def test_book_seed_does_not_ignore_unexpected_constraint_errors(monkeypatch, app):
    monkeypatch.setattr(
        db_module,
        "_DEMO_BOOKS",
        (("   ", "Author", "978-9-99-999999-9"),),
    )

    with app.app_context(), pytest.raises(sqlite3.IntegrityError):
        db_module.init_db()


def test_catalog_database_error_returns_safe_message(monkeypatch, client):
    _login(client)

    def fail_search(*_args, **_kwargs):
        raise sqlite3.OperationalError("no such table: books at D:\\private\\library.db")

    monkeypatch.setattr(routes_module, "search_books", fail_search)

    response = client.get("/")

    text = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "系统暂时无法读取书目信息" in text
    assert "no such table" not in text
    assert "private" not in text
    assert "sqlite" not in text.lower()


def test_benchmark_workload_validates_expected_results(client, app):
    _seed_performance_books(app)
    _login(client)

    _verify_workload(client)


def test_percentile_nearest_rank_uses_one_based_ceiling_rank():
    samples = [1.0] * 94 + [299.0, 301.0] + [400.0] * 4

    assert _percentile_nearest_rank(samples, 0.95) == 299.0
