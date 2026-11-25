from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone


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


@dataclass(frozen=True)
class AdminLoanListItem:
    id: int
    username: str
    book_id: int
    title: str
    barcode: str
    borrowed_at: str
    due_at: str
    returned_at: str | None


@dataclass(frozen=True)
class AdminLoanList:
    status: str
    items: list[AdminLoanListItem]
    as_of: str


@dataclass(frozen=True)
class ReservationListItem:
    id: int
    book_id: int
    title: str
    status: str
    created_at: str
    queue_position: int | None
    hold_barcode: str | None
    hold_expires_at: str | None


@dataclass(frozen=True)
class PersonalReservationList:
    items: list[ReservationListItem]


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


def list_admin_loans(
    connection: sqlite3.Connection,
    status: str | None,
    *,
    now: datetime | None = None,
) -> AdminLoanList:
    normalized_status = status if status in {"active", "returned", "overdue"} else "active"
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("查询时间必须包含时区信息")
    as_of = moment.astimezone(timezone.utc).replace(microsecond=0).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    if normalized_status == "returned":
        status_filter = "loans.returned_at IS NOT NULL"
        parameters: tuple[object, ...] = ()
    elif normalized_status == "overdue":
        status_filter = "loans.returned_at IS NULL AND loans.due_at < ?"
        parameters = (as_of,)
    else:
        status_filter = "loans.returned_at IS NULL"
        parameters = ()

    rows = connection.execute(
        f"""
        SELECT
            loans.id,
            users.username,
            books.id AS book_id,
            books.title,
            copies.barcode,
            loans.borrowed_at,
            loans.due_at,
            loans.returned_at
        FROM loans
        JOIN users ON users.id = loans.user_id
        JOIN copies ON copies.id = loans.copy_id
        JOIN books ON books.id = copies.book_id
        WHERE {status_filter}
        ORDER BY loans.borrowed_at DESC, loans.id DESC
        """,
        parameters,
    ).fetchall()
    return AdminLoanList(
        status=normalized_status,
        items=[AdminLoanListItem(**dict(row)) for row in rows],
        as_of=as_of,
    )


def list_personal_reservations(
    connection: sqlite3.Connection, user_id: int
) -> PersonalReservationList:
    rows = connection.execute(
        """
        SELECT
            reservation.id,
            books.id AS book_id,
            books.title,
            reservation.status,
            reservation.created_at,
            CASE
                WHEN reservation.status = 'queued' THEN (
                    SELECT COUNT(*)
                    FROM reservations AS queued
                    WHERE queued.book_id = reservation.book_id
                      AND queued.status = 'queued'
                      AND (
                          queued.created_at < reservation.created_at
                          OR (
                              queued.created_at = reservation.created_at
                              AND queued.id <= reservation.id
                          )
                      )
                )
                ELSE NULL
            END AS queue_position,
            hold_copy.barcode AS hold_barcode,
            active_hold.expires_at AS hold_expires_at
        FROM reservations AS reservation
        JOIN books ON books.id = reservation.book_id
        LEFT JOIN reservation_holds AS active_hold
          ON active_hold.reservation_id = reservation.id
         AND active_hold.released_at IS NULL
        LEFT JOIN copies AS hold_copy ON hold_copy.id = active_hold.copy_id
        WHERE reservation.user_id = ?
          AND reservation.status IN ('queued', 'held')
        ORDER BY reservation.created_at DESC, reservation.id DESC
        """,
        (user_id,),
    ).fetchall()
    return PersonalReservationList(
        items=[ReservationListItem(**dict(row)) for row in rows]
    )
