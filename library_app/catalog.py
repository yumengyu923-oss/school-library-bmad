from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from .domain import NotFound

PAGE_SIZE = 20
_MAX_SQLITE_INTEGER = 2**63 - 1
_ISBN_10 = re.compile(r"[0-9]{9}[0-9X]")
_ISBN_13 = re.compile(r"[0-9]{13}")
_EMPTY_QUERY_SQL = """
    SELECT id, title, author, isbn
    FROM books
    ORDER BY search_title ASC, id ASC
    LIMIT ? OFFSET ?
"""
_ISBN_QUERY_SQL = """
    SELECT id, title, author, isbn
    FROM books
    WHERE normalized_isbn = ?
    ORDER BY search_title ASC, id ASC
    LIMIT ? OFFSET ?
"""
_TEXT_QUERY_SQL = """
    SELECT id, title, author, isbn
    FROM books
    WHERE search_title LIKE ? ESCAPE '\\'
       OR search_author LIKE ? ESCAPE '\\'
    ORDER BY search_title ASC, id ASC
    LIMIT ? OFFSET ?
"""


@dataclass(frozen=True)
class BookSearchPage:
    items: list[sqlite3.Row]
    query: str
    page: int
    has_previous: bool
    has_next: bool


@dataclass(frozen=True)
class CopyView:
    id: int
    barcode: str
    status: str
    status_label: str
    active_loan_id: int | None
    borrower_user_id: int | None
    holder_user_id: int | None


@dataclass(frozen=True)
class BookDetail:
    id: int
    title: str
    author: str
    isbn: str
    total_copies: int
    available_copies: int
    copies: list[CopyView]


def fold_search_text(value: str) -> str:
    return value.casefold()


def normalize_isbn(value: str) -> str:
    return "".join(
        character
        for character in value
        if character != "-" and not character.isspace()
    ).upper()


def is_complete_isbn_query(value: str) -> bool:
    normalized = normalize_isbn(value)
    return bool(_ISBN_10.fullmatch(normalized) or _ISBN_13.fullmatch(normalized))


def is_valid_isbn(value: str) -> bool:
    normalized = normalize_isbn(value)
    if _ISBN_10.fullmatch(normalized):
        digits = [int(character) for character in normalized[:9]]
        check_digit = 10 if normalized[-1] == "X" else int(normalized[-1])
        weighted_sum = sum(
            digit * weight for digit, weight in zip(digits, range(10, 1, -1))
        )
        return (weighted_sum + check_digit) % 11 == 0

    if _ISBN_13.fullmatch(normalized) and normalized.startswith(("978", "979")):
        weighted_sum = sum(
            int(character) * (1 if index % 2 == 0 else 3)
            for index, character in enumerate(normalized[:12])
        )
        return (10 - weighted_sum % 10) % 10 == int(normalized[-1])

    return False


def normalize_page(value: str | int | None) -> int:
    try:
        page = int(value) if value is not None else 1
    except (TypeError, ValueError):
        return 1
    return page if page >= 1 else 1


def _escape_like_literal(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search_books(
    connection: sqlite3.Connection,
    query: str | None = None,
    page: str | int | None = 1,
) -> BookSearchPage:
    cleaned_query = (query or "").strip()
    normalized_page = normalize_page(page)
    offset = (normalized_page - 1) * PAGE_SIZE

    if offset > _MAX_SQLITE_INTEGER:
        return BookSearchPage([], cleaned_query, normalized_page, True, False)

    if not cleaned_query:
        statement = _EMPTY_QUERY_SQL
        parameters: tuple[object, ...] = (PAGE_SIZE + 1, offset)
    elif is_complete_isbn_query(cleaned_query):
        statement = _ISBN_QUERY_SQL
        parameters = (normalize_isbn(cleaned_query), PAGE_SIZE + 1, offset)
    else:
        pattern = f"%{_escape_like_literal(fold_search_text(cleaned_query))}%"
        statement = _TEXT_QUERY_SQL
        parameters = (pattern, pattern, PAGE_SIZE + 1, offset)

    rows = connection.execute(statement, parameters).fetchall()

    return BookSearchPage(
        items=rows[:PAGE_SIZE],
        query=cleaned_query,
        page=normalized_page,
        has_previous=normalized_page > 1,
        has_next=len(rows) > PAGE_SIZE,
    )


def get_book_detail(connection: sqlite3.Connection, book_id: int) -> BookDetail:
    if not 1 <= book_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("书目不存在")

    book = connection.execute(
        "SELECT id, title, author, isbn FROM books WHERE id = ?", (book_id,)
    ).fetchone()
    if book is None:
        raise NotFound("书目不存在")

    rows = connection.execute(
        """
        SELECT
            copies.id,
            copies.barcode,
            copies.is_active,
            active_loan.id AS active_loan_id,
            active_loan.user_id AS borrower_user_id,
            active_hold.id AS active_hold_id,
            hold_reservation.user_id AS holder_user_id
        FROM copies
        LEFT JOIN loans AS active_loan
          ON active_loan.copy_id = copies.id
         AND active_loan.returned_at IS NULL
        LEFT JOIN reservation_holds AS active_hold
          ON active_hold.copy_id = copies.id
         AND active_hold.released_at IS NULL
        LEFT JOIN reservations AS hold_reservation
          ON hold_reservation.id = active_hold.reservation_id
        WHERE copies.book_id = ?
        ORDER BY copies.id ASC
        """,
        (book_id,),
    ).fetchall()
    rows = sorted(rows, key=lambda row: (row["barcode"].casefold(), row["id"]))
    copies = []
    for row in rows:
        if not row["is_active"]:
            status, status_label = "inactive", "已停用"
        elif row["active_loan_id"] is not None:
            status, status_label = "borrowed", "已借出"
        elif row["active_hold_id"] is not None:
            status, status_label = "reserved", "已保留"
        else:
            status, status_label = "available", "可借"
        copies.append(
            CopyView(
                id=row["id"],
                barcode=row["barcode"],
                status=status,
                status_label=status_label,
                active_loan_id=row["active_loan_id"],
                borrower_user_id=row["borrower_user_id"],
                holder_user_id=row["holder_user_id"],
            )
        )

    return BookDetail(
        id=book["id"],
        title=book["title"],
        author=book["author"],
        isbn=book["isbn"],
        total_copies=len(copies),
        available_copies=sum(copy.status == "available" for copy in copies),
        copies=copies,
    )
