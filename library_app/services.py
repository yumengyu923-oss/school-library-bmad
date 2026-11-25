from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .catalog import fold_search_text, is_valid_isbn, normalize_isbn
from .db import connect_database
from .domain import Conflict, Forbidden, NotFound, ValidationError

_MAX_SQLITE_INTEGER = 2**63 - 1
_MAX_ACTIVE_LOANS = 5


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


@dataclass(frozen=True)
class LoanReceipt:
    loan_id: int
    book_id: int
    copy_id: int
    borrowed_at: str
    due_at: str


@dataclass(frozen=True)
class ReturnReceipt:
    loan_id: int
    book_id: int
    copy_id: int
    returned_at: str
    hold_id: int | None = None
    hold_expires_at: str | None = None


@dataclass(frozen=True)
class ReservationReceipt:
    reservation_id: int
    book_id: int
    created_at: str
    queue_position: int


@dataclass(frozen=True)
class CancellationReceipt:
    reservation_id: int
    book_id: int
    cancelled_at: str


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


def _raise_active_loan_conflict(error: sqlite3.IntegrityError) -> None:
    if getattr(error, "sqlite_errorname", "") == "SQLITE_CONSTRAINT_UNIQUE":
        raise Conflict({"copy": "馆藏副本当前不可借。"}) from None
    raise error


def _raise_active_reservation_conflict(error: sqlite3.IntegrityError) -> None:
    if getattr(error, "sqlite_errorname", "") == "SQLITE_CONSTRAINT_UNIQUE":
        raise Conflict({"reservation": "你已经在该书目的预约队列中。"}) from None
    raise error


def _raise_lock_conflict(error: sqlite3.OperationalError) -> None:
    error_code = getattr(error, "sqlite_errorcode", None)
    if error_code is not None and error_code & 0xFF in {
        sqlite3.SQLITE_BUSY,
        sqlite3.SQLITE_LOCKED,
    }:
        raise Conflict({"operation": "系统正忙，请稍后重试操作。"}) from None
    raise error


def _utc_timestamp(now: datetime | None) -> str:
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("时间必须包含时区信息")
    normalized = moment.astimezone(timezone.utc).replace(microsecond=0)
    return normalized.strftime("%Y-%m-%dT%H:%M:%SZ")


