import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier

import pytest
from werkzeug.security import generate_password_hash

import library_app.routes as routes_module
import library_app.services as services_module
from library_app.db import connect_database, get_db
from library_app.domain import Conflict
from library_app.services import (
    borrow_copy,
    cancel_reservation,
    create_copy,
    create_reservation,
    refresh_expired_holds,
    return_loan,
)


HELD_AT = datetime(2026, 12, 1, tzinfo=timezone.utc)
BEFORE_EXPIRY = datetime(2026, 12, 1, 23, 59, 59, tzinfo=timezone.utc)
AT_EXPIRY = datetime(2026, 12, 2, tzinfo=timezone.utc)


@pytest.fixture()
def before_expiry_clock(monkeypatch):
    """页面请求也使用场景时钟，避免测试随真实日期过期。"""
    original_timestamp = services_module._utc_timestamp
    monkeypatch.setattr(
        services_module,
        "_utc_timestamp",
        lambda now=None: original_timestamp(BEFORE_EXPIRY if now is None else now),
    )


def _login(client, username: str, password: str = "password") -> None:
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


def _single_active_copy(app):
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


def _prepare_hold(app, *, queued_after: int = 0):
    copy = _single_active_copy(app)
    borrower_id = _user_id(app)
    holder_id = _add_student(app, "completion-holder")
    with app.app_context():
        loan = borrow_copy(
            app.config["DATABASE"],
            borrower_id,
            copy["id"],
            now=datetime(2026, 11, 1, tzinfo=timezone.utc),
        )
        holder_reservation = create_reservation(
            app.config["DATABASE"],
            holder_id,
            copy["book_id"],
            now=datetime(2026, 11, 2, tzinfo=timezone.utc),
        )

    queued = []
    for index in range(queued_after):
        user_id = _add_student(app, f"completion-queue-{index}")
        with app.app_context():
            queued.append(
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

    with app.app_context():
        return_loan(
            app.config["DATABASE"], borrower_id, loan.loan_id, now=HELD_AT
        )
    return copy, holder_id, holder_reservation, queued


def _reservation(app, reservation_id: int):
    with app.app_context():
        return get_db().execute(
            "SELECT * FROM reservations WHERE id = ?", (reservation_id,)
        ).fetchone()


def _holds(app, copy_id: int):
    with app.app_context():
        return get_db().execute(
            "SELECT * FROM reservation_holds WHERE copy_id = ? ORDER BY id",
            (copy_id,),
        ).fetchall()


def _active_loan_count(app, copy_id: int) -> int:
    with app.app_context():
        return get_db().execute(
            "SELECT COUNT(*) FROM loans WHERE copy_id = ? AND returned_at IS NULL",
            (copy_id,),
        ).fetchone()[0]


def test_holder_borrows_before_expiry_and_completes_reservation(app):
    copy, holder_id, reservation, _ = _prepare_hold(app)

    with app.app_context():
        receipt = borrow_copy(
            app.config["DATABASE"], holder_id, copy["id"], now=BEFORE_EXPIRY
        )

    stored = _reservation(app, reservation.reservation_id)
    hold = _holds(app, copy["id"])[0]
    assert receipt.borrowed_at == "2026-12-01T23:59:59Z"
    assert receipt.due_at == "2026-12-31T23:59:59Z"
    assert stored["status"] == "completed"
    assert stored["updated_at"] == receipt.borrowed_at
    assert hold["released_at"] == receipt.borrowed_at
    assert _active_loan_count(app, copy["id"]) == 1


def test_only_holder_sees_borrow_action_for_reserved_copy(client, app, before_expiry_clock):
    copy, _, _, _ = _prepare_hold(app)
    _login(client, "completion-holder")

    holder_page = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert "借阅保留副本" in holder_page
    assert f'action="/copies/{copy["id"]}/borrow"' in holder_page
    client.post("/auth/logout")

    _login(client, "student", "student123")
    other_page = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert "借阅保留副本" not in other_page
    assert "completion-holder" not in other_page


def test_exact_expiry_expires_original_and_assigns_same_copy_to_next(app):
    copy, holder_id, original, queued = _prepare_hold(app, queued_after=1)
    next_user_id, next_reservation = queued[0]

    with app.app_context(), pytest.raises(Conflict, match="保留给其他学生"):
        borrow_copy(
            app.config["DATABASE"], holder_id, copy["id"], now=AT_EXPIRY
        )

    original_row = _reservation(app, original.reservation_id)
    next_row = _reservation(app, next_reservation.reservation_id)
    holds = _holds(app, copy["id"])
    assert original_row["status"] == "expired"
    assert original_row["updated_at"] == "2026-12-02T00:00:00Z"
    assert next_row["status"] == "held"
    assert holds[0]["released_at"] == "2026-12-02T00:00:00Z"
    assert holds[1]["reservation_id"] == next_reservation.reservation_id
    assert holds[1]["held_at"] == "2026-12-02T00:00:00Z"
    assert holds[1]["expires_at"] == "2026-12-03T00:00:00Z"
    assert next_user_id != holder_id
    assert _active_loan_count(app, copy["id"]) == 0


def test_expired_hold_without_queue_no_longer_blocks_public_borrow(app):
    copy, _, original, _ = _prepare_hold(app)
    public_user = _add_student(app, "public-after-expiry")

    with app.app_context():
        receipt = borrow_copy(
            app.config["DATABASE"], public_user, copy["id"], now=AT_EXPIRY
        )

    assert receipt.copy_id == copy["id"]
    assert _reservation(app, original.reservation_id)["status"] == "expired"
    assert _holds(app, copy["id"])[0]["released_at"] == "2026-12-02T00:00:00Z"


def test_cancelling_held_reservation_reassigns_same_copy_for_24_hours(app):
    copy, holder_id, original, queued = _prepare_hold(app, queued_after=2)
    _, first_queued = queued[0]
    _, second_queued = queued[1]
    cancelled_at = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)

    with app.app_context():
        result = cancel_reservation(
            app.config["DATABASE"],
            holder_id,
            original.reservation_id,
            now=cancelled_at,
        )

    holds = _holds(app, copy["id"])
    assert result.cancelled_at == "2026-12-01T12:00:00Z"
    assert _reservation(app, original.reservation_id)["status"] == "cancelled"
    assert _reservation(app, first_queued.reservation_id)["status"] == "held"
    assert _reservation(app, second_queued.reservation_id)["status"] == "queued"
    assert holds[0]["released_at"] == result.cancelled_at
    assert holds[1]["reservation_id"] == first_queued.reservation_id
    assert holds[1]["copy_id"] == copy["id"]
    assert holds[1]["expires_at"] == "2026-12-02T12:00:00Z"


