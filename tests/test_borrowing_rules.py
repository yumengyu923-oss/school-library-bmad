from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest

from library_app.db import get_db
from library_app.domain import Conflict
from library_app.services import borrow_copy


def _student_id(app) -> int:
    with app.app_context():
        return get_db().execute(
            "SELECT id FROM users WHERE username = 'student'"
        ).fetchone()["id"]


def _rule_copies(app, count: int = 7) -> list[tuple[int, int]]:
    """为不同书目准备一个启用副本，返回 (copy_id, book_id)。"""

    with app.app_context():
        connection = get_db()
        book_ids = [
            row["id"]
            for row in connection.execute(
                "SELECT id FROM books ORDER BY id LIMIT ?", (count,)
            ).fetchall()
        ]
        assert len(book_ids) == count
        prepared = []
        for book_id in book_ids:
            cursor = connection.execute(
                "INSERT INTO copies (book_id, barcode, is_active) VALUES (?, ?, 1)",
                (book_id, f"RULE-{book_id}"),
            )
            prepared.append((cursor.lastrowid, book_id))
        connection.commit()
    return prepared


def _active_count(app, user_id: int) -> int:
    with app.app_context():
        return get_db().execute(
            "SELECT COUNT(*) FROM loans WHERE user_id = ? AND returned_at IS NULL",
            (user_id,),
        ).fetchone()[0]


def test_student_with_four_other_books_can_borrow_fifth(app):
    copies = _rule_copies(app, 5)
    student_id = _student_id(app)
    with app.app_context():
        for copy_id, _book_id in copies[:4]:
            borrow_copy(app.config["DATABASE"], student_id, copy_id)

        receipt = borrow_copy(app.config["DATABASE"], student_id, copies[4][0])

    assert receipt.copy_id == copies[4][0]
    assert _active_count(app, student_id) == 5


def test_student_with_five_active_loans_cannot_borrow_sixth(app):
    copies = _rule_copies(app, 6)
    student_id = _student_id(app)
    with app.app_context():
        for copy_id, _book_id in copies[:5]:
            borrow_copy(app.config["DATABASE"], student_id, copy_id)

        with pytest.raises(Conflict, match="达到 5 本借阅上限"):
            borrow_copy(app.config["DATABASE"], student_id, copies[5][0])

    assert _active_count(app, student_id) == 5
    with app.app_context():
        assert get_db().execute(
            "SELECT COUNT(*) FROM loans WHERE copy_id = ?", (copies[5][0],)
        ).fetchone()[0] == 0


def test_student_cannot_borrow_second_copy_of_same_book(app):
    student_id = _student_id(app)
    with app.app_context():
        copies = get_db().execute(
            """
            SELECT id, book_id
            FROM copies
            WHERE is_active = 1
            GROUP BY id, book_id
            HAVING book_id = (
                SELECT book_id
                FROM copies
                WHERE is_active = 1
                GROUP BY book_id
                HAVING COUNT(*) >= 2
                ORDER BY book_id
                LIMIT 1
            )
            ORDER BY id
            LIMIT 2
            """
        ).fetchall()
        assert len(copies) == 2
        borrow_copy(app.config["DATABASE"], student_id, copies[0]["id"])

        with pytest.raises(Conflict, match="不能重复借阅"):
            borrow_copy(app.config["DATABASE"], student_id, copies[1]["id"])

    assert _active_count(app, student_id) == 1


def test_returned_history_does_not_count_toward_limit_or_same_book(app):
    copies = _rule_copies(app, 6)
    student_id = _student_id(app)
    borrowed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    due = borrowed + timedelta(days=30)
    returned = borrowed + timedelta(days=2)
    timestamp = lambda value: value.strftime("%Y-%m-%dT%H:%M:%SZ")
    with app.app_context():
        connection = get_db()
        connection.executemany(
            """
            INSERT INTO loans (
                user_id, copy_id, borrowed_at, due_at, returned_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            [
                (
                    student_id,
                    copy_id,
                    timestamp(borrowed),
                    timestamp(due),
                    timestamp(returned),
                )
                for copy_id, _book_id in copies[:5]
            ],
        )
        connection.commit()

        second_same_book = connection.execute(
            """
            INSERT INTO copies (book_id, barcode, is_active)
            VALUES (?, 'RULE-HISTORY-SAME-BOOK', 1)
            """,
            (copies[0][1],),
        ).lastrowid
        connection.commit()
        receipt = borrow_copy(
            app.config["DATABASE"], student_id, second_same_book
        )

    assert receipt.copy_id == second_same_book
    assert _active_count(app, student_id) == 1


def test_two_connections_compete_for_last_student_slot(app):
    copies = _rule_copies(app, 6)
    student_id = _student_id(app)
    with app.app_context():
        for copy_id, _book_id in copies[:4]:
            borrow_copy(app.config["DATABASE"], student_id, copy_id)

    barrier = Barrier(2)

    def attempt(copy_id: int) -> str:
        with app.app_context():
            barrier.wait(timeout=10)
            try:
                borrow_copy(app.config["DATABASE"], student_id, copy_id)
            except Conflict as error:
                assert "5 本借阅上限" in str(error)
                return "conflict"
            return "success"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(attempt, [copies[4][0], copies[5][0]]))

    assert results.count("success") == 1
    assert results.count("conflict") == 1
    assert _active_count(app, student_id) == 5


def test_active_user_loan_index_exists(app):
    with app.app_context():
        indexes = {
            row["name"]: row
            for row in get_db().execute("PRAGMA index_list('loans')").fetchall()
        }
        sql = get_db().execute(
            "SELECT sql FROM sqlite_master WHERE name = 'idx_loans_user_active'"
        ).fetchone()["sql"]

    assert "idx_loans_user_active" in indexes
    assert "WHERE returned_at IS NULL" in sql
