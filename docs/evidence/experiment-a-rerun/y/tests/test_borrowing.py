from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
import sqlite3

import pytest

from library_app.catalog import get_book_detail
from library_app.db import get_db, init_db
from library_app.domain import Conflict, Forbidden, ValidationError
from library_app.services import borrow_copy, deactivate_copy
import library_app.routes as routes


def ids(app):
    with app.app_context():
        db = get_db()
        copy = db.execute('SELECT * FROM copies WHERE is_active = 1 LIMIT 1').fetchone()
        student = db.execute("SELECT id FROM users WHERE role = 'student'").fetchone()[0]
        admin = db.execute("SELECT id FROM users WHERE role = 'admin'").fetchone()[0]
        return dict(copy), student, admin


def authenticate(client, user_id):
    with client.session_transaction() as session:
        session['user_id'] = user_id


def test_borrow_success_due_date_identity_and_detail(app, client):
    copy, student, admin = ids(app)
    authenticate(client, student)
    before = datetime.now(timezone.utc).replace(microsecond=0)
    response = client.post(f"/copies/{copy['id']}/borrow", data={'user_id': admin})
    after = datetime.now(timezone.utc)
    assert response.status_code == 303
    assert response.headers['Location'].endswith(f"/books/{copy['book_id']}")
    with app.app_context():
        loan = get_db().execute('SELECT * FROM loans').fetchone()
        assert loan['user_id'] == student
        assert loan['copy_id'] == copy['id']
        borrowed = datetime.fromisoformat(loan['borrowed_at'])
        due = datetime.fromisoformat(loan['due_at'])
        assert before <= borrowed <= after
        assert due - borrowed == timedelta(days=30)
        assert loan['returned_at'] is None
        detail = get_book_detail(get_db(), copy['book_id'])
        assert detail.available_copies == 1
        assert next(c for c in detail.copies if c.id == copy['id']).status == 'borrowed'
        init_db()
        assert get_db().execute('SELECT COUNT(*) FROM loans').fetchone()[0] == 1
    text = client.get(response.headers['Location']).get_data(as_text=True)
    assert '借阅成功' in text
    assert loan['due_at'] in text
    assert 'UTC' in text
    assert '已借出' in text
    assert f'action="/copies/{copy["id"]}/borrow"' not in text
    assert client.post(f"/copies/{copy['id']}/borrow").status_code == 409


def test_permissions_methods_and_controls(app, client):
    copy, student, admin = ids(app)
    path = f"/copies/{copy['id']}/borrow"
    assert client.post(path).status_code == 302
    authenticate(client, admin)
    assert client.post(path).status_code == 403
    assert '/borrow' not in client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    authenticate(client, student)
    assert client.get(path).status_code == 405
    text = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert f'action="{path}"' in text
    with app.app_context():
        with pytest.raises(Forbidden):
            borrow_copy(app.config['DATABASE'], copy['id'], admin)
        assert get_db().execute('SELECT COUNT(*) FROM loans').fetchone()[0] == 0


@pytest.mark.parametrize('copy_id', [999999, 9223372036854775808])
def test_missing_copy(app, client, copy_id):
    _, student, _ = ids(app)
    authenticate(client, student)
    assert client.post(f'/copies/{copy_id}/borrow').status_code == 404


def test_inactive_and_borrowed_deactivation(app, client):
    copy, student, admin = ids(app)
    with app.app_context():
        inactive = get_db().execute('SELECT id FROM copies WHERE is_active = 0 LIMIT 1').fetchone()[0]
    authenticate(client, student)
    assert client.post(f'/copies/{inactive}/borrow').status_code == 409
    assert client.post(f"/copies/{copy['id']}/borrow").status_code == 303
    authenticate(client, admin)
    response = client.post(f"/admin/copies/{copy['id']}/deactivate")
    assert response.status_code == 409
    assert '不能停用' in response.get_data(as_text=True)
    with app.app_context():
        assert get_db().execute('SELECT is_active FROM copies WHERE id = ?', (copy['id'],)).fetchone()[0] == 1
        assert get_db().execute('SELECT COUNT(*) FROM loans').fetchone()[0] == 1


def test_unique_open_loan_and_returned_history(app):
    copy, student, _ = ids(app)
    with app.app_context():
        borrow_copy(app.config['DATABASE'], copy['id'], student)
        db = get_db()
        with pytest.raises(sqlite3.IntegrityError):
            db.execute('''INSERT INTO loans (user_id, copy_id, borrowed_at, due_at)
                          SELECT user_id, copy_id, borrowed_at, due_at FROM loans''')
        db.rollback()
        db.execute("UPDATE loans SET returned_at = due_at")
        db.commit()
        borrow_copy(app.config['DATABASE'], copy['id'], student)
        assert db.execute('SELECT COUNT(*) FROM loans').fetchone()[0] == 2


