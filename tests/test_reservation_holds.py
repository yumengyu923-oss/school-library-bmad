import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier

import pytest
from werkzeug.security import generate_password_hash

import library_app.services as services_module
from library_app.db import connect_database, get_db, init_db
from library_app.domain import Conflict
from library_app.services import (
    borrow_copy,
    create_reservation,
    deactivate_copy,
    return_loan,
)


RETURNED_AT = datetime(2026, 11, 26, 1, 2, 3, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def stable_hold_clock(monkeypatch):
    """固定未显式注入的时钟，避免历史保留在日历推进后自动过期。"""
    real_timestamp = services_module._utc_timestamp
    monkeypatch.setattr(
        services_module,
        "_utc_timestamp",
        lambda now=None: real_timestamp(RETURNED_AT if now is None else now),
    )


def _login(client, username: str = "student", password: str = "student123") -> None:
    response = client.post(
        "/auth/login", data={"username": username, "password": password}
    )
    assert response.status_code == 302


def _user_id(app, username: str = "student") -> int:
    with app.app_context():
        return get_db().execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        ).fetchone()["id"]


def _add_student(app, username: str) -> int:
    with app.app_context():
        connection = get_db()
        user_id = connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'student')",
            (username, generate_password_hash("password")),
        ).lastrowid
        connection.commit()
        return user_id


def _active_copy(app):
    with app.app_context():
        return get_db().execute(
            """
            SELECT copies.*
            FROM copies
            WHERE copies.is_active = 1
              AND copies.book_id IN (
                  SELECT book_id
                  FROM copies
                  WHERE is_active = 1
                  GROUP BY book_id
                  HAVING COUNT(*) = 1
              )
            ORDER BY copies.id
            LIMIT 1
            """
        ).fetchone()


def _prepare_loan_and_queue(app, *, queue_size: int = 1):
    copy = _active_copy(app)
    borrower_id = _user_id(app)
    with app.app_context():
        loan = borrow_copy(
            app.config["DATABASE"],
            borrower_id,
            copy["id"],
            now=datetime(2026, 11, 1, tzinfo=timezone.utc),
        )
    reservations = []
    for index in range(queue_size):
        user_id = _add_student(app, f"hold-queue-{index}")
        with app.app_context():
            reservations.append(
                (
                    user_id,
                    create_reservation(
                        app.config["DATABASE"],
                        user_id,
                        copy["book_id"],
                        now=datetime(2026, 11, 2, tzinfo=timezone.utc),
                    ),
                )
            )
    return copy, borrower_id, loan, reservations


def _hold(app, copy_id: int):
    with app.app_context():
        return get_db().execute(
            "SELECT * FROM reservation_holds WHERE copy_id = ? AND released_at IS NULL",
            (copy_id,),
        ).fetchone()


def test_return_assigns_first_reservation_and_exact_24_hour_hold(app):
    copy, borrower_id, loan, reservations = _prepare_loan_and_queue(
        app, queue_size=2
    )

    with app.app_context():
        receipt = return_loan(
            app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT
        )
        connection = get_db()
        returned_loan = connection.execute(
            "SELECT returned_at FROM loans WHERE id = ?", (loan.loan_id,)
        ).fetchone()
        queue_rows = connection.execute(
            "SELECT id, status, updated_at FROM reservations ORDER BY id"
        ).fetchall()

    hold = _hold(app, copy["id"])
    assert returned_loan["returned_at"] == "2026-11-26T01:02:03Z"
    assert receipt.hold_id == hold["id"]
    assert receipt.hold_expires_at == "2026-11-27T01:02:03Z"
    assert hold["reservation_id"] == reservations[0][1].reservation_id
    assert hold["held_at"] == "2026-11-26T01:02:03Z"
    assert hold["expires_at"] == "2026-11-27T01:02:03Z"
    assert tuple(queue_rows[0]) == (
        reservations[0][1].reservation_id,
        "held",
        "2026-11-26T01:02:03Z",
    )
    assert queue_rows[1]["status"] == "queued"


def test_same_second_queue_uses_lower_reservation_id(app):
    copy, borrower_id, loan, reservations = _prepare_loan_and_queue(
        app, queue_size=2
    )

    with app.app_context():
        return_loan(app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT)

    assert reservations[0][1].reservation_id < reservations[1][1].reservation_id
    assert _hold(app, copy["id"])["reservation_id"] == reservations[0][1].reservation_id


