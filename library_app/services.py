from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from .catalog import fold_search_text, is_valid_isbn, normalize_isbn
from .db import connect_database
from .domain import Conflict, NotFound, ValidationError

_MAX_SQLITE_INTEGER = 2**63 - 1


@dataclass(frozen=True)
class ValidatedBook:
    title: str
    author: str
    isbn: str
    normalized_isbn: str
    search_title: str
    search_author: str


def _validate_book(title: str, author: str, isbn: str) -> ValidatedBook:
    cleaned = {
        "title": title.strip(),
        "author": author.strip(),
        "isbn": isbn.strip(),
    }
    errors = {
        field: f"{label}为必填项。"
        for field, label in (("title", "题名"), ("author", "作者"), ("isbn", "ISBN"))
        if not cleaned[field]
    }
    if cleaned["isbn"] and not is_valid_isbn(cleaned["isbn"]):
        errors["isbn"] = "请输入有效的 ISBN-10 或 ISBN-13。"
    if errors:
        raise ValidationError(errors)

    return ValidatedBook(
        title=cleaned["title"],
        author=cleaned["author"],
        isbn=cleaned["isbn"],
        normalized_isbn=normalize_isbn(cleaned["isbn"]),
        search_title=fold_search_text(cleaned["title"]),
        search_author=fold_search_text(cleaned["author"]),
    )


def _raise_book_conflict(error: sqlite3.IntegrityError) -> None:
    if getattr(error, "sqlite_errorname", "") == "SQLITE_CONSTRAINT_UNIQUE":
        raise Conflict({"isbn": "ISBN 已存在。"}) from None
    raise error


def create_book(database_path: str, title: str, author: str, isbn: str) -> int:
    book = _validate_book(title, author, isbn)
    connection = connect_database(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.execute(
            """
            INSERT INTO books (
                title, author, isbn, normalized_isbn, search_title, search_author
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                book.title,
                book.author,
                book.isbn,
                book.normalized_isbn,
                book.search_title,
                book.search_author,
            ),
        )
        book_id = cursor.lastrowid
        connection.commit()
        return book_id
    except sqlite3.IntegrityError as error:
        connection.rollback()
        _raise_book_conflict(error)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def update_book(
    database_path: str, book_id: int, title: str, author: str, isbn: str
) -> None:
    if not 1 <= book_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("书目不存在")

    connection = connect_database(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        exists = connection.execute(
            "SELECT 1 FROM books WHERE id = ?", (book_id,)
        ).fetchone()
        if exists is None:
            raise NotFound("书目不存在")

        book = _validate_book(title, author, isbn)
        connection.execute(
            """
            UPDATE books
            SET title = ?, author = ?, isbn = ?, normalized_isbn = ?,
                search_title = ?, search_author = ?
            WHERE id = ?
            """,
            (
                book.title,
                book.author,
                book.isbn,
                book.normalized_isbn,
                book.search_title,
                book.search_author,
                book_id,
            ),
        )
        connection.commit()
    except sqlite3.IntegrityError as error:
        connection.rollback()
        _raise_book_conflict(error)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