def test_cancelling_only_hold_restores_public_availability(client, app, monkeypatch):
    copy, holder_id, original, _ = _prepare_hold(app)
    cancelled_at = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    with app.app_context():
        cancel_reservation(
            app.config["DATABASE"], holder_id, original.reservation_id, now=cancelled_at
        )

    monkeypatch.setattr(routes_module, "refresh_expired_holds", lambda *_args, **_kwargs: 0)
    _login(client, "completion-holder")
    detail = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert f'data-copy-id="{copy["id"]}" data-copy-status="available"' in detail


def test_five_loan_limit_rejects_completion_but_preserves_hold(app):
    copy, holder_id, reservation, _ = _prepare_hold(app)
    with app.app_context():
        connection = get_db()
        other_books = connection.execute(
            "SELECT id FROM books WHERE id != ? ORDER BY id LIMIT 5",
            (copy["book_id"],),
        ).fetchall()
        for index, book in enumerate(other_books):
            other_copy_id = connection.execute(
                "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, ?, 1)",
                (book["id"], f"LIMIT-HOLD-{index}"),
            ).lastrowid
            connection.execute(
                """
                INSERT INTO loans (user_id, copy_id, borrowed_at, due_at, returned_at)
                VALUES (?, ?, '2026-11-01T00:00:00Z', '2026-12-01T00:00:00Z', NULL)
                """,
                (holder_id, other_copy_id),
            )
        connection.commit()

        with pytest.raises(Conflict, match="5 本借阅上限"):
            borrow_copy(
                app.config["DATABASE"], holder_id, copy["id"], now=BEFORE_EXPIRY
            )

    assert _reservation(app, reservation.reservation_id)["status"] == "held"
    assert _holds(app, copy["id"])[0]["released_at"] is None
    assert _active_loan_count(app, copy["id"]) == 0