def _loan_times(now: datetime | None) -> tuple[str, str]:
    borrowed_at = _utc_timestamp(now)
    borrowed = datetime.strptime(borrowed_at, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc
    )
    due = borrowed + timedelta(days=30)
    return (
        borrowed_at,
        due.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


def _add_hours(timestamp: str, hours: int) -> str:
    moment = datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc
    )
    return (moment + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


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

        active_loan = connection.execute(
            "SELECT 1 FROM loans WHERE copy_id = ? AND returned_at IS NULL",
            (copy_id,),
        ).fetchone()
        if active_loan is not None:
            raise Conflict({"copy": "馆藏副本仍在借阅中，不能停用。"})

        active_hold = connection.execute(
            "SELECT 1 FROM reservation_holds WHERE copy_id = ? AND released_at IS NULL",
            (copy_id,),
        ).fetchone()
        if active_hold is not None:
            raise Conflict({"copy": "馆藏副本已被预约保留，不能停用。"})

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


def borrow_copy(
    database_path: str,
    user_id: int,
    copy_id: int,
    *,
    now: datetime | None = None,
) -> LoanReceipt:
    if not 1 <= user_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("用户不存在")
    if not 1 <= copy_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("馆藏副本不存在")
    borrowed_at, due_at = _loan_times(now)

    connection = connect_database(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        user = connection.execute(
            "SELECT role FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None:
            raise NotFound("用户不存在")
        if user["role"] != "student":
            raise Forbidden("只有学生账户可以借阅馆藏副本")

        copy = connection.execute(
            "SELECT book_id, is_active FROM copies WHERE id = ?", (copy_id,)
        ).fetchone()
        if copy is None:
            raise NotFound("馆藏副本不存在")
        if not copy["is_active"]:
            raise Conflict({"copy": "馆藏副本当前不可借。"})

        active_hold = connection.execute(
            """
            SELECT 1
            FROM reservation_holds
            WHERE copy_id = ? AND released_at IS NULL
            """,
            (copy_id,),
        ).fetchone()
        if active_hold is not None:
            raise Conflict({"copy": "馆藏副本当前已被预约保留。"})

        active_loan = connection.execute(
            "SELECT 1 FROM loans WHERE copy_id = ? AND returned_at IS NULL",
            (copy_id,),
        ).fetchone()
        if active_loan is not None:
            raise Conflict({"copy": "馆藏副本当前不可借。"})

        same_book_loan = connection.execute(
            """
            SELECT 1
            FROM loans
            JOIN copies AS borrowed_copy ON borrowed_copy.id = loans.copy_id
            WHERE loans.user_id = ?
              AND loans.returned_at IS NULL
              AND borrowed_copy.book_id = ?
            LIMIT 1
            """,
            (user_id, copy["book_id"]),
        ).fetchone()
        if same_book_loan is not None:
            raise Conflict({"copy": "你已经借阅了这本书，不能重复借阅。"})

        active_loan_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM loans
            WHERE user_id = ? AND returned_at IS NULL
            """,
            (user_id,),
        ).fetchone()[0]
        if active_loan_count >= _MAX_ACTIVE_LOANS:
            raise Conflict({"copy": "你已达到 5 本借阅上限。"})

        cursor = connection.execute(
            """
            INSERT INTO loans (user_id, copy_id, borrowed_at, due_at, returned_at)
            VALUES (?, ?, ?, ?, NULL)
            """,
            (user_id, copy_id, borrowed_at, due_at),
        )
        loan_id = cursor.lastrowid
        connection.commit()
        return LoanReceipt(
            loan_id=loan_id,
            book_id=copy["book_id"],
            copy_id=copy_id,
            borrowed_at=borrowed_at,
            due_at=due_at,
        )
    except sqlite3.IntegrityError as error:
        connection.rollback()
        _raise_active_loan_conflict(error)
    except sqlite3.OperationalError as error:
        connection.rollback()
        _raise_lock_conflict(error)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def return_loan(
    database_path: str,
    user_id: int,
    loan_id: int,
    *,
    now: datetime | None = None,
) -> ReturnReceipt:
    if not 1 <= user_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("用户不存在")
    if not 1 <= loan_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("借阅记录不存在")
    returned_at = _utc_timestamp(now)

    connection = connect_database(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        user = connection.execute(
            "SELECT role FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None:
            raise NotFound("用户不存在")
        if user["role"] != "student":
            raise Forbidden("只有学生账户可以归还馆藏副本")

        loan = connection.execute(
            """
            SELECT
                loans.user_id,
                loans.copy_id,
                loans.borrowed_at,
                loans.returned_at,
                copies.book_id
            FROM loans
            JOIN copies ON copies.id = loans.copy_id
            WHERE loans.id = ?
            """,
            (loan_id,),
        ).fetchone()
        if loan is None:
            raise NotFound("借阅记录不存在")
        if loan["user_id"] != user_id:
            raise Forbidden("只能归还自己的馆藏副本")
        if loan["returned_at"] is not None:
            raise Conflict({"loan": "该借阅已经归还，不能重复归还。"})
        if returned_at < loan["borrowed_at"]:
            raise ValueError("归还时间不得早于借出时间")

        connection.execute(
            "UPDATE loans SET returned_at = ? WHERE id = ? AND returned_at IS NULL",
            (returned_at, loan_id),
        )
        queued_reservation = connection.execute(
            """
            SELECT id
            FROM reservations
            WHERE book_id = ? AND status = 'queued'
            ORDER BY created_at ASC, id ASC
            LIMIT 1
            """,
            (loan["book_id"],),
        ).fetchone()
        hold_id = None
        hold_expires_at = None
        if queued_reservation is not None:
            hold_expires_at = _add_hours(returned_at, 24)
            connection.execute(
                """
                UPDATE reservations
                SET status = 'held', updated_at = ?
                WHERE id = ? AND status = 'queued'
                """,
                (returned_at, queued_reservation["id"]),
            )
            hold_id = connection.execute(
                """
                INSERT INTO reservation_holds (
                    reservation_id, copy_id, held_at, expires_at, released_at
                ) VALUES (?, ?, ?, ?, NULL)
                """,
                (
                    queued_reservation["id"],
                    loan["copy_id"],
                    returned_at,
                    hold_expires_at,
                ),
            ).lastrowid
        connection.commit()
        return ReturnReceipt(
            loan_id=loan_id,
            book_id=loan["book_id"],
            copy_id=loan["copy_id"],
            returned_at=returned_at,
            hold_id=hold_id,
            hold_expires_at=hold_expires_at,
        )
    except sqlite3.OperationalError as error:
        connection.rollback()
        _raise_lock_conflict(error)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def create_reservation(
    database_path: str,
    user_id: int,
    book_id: int,
    *,
    now: datetime | None = None,
) -> ReservationReceipt:
    if not 1 <= user_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("用户不存在")
    if not 1 <= book_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("书目不存在")
    created_at = _utc_timestamp(now)

    connection = connect_database(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        user = connection.execute(
            "SELECT role FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None:
            raise NotFound("用户不存在")
        if user["role"] != "student":
            raise Forbidden("只有学生账户可以预约书目")

        book_exists = connection.execute(
            "SELECT 1 FROM books WHERE id = ?", (book_id,)
        ).fetchone()
        if book_exists is None:
            raise NotFound("书目不存在")

        active_loan = connection.execute(
            """
            SELECT 1
            FROM loans
            JOIN copies ON copies.id = loans.copy_id
            WHERE loans.user_id = ?
              AND copies.book_id = ?
              AND loans.returned_at IS NULL
            LIMIT 1
            """,
            (user_id, book_id),
        ).fetchone()
        if active_loan is not None:
            raise Conflict({"reservation": "你已经借阅了这本书，不能重复预约。"})

        available_copy = connection.execute(
            """
            SELECT 1
            FROM copies
            WHERE copies.book_id = ?
              AND copies.is_active = 1
              AND NOT EXISTS (
                  SELECT 1
                  FROM loans
                  WHERE loans.copy_id = copies.id
                    AND loans.returned_at IS NULL
              )
              AND NOT EXISTS (
                  SELECT 1
                  FROM reservation_holds
                  WHERE reservation_holds.copy_id = copies.id
                    AND reservation_holds.released_at IS NULL
              )
            LIMIT 1
            """,
            (book_id,),
        ).fetchone()
        if available_copy is not None:
            raise Conflict({"reservation": "该书目仍有可借副本，请直接借阅。"})

        active_reservation = connection.execute(
            """
            SELECT 1
            FROM reservations
            WHERE user_id = ? AND book_id = ?
              AND status IN ('queued', 'held')
            """,
            (user_id, book_id),
        ).fetchone()
        if active_reservation is not None:
            raise Conflict({"reservation": "你已经在该书目的预约队列中。"})

        cursor = connection.execute(
            """
            INSERT INTO reservations (
                user_id, book_id, status, created_at, updated_at
            ) VALUES (?, ?, 'queued', ?, ?)
            """,
            (user_id, book_id, created_at, created_at),
        )
        reservation_id = cursor.lastrowid
        queue_position = connection.execute(
            """
            SELECT COUNT(*)
            FROM reservations
            WHERE book_id = ? AND status = 'queued'
              AND (
                  created_at < ? OR (created_at = ? AND id <= ?)
              )
            """,
            (book_id, created_at, created_at, reservation_id),
        ).fetchone()[0]
        connection.commit()
        return ReservationReceipt(
            reservation_id=reservation_id,
            book_id=book_id,
            created_at=created_at,
            queue_position=queue_position,
        )
    except sqlite3.IntegrityError as error:
        connection.rollback()
        _raise_active_reservation_conflict(error)
    except sqlite3.OperationalError as error:
        connection.rollback()
        _raise_lock_conflict(error)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def cancel_reservation(
    database_path: str,
    user_id: int,
    reservation_id: int,
    *,
    now: datetime | None = None,
) -> CancellationReceipt:
    if not 1 <= user_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("用户不存在")
    if not 1 <= reservation_id <= _MAX_SQLITE_INTEGER:
        raise NotFound("预约不存在")
    cancelled_at = _utc_timestamp(now)

    connection = connect_database(database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        user = connection.execute(
            "SELECT role FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None:
            raise NotFound("用户不存在")
        if user["role"] != "student":
            raise Forbidden("只有学生账户可以取消预约")

        reservation = connection.execute(
            """
            SELECT user_id, book_id, status, created_at
            FROM reservations
            WHERE id = ?
            """,
            (reservation_id,),
        ).fetchone()
        if reservation is None:
            raise NotFound("预约不存在")
        if reservation["user_id"] != user_id:
            raise Forbidden("只能取消自己的预约")
        if reservation["status"] != "queued":
            raise Conflict({"reservation": "该预约当前不能取消。"})
        if cancelled_at < reservation["created_at"]:
            raise ValueError("取消时间不得早于预约创建时间")

        connection.execute(
            """
            UPDATE reservations
            SET status = 'cancelled', updated_at = ?
            WHERE id = ? AND status = 'queued'
            """,
            (cancelled_at, reservation_id),
        )
        connection.commit()
        return CancellationReceipt(
            reservation_id=reservation_id,
            book_id=reservation["book_id"],
            cancelled_at=cancelled_at,
        )
    except sqlite3.OperationalError as error:
        connection.rollback()
        _raise_lock_conflict(error)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