def test_return_without_queue_creates_no_hold_and_copy_is_available(client, app):
    copy = _active_copy(app)
    borrower_id = _user_id(app)
    with app.app_context():
        loan = borrow_copy(app.config["DATABASE"], borrower_id, copy["id"])
        receipt = return_loan(app.config["DATABASE"], borrower_id, loan.loan_id)

    assert receipt.hold_id is None
    assert _hold(app, copy["id"]) is None
    _login(client)
    detail = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert f'data-copy-id="{copy["id"]}" data-copy-status="available"' in detail


def test_detail_marks_held_copy_reserved_and_excludes_it_from_available(client, app):
    copy, borrower_id, loan, _ = _prepare_loan_and_queue(app)
    with app.app_context():
        return_loan(app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT)
        other_available = get_db().execute(
            "SELECT COUNT(*) FROM copies WHERE book_id = ? AND is_active = 1 AND id != ?",
            (copy["book_id"], copy["id"]),
        ).fetchone()[0]

    _login(client)
    detail = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert f'data-copy-id="{copy["id"]}" data-copy-status="reserved"' in detail
    assert "已保留" in detail
    assert f'<dd data-summary="available">{other_available}</dd>' in detail
    assert f'action="/copies/{copy["id"]}/borrow"' not in detail


def test_holder_personal_page_shows_barcode_and_utc_expiry_only_to_owner(client, app):
    copy, borrower_id, loan, reservations = _prepare_loan_and_queue(
        app, queue_size=2
    )
    holder_id, _ = reservations[0]
    queued_id, _ = reservations[1]
    with app.app_context():
        return_loan(app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT)

    _login(client, "hold-queue-0", "password")
    holder_page = client.get("/reservations").get_data(as_text=True)
    assert copy["barcode"] in holder_page
    assert "2026-11-27T01:02:03Z" in holder_page
    assert "已保留" in holder_page
    client.post("/auth/logout")

    _login(client, "hold-queue-1", "password")
    queued_page = client.get("/reservations").get_data(as_text=True)
    assert copy["barcode"] not in queued_page
    assert "2026-11-27T01:02:03Z" not in queued_page
    assert holder_id != queued_id


def test_held_copy_does_not_count_as_available_when_another_student_queues(app):
    copy, borrower_id, loan, _ = _prepare_loan_and_queue(app)
    new_user_id = _add_student(app, "queue-after-hold")
    with app.app_context():
        return_loan(app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT)
        receipt = create_reservation(
            app.config["DATABASE"],
            new_user_id,
            copy["book_id"],
            now=datetime(2026, 11, 26, 2, tzinfo=timezone.utc),
        )

    assert receipt.queue_position == 1
    assert _hold(app, copy["id"])["released_at"] is None


def test_active_hold_blocks_other_student_borrowing(app):
    copy, borrower_id, loan, reservations = _prepare_loan_and_queue(app)
    other_id = _add_student(app, "hold-other")
    with app.app_context():
        return_loan(app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT)
        with pytest.raises(Conflict, match="保留给其他学生"):
            borrow_copy(
                app.config["DATABASE"],
                other_id,
                copy["id"],
                now=datetime(2026, 11, 26, 2, tzinfo=timezone.utc),
            )

    assert _hold(app, copy["id"])["released_at"] is None


def test_admin_cannot_deactivate_copy_with_active_hold(app):
    copy, borrower_id, loan, _ = _prepare_loan_and_queue(app)
    with app.app_context():
        return_loan(app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT)
        with pytest.raises(Conflict, match="预约保留"):
            deactivate_copy(app.config["DATABASE"], copy["id"])
        is_active = get_db().execute(
            "SELECT is_active FROM copies WHERE id = ?", (copy["id"],)
        ).fetchone()[0]

    assert is_active == 1
    assert _hold(app, copy["id"])["released_at"] is None


def test_active_hold_unique_indexes_are_database_backstops(app):
    copy, borrower_id, loan, reservations = _prepare_loan_and_queue(
        app, queue_size=2
    )
    with app.app_context():
        return_loan(app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT)
        connection = get_db()
        second_copy_id = connection.execute(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, 'HOLD-UNIQUE-2', 1)",
            (copy["book_id"],),
        ).lastrowid
        connection.commit()
        second_reservation_id = reservations[1][1].reservation_id
        with pytest.raises(
            sqlite3.IntegrityError,
            match=r"UNIQUE constraint failed: reservation_holds\.copy_id",
        ):
            connection.execute(
                "INSERT INTO reservation_holds (reservation_id, copy_id, held_at, expires_at) VALUES (?, ?, ?, ?)",
                (
                    second_reservation_id,
                    copy["id"],
                    "2026-11-26T02:00:00Z",
                    "2026-11-27T02:00:00Z",
                ),
            )
        connection.rollback()
        first_reservation_id = reservations[0][1].reservation_id
        with pytest.raises(
            sqlite3.IntegrityError,
            match=r"UNIQUE constraint failed: reservation_holds\.reservation_id",
        ):
            connection.execute(
                "INSERT INTO reservation_holds (reservation_id, copy_id, held_at, expires_at) VALUES (?, ?, ?, ?)",
                (
                    first_reservation_id,
                    second_copy_id,
                    "2026-11-26T02:00:00Z",
                    "2026-11-27T02:00:00Z",
                ),
            )


