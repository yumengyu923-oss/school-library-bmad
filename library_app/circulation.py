from __future__ import annotations

import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class LoanListItem:
    id: int
    book_id: int
    title: str
    barcode: str
    borrowed_at: str
    due_at: str
    returned_at: str | None


@dataclass(frozen=True)
class PersonalLoanList:
    view: str
    items: list[LoanListItem]


def list_personal_loans(
    connection: sqlite3.Connection, user_id: int, view: str | None
) -> PersonalLoanList:
    normalized_view = view if view in {"current", "history"} else "current"
    returned_filter = (
        "loans.returned_at IS NULL"
        if normalized_view == "current"
        else "loans.returned_at IS NOT NULL"
    )
    rows = connection.execute(
        f"""
        SELECT
            loans.id,
            books.id AS book_id,
            books.title,
            copies.barcode,
            loans.borrowed_at,
            loans.due_at,
            loans.returned_at
        FROM loans
        JOIN copies ON copies.id = loans.copy_id
        JOIN books ON books.id = copies.book_id
        WHERE loans.user_id = ? AND {returned_filter}
        ORDER BY loans.borrowed_at DESC, loans.id DESC
        """,
        (user_id,),
    ).fetchall()
    return PersonalLoanList(
        view=normalized_view,
        items=[LoanListItem(**dict(row)) for row in rows],
    )