def test_holder_cannot_bypass_held_copy_by_borrowing_another_same_book_copy(app):
    copy, holder_id, reservation, _ = _prepare_hold(app)
    with app.app_context():
        connection = get_db()
        other_copy_id = connection.execute(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, 'OTHER-SAME-BOOK', 1)",
            (copy["book_id"],),
        ).lastrowid
        connection.commit()
        with pytest.raises(Conflict, match="请借阅为你保留"):
            borrow_copy(
                app.config["DATABASE"], holder_id, other_copy_id, now=BEFORE_EXPIRY
            )

    assert _reservation(app, reservation.reservation_id)["status"] == "held"
    assert _holds(app, copy["id"])[0]["released_at"] is None
    assert _active_loan_count(app, other_copy_id) == 0


def test_queued_student_borrowing_added_copy_completes_queue_and_frees_next(app):
    with app.app_context():
        copy = _single_active_copy(app)
        borrower_id = _user_id(app)
        queued_id = _add_student(app, "added-copy-queue")
        next_id = _add_student(app, "added-copy-next")
        database = app.config["DATABASE"]
        original_loan = borrow_copy(database, borrower_id, copy["id"], now=HELD_AT)
        queued = create_reservation(database, queued_id, copy["book_id"], now=HELD_AT)
        next_reservation = create_reservation(database, next_id, copy["book_id"], now=HELD_AT)
        added_copy_id = create_copy(database, copy["book_id"], "ADDED-FOR-QUEUED")

        borrow_copy(database, queued_id, added_copy_id, now=BEFORE_EXPIRY)

        assert _reservation(app, queued.reservation_id)["status"] == "completed"
        return_loan(database, borrower_id, original_loan.loan_id, now=BEFORE_EXPIRY)
        assert _reservation(app, next_reservation.reservation_id)["status"] == "held"
        assert _holds(app, copy["id"])[0]["reservation_id"] == next_reservation.reservation_id


def test_queue_completion_failure_rolls_back_new_loan_and_queue_state(app):
    with app.app_context():
        copy = _single_active_copy(app)
        database = app.config["DATABASE"]
        borrower_id = _user_id(app)
        queued_id = _add_student(app, "added-copy-rollback")
        borrow_copy(database, borrower_id, copy["id"], now=HELD_AT)
        queued = create_reservation(database, queued_id, copy["book_id"], now=HELD_AT)
        added_copy_id = create_copy(database, copy["book_id"], "ADDED-ROLLBACK")
        with app.app_context():
            connection = get_db()
            connection.execute("""
                CREATE TRIGGER fail_queued_completion
                BEFORE UPDATE OF status ON reservations
                WHEN OLD.status = 'queued' AND NEW.status = 'completed'
                BEGIN
                    SELECT RAISE(ABORT, 'forced queued completion failure');
                END
            """)
            connection.commit()

        with pytest.raises(sqlite3.IntegrityError, match="forced queued completion"):
            borrow_copy(database, queued_id, added_copy_id, now=BEFORE_EXPIRY)

        assert _active_loan_count(app, added_copy_id) == 0
        assert _reservation(app, queued.reservation_id)["status"] == "queued"


def test_completion_failure_rolls_back_loan_reservation_and_hold(app):
    copy, holder_id, reservation, _ = _prepare_hold(app)
    with app.app_context():
        connection = get_db()
        connection.execute(
            """
            CREATE TRIGGER fail_reservation_completion
            BEFORE UPDATE OF status ON reservations
            WHEN NEW.status = 'completed'
            BEGIN
                SELECT RAISE(ABORT, 'forced completion failure');
            END
            """
        )
        connection.commit()
        with pytest.raises(sqlite3.IntegrityError, match="forced completion failure"):
            borrow_copy(
                app.config["DATABASE"], holder_id, copy["id"], now=BEFORE_EXPIRY
            )

    assert _active_loan_count(app, copy["id"]) == 0
    assert _reservation(app, reservation.reservation_id)["status"] == "held"
    assert _holds(app, copy["id"])[0]["released_at"] is None


def test_concurrent_use_of_same_hold_creates_exactly_one_loan(app):
    copy, holder_id, reservation, _ = _prepare_hold(app)
    barrier = Barrier(2)

    def attempt():
        with app.app_context():
            barrier.wait()
            try:
                return borrow_copy(
                    app.config["DATABASE"],
                    holder_id,
                    copy["id"],
                    now=BEFORE_EXPIRY,
                )
            except Conflict as error:
                return error

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = [future.result() for future in (executor.submit(attempt), executor.submit(attempt))]

    assert sum(not isinstance(outcome, Conflict) for outcome in outcomes) == 1
    assert sum(isinstance(outcome, Conflict) for outcome in outcomes) == 1
    assert _active_loan_count(app, copy["id"]) == 1
    assert _reservation(app, reservation.reservation_id)["status"] == "completed"
    assert _holds(app, copy["id"])[0]["released_at"] is not None