def test_hold_insert_failure_rolls_back_return_and_queue_transition(app):
    copy, borrower_id, loan, reservations = _prepare_loan_and_queue(app)
    with app.app_context():
        connection = get_db()
        connection.execute(
            """
            CREATE TRIGGER force_hold_failure
            BEFORE INSERT ON reservation_holds
            BEGIN
                SELECT RAISE(ABORT, 'forced hold failure');
            END
            """
        )
        connection.commit()
        with pytest.raises(sqlite3.IntegrityError, match="forced hold failure"):
            return_loan(
                app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT
            )
        loan_row = connection.execute(
            "SELECT returned_at FROM loans WHERE id = ?", (loan.loan_id,)
        ).fetchone()
        reservation = connection.execute(
            "SELECT status, updated_at FROM reservations WHERE id = ?",
            (reservations[0][1].reservation_id,),
        ).fetchone()

    assert loan_row["returned_at"] is None
    assert reservation["status"] == "queued"
    assert reservation["updated_at"] == "2026-11-02T00:00:00Z"
    assert _hold(app, copy["id"]) is None


def test_return_transaction_contains_loan_queue_and_hold_writes(monkeypatch, app):
    _, borrower_id, loan, _ = _prepare_loan_and_queue(app)
    statements: list[str] = []

    def tracked_connect(path):
        connection = connect_database(path)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(services_module, "connect_database", tracked_connect)
    with app.app_context():
        return_loan(app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT)

    assert statements[0] == "BEGIN IMMEDIATE"
    assert statements[-1] == "COMMIT"
    assert any("UPDATE loans SET returned_at" in statement for statement in statements)
    assert any("UPDATE reservations" in statement for statement in statements)
    assert any("INSERT INTO reservation_holds" in statement for statement in statements)


def test_concurrent_returns_allocate_distinct_reservations_and_copies(app):
    first_copy, first_borrower, first_loan, reservations = _prepare_loan_and_queue(
        app, queue_size=2
    )
    second_borrower = _add_student(app, "second-borrower")
    with app.app_context():
        second_copy_id = get_db().execute(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, 'HOLD-CONCURRENT-2', 1)",
            (first_copy["book_id"],),
        ).lastrowid
        get_db().commit()
        second_loan = borrow_copy(
            app.config["DATABASE"],
            second_borrower,
            second_copy_id,
            now=datetime(2026, 11, 1, tzinfo=timezone.utc),
        )

    barrier = Barrier(2)

    def complete_return(user_id, loan_id):
        with app.app_context():
            barrier.wait()
            return return_loan(
                app.config["DATABASE"], user_id, loan_id, now=RETURNED_AT
            )

    with ThreadPoolExecutor(max_workers=2) as executor:
        receipts = list(
            executor.map(
                lambda args: complete_return(*args),
                ((first_borrower, first_loan.loan_id), (second_borrower, second_loan.loan_id)),
            )
        )

    with app.app_context():
        holds = get_db().execute(
            "SELECT reservation_id, copy_id FROM reservation_holds WHERE released_at IS NULL"
        ).fetchall()

    assert len(receipts) == 2
    assert len(holds) == 2
    assert len({row["reservation_id"] for row in holds}) == 2
    assert len({row["copy_id"] for row in holds}) == 2
    assert {row["reservation_id"] for row in holds} == {
        receipt.reservation_id for _, receipt in reservations
    }


def test_repeated_init_preserves_active_hold(app):
    copy, borrower_id, loan, _ = _prepare_loan_and_queue(app)
    with app.app_context():
        return_loan(app.config["DATABASE"], borrower_id, loan.loan_id, now=RETURNED_AT)
        init_db()
        init_db()

    hold = _hold(app, copy["id"])
    assert hold["expires_at"] == "2026-11-27T01:02:03Z"
    assert hold["released_at"] is None
