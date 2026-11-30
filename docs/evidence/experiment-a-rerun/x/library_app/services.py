from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .catalog import fold_search_text, is_valid_isbn, normalize_isbn
from .db import connect_database
from .domain import Conflict, Forbidden, NotFound, ValidationError

_MAX_SQLITE_INTEGER = 2**63 - 1


@dataclass(frozen=True)
class ValidatedBook:
    title: str
    author: str
    isbn: str
    normalized_isbn: str
    search_title: str
    search_author: str


@dataclass(frozen=True)
class ValidatedCopy:
    barcode: str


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


def _validate_copy(barcode: str) -> ValidatedCopy:
    cleaned_barcode = barcode.strip()
    if not cleaned_barcode:
        raise ValidationError({"barcode": "馆藏条码为必填项。"})
    return ValidatedCopy(barcode=cleaned_barcode)


def _raise_copy_conflict(error: sqlite3.IntegrityError) -> None:
    if getattr(error, "sqlite_errorname", "") == "SQLITE_CONSTRAINT_UNIQUE":
        raise Conflict({"barcode": "馆藏条码已存在。"}) from None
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


def create_copy(database_path: str, book_id: int, barcode: str) -> int:
    if not 1 <= book_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("书目不存在")

    connection = connect_database(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        book_exists = connection.execute(
            "SELECT 1 FROM books WHERE id = ?", (book_id,)
        ).fetchone()
        if book_exists is None:
            raise NotFound("书目不存在")

        copy = _validate_copy(barcode)
        cursor = connection.execute(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, ?, 1)",
            (book_id, copy.barcode),
        )
        copy_id = cursor.lastrowid
        connection.commit()
        return copy_id
    except sqlite3.IntegrityError as error:
        connection.rollback()
        _raise_copy_conflict(error)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def deactivate_copy(database_path: str, copy_id: int) -> int:
    if not 1 <= copy_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("馆藏副本不存在")

    connection = connect_database(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        copy = connection.execute(
            "SELECT book_id FROM copies WHERE id = ?", (copy_id,)
        ).fetchone()
        if copy is None:
            raise NotFound("馆藏副本不存在")

        if connection.execute(
            "SELECT 1 FROM loans WHERE copy_id = ? AND returned_at IS NULL",
            (copy_id,),
        ).fetchone() is not None:
            raise Conflict({"copy": "已借出的馆藏副本不能停用。"})

        connection.execute(
            "UPDATE copies SET is_active = 0 WHERE id = ? AND is_active = 1",
            (copy_id,),
        )
        connection.commit()
        return copy["book_id"]
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


@dataclass(frozen=True)
class LoanReceipt:
    id: int
    book_id: int
    borrowed_at: str
    due_at: str


def borrow_copy(
    database_path: str, user_id: int, copy_id: int, *, now: datetime | None = None
) -> LoanReceipt:
    """FR-5: recheck identity and availability under one independent write lock."""
    connection = connect_database(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        user = None
        if isinstance(user_id, int) and 1 <= user_id <= _MAX_SQLITE_INTEGER:
            user = connection.execute(
                "SELECT role FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        if user is None or user["role"] != "student":
            raise Forbidden("仅学生可以借阅馆藏副本。")
        if not 1 <= copy_id <= _MAX_SQLITE_INTEGER:
            raise NotFound("馆藏副本不存在")
        copy = connection.execute(
            "SELECT book_id, is_active FROM copies WHERE id = ?", (copy_id,)
        ).fetchone()
        if copy is None:
            raise NotFound("馆藏副本不存在")
        if not copy["is_active"]:
            raise Conflict({"copy": "该馆藏副本已停用，无法借阅。"})
        if connection.execute(
            "SELECT 1 FROM loans WHERE copy_id = ? AND returned_at IS NULL",
            (copy_id,),
        ).fetchone() is not None:
            raise Conflict({"copy": "该副本已被借出。"})
        instant = now if now is not None else datetime.now(timezone.utc)
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError("借阅时钟必须包含时区")
        instant = instant.astimezone(timezone.utc).replace(microsecond=0)
        borrowed_at = instant.strftime("%Y-%m-%dT%H:%M:%SZ")
        due_at = (instant + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        cursor = connection.execute(
            "INSERT INTO loans (user_id, copy_id, borrowed_at, due_at) VALUES (?, ?, ?, ?)",
            (user_id, copy_id, borrowed_at, due_at),
        )
        connection.commit()
        return LoanReceipt(cursor.lastrowid, copy["book_id"], borrowed_at, due_at)
    except sqlite3.IntegrityError as error:
        connection.rollback()
        if getattr(error, "sqlite_errorname", "") == "SQLITE_CONSTRAINT_UNIQUE":
            raise Conflict({"copy": "该副本已被借出。"}) from None
        raise
    except sqlite3.OperationalError as error:
        connection.rollback()
        if getattr(error, "sqlite_errorcode", 0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise Conflict({"copy": "系统繁忙，请稍后重试借阅。"}) from None
        raise
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