def test_failed_write_rolls_back_and_route_hides_database_details(app, client, monkeypatch):
    copy, student, _ = ids(app)
    with app.app_context():
        db = get_db()
        db.executescript("""CREATE TRIGGER fail_loan AFTER INSERT ON loans
                            BEGIN SELECT RAISE(ABORT, 'write failed'); END;""")
        with pytest.raises(sqlite3.IntegrityError):
            borrow_copy(app.config['DATABASE'], copy['id'], student)
        assert db.execute('SELECT COUNT(*) FROM loans').fetchone()[0] == 0
        assert get_book_detail(db, copy['book_id']).available_copies == 2
        db.execute('DROP TRIGGER fail_loan')
        db.commit()
        borrow_copy(app.config['DATABASE'], copy['id'], student)
    def fail(*args):
        raise sqlite3.OperationalError('private database details')
    monkeypatch.setattr(routes, 'borrow_copy', fail)
    authenticate(client, student)
    response = client.post(f"/copies/{copy['id']}/borrow")
    assert response.status_code == 500
    assert 'private' not in response.get_data(as_text=True)


@pytest.mark.parametrize('race', ['borrow', 'deactivate'])
def test_concurrent_writers(app, race):
    copy, student, _ = ids(app)
    barrier = Barrier(2)
    def run(operation):
        with app.app_context():
            barrier.wait(timeout=5)
            try:
                if operation == 'borrow':
                    borrow_copy(app.config['DATABASE'], copy['id'], student)
                else:
                    deactivate_copy(app.config['DATABASE'], copy['id'])
                return 'success'
            except Conflict:
                return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run, 'borrow'), pool.submit(run, race)]
        results = [future.result(timeout=10) for future in futures]
    assert sorted(results) == ['conflict', 'success']
    with app.app_context():
        db = get_db()
        active = db.execute('SELECT is_active FROM copies WHERE id = ?', (copy['id'],)).fetchone()[0]
        count = db.execute('SELECT COUNT(*) FROM loans WHERE copy_id = ?', (copy['id'],)).fetchone()[0]
        assert (active, count) in ((1, 1), (0, 0))
        if race == 'borrow':
            assert (active, count) == (1, 1)


@pytest.mark.parametrize('moment, borrowed, due', [
    (datetime(2026, 12, 1, 0, 0, 0, 987654, tzinfo=timezone(timedelta(hours=8))),
     '2026-11-30T16:00:00Z', '2026-12-30T16:00:00Z'),
    (datetime(2028, 2, 1, 0, 30, tzinfo=timezone(timedelta(hours=-5))),
     '2028-02-01T05:30:00Z', '2028-03-02T05:30:00Z'),
])
def test_injected_aware_clock_is_utc_seconds(app, moment, borrowed, due):
    copy, student, _ = ids(app)
    with app.app_context():
        borrow_copy(app.config['DATABASE'], copy_id=copy['id'], user_id=student, now=moment)
        loan = get_db().execute('SELECT borrowed_at, due_at FROM loans').fetchone()
        assert tuple(loan) == (borrowed, due)


def test_naive_clock_rejected_before_write(app):
    copy, student, _ = ids(app)
    with app.app_context():
        with pytest.raises(ValidationError):
            borrow_copy(app.config['DATABASE'], copy_id=copy['id'], user_id=student,
                        now=datetime(2026, 12, 1))
        assert get_db().execute('SELECT COUNT(*) FROM loans').fetchone()[0] == 0


def test_real_write_lock_is_conflict_and_has_no_loan(app, client):
    copy, student, _ = ids(app)
    authenticate(client, student)
    app.config['DATABASE_BUSY_TIMEOUT_MS'] = 10
    with app.app_context():
        blocker = get_db()
        blocker.execute('BEGIN IMMEDIATE')
        try:
            with pytest.raises(Conflict):
                borrow_copy(app.config['DATABASE'], copy['id'], student)
            response = client.post(f"/copies/{copy['id']}/borrow")
            assert response.status_code == 409
            assert '繁忙' in response.get_data(as_text=True)
        finally:
            blocker.rollback()
        assert get_db().execute('SELECT COUNT(*) FROM loans').fetchone()[0] == 0
        borrow_copy(app.config['DATABASE'], copy['id'], student)


@pytest.mark.parametrize('code', [sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_BUSY | (2 << 8)])
def test_sqlite_lock_codes_are_conflicts(app, monkeypatch, code):
    import library_app.services as services
    copy, student, _ = ids(app)
    class LockedConnection:
        def execute(self, *args):
            error = sqlite3.OperationalError('locked')
            error.sqlite_errorcode = code
            raise error
        def rollback(self):
            pass
        def close(self):
            pass
    monkeypatch.setattr(services, 'connect_database', lambda path: LockedConnection())
    with app.app_context(), pytest.raises(Conflict):
        borrow_copy(app.config['DATABASE'], copy['id'], student)