def test_concurrent_held_cancel_and_return_preserve_queue_without_duplicates(app):
    first_copy, holder_id, original, queued = _prepare_hold(app, queued_after=2)
    second_borrower = _add_student(app, "cancel-return-borrower")
    with app.app_context():
        connection = get_db()
        second_copy_id = connection.execute(
            "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, 'CANCEL-RETURN-2', 1)",
            (first_copy["book_id"],),
        ).lastrowid
        connection.commit()
        second_loan = borrow_copy(
            app.config["DATABASE"],
            second_borrower,
            second_copy_id,
            now=datetime(2026, 12, 1, 1, tzinfo=timezone.utc),
        )

    barrier = Barrier(2)
    event_time = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)

    def cancel_hold():
        with app.app_context():
            barrier.wait()
            return cancel_reservation(
                app.config["DATABASE"],
                holder_id,
                original.reservation_id,
                now=event_time,
            )

    def return_second_copy():
        with app.app_context():
            barrier.wait()
            return return_loan(
                app.config["DATABASE"],
                second_borrower,
                second_loan.loan_id,
                now=event_time,
            )

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = [
            future.result()
            for future in (executor.submit(cancel_hold), executor.submit(return_second_copy))
        ]

    with app.app_context():
        active_holds = get_db().execute(
            "SELECT reservation_id, copy_id FROM reservation_holds WHERE released_at IS NULL"
        ).fetchall()

    assert len(outcomes) == 2
    assert _reservation(app, original.reservation_id)["status"] == "cancelled"
    assert {_reservation(app, item.reservation_id)["status"] for _, item in queued} == {
        "held"
    }
    assert {row["reservation_id"] for row in active_holds} == {
        item.reservation_id for _, item in queued
    }
    assert {row["copy_id"] for row in active_holds} == {
        first_copy["id"],
        second_copy_id,
    }


def test_refresh_service_processes_expiry_in_one_immediate_transaction(monkeypatch, app):
    copy, _, original, queued = _prepare_hold(app, queued_after=1)
    statements: list[str] = []

    def tracked_connect(path):
        connection = connect_database(path)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(services_module, "connect_database", tracked_connect)
    with app.app_context():
        count = refresh_expired_holds(
            app.config["DATABASE"], book_id=copy["book_id"], now=AT_EXPIRY
        )

    assert count == 1
    assert statements[0] == "BEGIN IMMEDIATE"
    assert statements[-1] == "COMMIT"
    assert _reservation(app, original.reservation_id)["status"] == "expired"
    assert _reservation(app, queued[0][1].reservation_id)["status"] == "held"
    assert any("INSERT INTO reservation_holds" in statement for statement in statements)


def test_detail_read_triggers_expiry_cleanup(client, app, monkeypatch):
    copy, _, original, _ = _prepare_hold(app)
    original_refresh = services_module.refresh_expired_holds

    def refresh_at_boundary(database_path, *, book_id=None):
        return original_refresh(database_path, book_id=book_id, now=AT_EXPIRY)

    monkeypatch.setattr(routes_module, "refresh_expired_holds", refresh_at_boundary)
    _login(client, "student", "student123")
    detail = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)

    assert _reservation(app, original.reservation_id)["status"] == "expired"
    assert f'data-copy-id="{copy["id"]}" data-copy-status="available"' in detail


def test_held_reservation_page_offers_cancel_action(client, app, before_expiry_clock):
    _, _, reservation, _ = _prepare_hold(app)
    _login(client, "completion-holder")

    page = client.get("/reservations").get_data(as_text=True)

    assert f'action="/reservations/{reservation.reservation_id}/cancel"' in page
    assert "取消预约" in page


def test_borrow_before_hold_start_is_rejected_without_state_change(app):
    copy, holder_id, reservation, _ = _prepare_hold(app)
    with app.app_context(), pytest.raises(ValueError, match="早于预约保留开始时间"):
        borrow_copy(
            app.config["DATABASE"],
            holder_id,
            copy["id"],
            now=datetime(2026, 11, 30, 23, 59, 59, tzinfo=timezone.utc),
        )

    assert _reservation(app, reservation.reservation_id)["status"] == "held"
    assert _holds(app, copy["id"])[0]["released_at"] is None
    assert _active_loan_count(app, copy["id"]) == 0
