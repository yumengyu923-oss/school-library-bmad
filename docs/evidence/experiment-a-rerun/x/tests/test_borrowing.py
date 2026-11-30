"""Story 2.1 / FR-5 / NFR-1: atomic borrowing and request boundaries."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest

import library_app.routes as routes_module
import library_app.services as services_module
from library_app.db import connect_database, get_db, init_db
from library_app.domain import Conflict, Forbidden, NotFound
from library_app.services import borrow_copy, create_copy, deactivate_copy


def identities(app):
    with app.app_context():
        db = get_db()
        users = {r["username"]: r["id"] for r in db.execute("SELECT * FROM users")}
        copy = db.execute("SELECT * FROM copies WHERE is_active = 1 ORDER BY id LIMIT 1").fetchone()
        return users, copy


def login(client, role="student"):
    assert client.post("/auth/login", data={"username": role, "password": role + "123"}).status_code == 302


def loans(app):
    with app.app_context():
        return get_db().execute("SELECT * FROM loans ORDER BY id").fetchall()


def test_success_utc_injection_and_detail(client, app):
    users, copy = identities(app)
    instant = datetime(2026, 11, 30, 20, 23, 45, 987654, tzinfo=timezone(timedelta(hours=8)))
    with app.app_context():
        receipt = borrow_copy(app.config["DATABASE"], users["student"], copy["id"], now=instant)
    row, = loans(app)
    assert row["id"] == receipt.id
    assert row["user_id"] == users["student"]
    assert row["copy_id"] == copy["id"]
    assert row["borrowed_at"] == "2026-11-30T12:23:45Z"
    assert row["due_at"] == "2026-12-30T12:23:45Z"
    assert row["returned_at"] is None
    login(client)
    text = client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert f'data-copy-id="{copy["id"]}" data-copy-status="borrowed"' in text
    assert ">已借出</span>" in text
    assert 'data-summary="available">1<' in text
    assert f'/copies/{copy["id"]}/borrow' not in text


def test_post_uses_session_identity_ignores_forged_input_and_displays_due_date(client, app):
    users, copy = identities(app)
    login(client)
    before = datetime.now(timezone.utc).replace(microsecond=0)
    response = client.post(f"/copies/{copy['id']}/borrow", data={
        "user_id": users["admin"], "due_at": "2099-01-01", "is_active": "0"})
    after = datetime.now(timezone.utc).replace(microsecond=0)
    assert response.status_code == 303
    assert response.headers["Location"].endswith(f"/books/{copy['book_id']}")
    row, = loans(app)
    assert row["user_id"] == users["student"]
    borrowed = datetime.fromisoformat(row["borrowed_at"])
    assert before <= borrowed <= after
    assert datetime.fromisoformat(row["due_at"]) - borrowed == timedelta(days=30)
    assert row["due_at"] in client.get(response.headers["Location"]).get_data(as_text=True)


def test_student_control_and_admin_cannot_borrow(client, app):
    _, copy = identities(app)
    path = f"/copies/{copy['id']}/borrow"
    anonymous = client.post(path)
    assert anonymous.status_code == 302
    assert anonymous.headers["Location"].endswith("/auth/login?next=" + path)
    login(client, "admin")
    assert client.post(path, data={"user_id": "1"}).status_code == 403
    assert path not in client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    client.post("/auth/logout")
    login(client)
    assert path in client.get(f"/books/{copy['book_id']}").get_data(as_text=True)
    assert client.get(path).status_code == 405
    assert loans(app) == []


@pytest.mark.parametrize("user", ["admin", 999999, 2**63, None])
def test_service_rechecks_identity(app, user):
    users, copy = identities(app)
    user_id = users[user] if isinstance(user, str) else user
    with app.app_context(), pytest.raises(Forbidden):
        borrow_copy(app.config["DATABASE"], user_id, copy["id"])
    assert loans(app) == []


@pytest.mark.parametrize("copy_id", [999999, 2**63])
def test_missing_copy_safe_404(client, app, copy_id):
    login(client)
    response = client.post(f"/copies/{copy_id}/borrow")
    assert response.status_code == 404
    assert "馆藏副本不存在" in response.get_data(as_text=True)
    assert loans(app) == []


def test_inactive_and_already_borrowed_conflict(client, app):
    users, copy = identities(app)
    with app.app_context():
        inactive = get_db().execute("SELECT id FROM copies WHERE is_active = 0").fetchone()[0]
    login(client)
    assert client.post(f"/copies/{inactive}/borrow").status_code == 409
    assert loans(app) == []
    assert client.post(f"/copies/{copy['id']}/borrow").status_code == 303
    response = client.post(f"/copies/{copy['id']}/borrow")
    assert response.status_code == 409
    assert "该副本已被借出" in response.get_data(as_text=True)
    assert len(loans(app)) == 1


def test_borrowed_copy_cannot_be_deactivated(client, app):
    users, copy = identities(app)
    with app.app_context():
        borrow_copy(app.config["DATABASE"], users["student"], copy["id"])
        with pytest.raises(Conflict):
            deactivate_copy(app.config["DATABASE"], copy["id"])
    login(client, "admin")
    response = client.post(f"/admin/copies/{copy['id']}/deactivate")
    assert response.status_code == 409
    assert "不能停用" in response.get_data(as_text=True)
    with app.app_context():
        assert get_db().execute("SELECT is_active FROM copies WHERE id = ?", (copy["id"],)).fetchone()[0] == 1
    assert len(loans(app)) == 1


@pytest.mark.parametrize("iteration", range(10))
def test_twenty_independent_connections_exactly_one_winner(app, monkeypatch, iteration):
    users, copy = identities(app)
    barrier = Barrier(20)
    opened = []
    def tracked(path):
        connection = connect_database(path)
        opened.append(connection)
        return connection
    monkeypatch.setattr(services_module, "connect_database", tracked)
    def compete(_):
        with app.app_context():
            barrier.wait(timeout=15)
            try:
                borrow_copy(app.config["DATABASE"], users["student"], copy["id"])
                return "success"
            except Conflict:
                return "conflict"
    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(compete, range(20)))
    assert len(opened) == 20
    assert len({id(c) for c in opened}) == 20
    assert results.count("success") == 1
    assert results.count("conflict") == 19
    assert len(loans(app)) == 1
    assert loans(app)[0]["returned_at"] is None


def test_unique_index_foreign_keys_and_reinitialization(app):
    users, copy = identities(app)
    with app.app_context():
        receipt = borrow_copy(app.config["DATABASE"], users["student"], copy["id"])
        db = get_db()
        for user_id, copy_id in [(users["student"], copy["id"]), (999999, copy["id"] + 1), (users["student"], 999999)]:
            with pytest.raises(sqlite3.IntegrityError):
                db.execute("INSERT INTO loans(user_id,copy_id,borrowed_at,due_at) VALUES(?,?,?,?)", (user_id, copy_id, receipt.borrowed_at, receipt.due_at))
            db.rollback()
        init_db()
        init_db()
        # A returned row does not count as active; no independent loan status field.
        assert "status" not in [r[1] for r in db.execute("PRAGMA table_info(loans)")]
        db.execute("INSERT INTO loans(user_id,copy_id,borrowed_at,due_at,returned_at) VALUES(?,?,?,?,?)", (users["student"], copy["id"], receipt.borrowed_at, receipt.due_at, receipt.due_at))
        db.commit()
        assert db.execute("SELECT COUNT(*) FROM loans WHERE returned_at IS NULL").fetchone()[0] == 1


def test_lock_timeout_safe_409_and_no_partial_write(client, app):
    _, copy = identities(app)
    login(client)
    app.config["DATABASE_BUSY_TIMEOUT_MS"] = 5
    with app.app_context():
        holder = connect_database(app.config["DATABASE"])
        holder.execute("BEGIN IMMEDIATE")
        try:
            response = client.post(f"/copies/{copy['id']}/borrow")
        finally:
            holder.rollback()
            holder.close()
    assert response.status_code == 409
    assert "系统繁忙" in response.get_data(as_text=True)
    assert loans(app) == []


@pytest.mark.parametrize("failure", [sqlite3.OperationalError, sqlite3.DatabaseError])
def test_database_failure_safe_500(client, app, monkeypatch, failure):
    _, copy = identities(app)
    login(client)
    def fail(*args, **kwargs):
        raise failure("SQL SELECT loans D:/private/library.db traceback")
    monkeypatch.setattr(routes_module, "borrow_copy", fail)
    response = client.post(f"/copies/{copy['id']}/borrow")
    assert response.status_code == 500
    text = response.get_data(as_text=True)
    assert "系统暂时" in text
    for private in ("SELECT", "loans", "private", "traceback"):
        assert private not in text
    assert loans(app) == []


def test_transaction_covers_checks_and_insert_and_rolls_back_failures(app, monkeypatch):
    users, copy = identities(app)
    statements = []
    def tracked(path):
        db = connect_database(path)
        db.set_trace_callback(statements.append)
        return db
    monkeypatch.setattr(services_module, "connect_database", tracked)
    with app.app_context():
        borrow_copy(app.config["DATABASE"], users["student"], copy["id"])
        assert statements[0] == "BEGIN IMMEDIATE"
        assert statements[-1] == "COMMIT"
        statements.clear()
        with pytest.raises(Conflict):
            borrow_copy(app.config["DATABASE"], users["student"], copy["id"])
        assert statements[0] == "BEGIN IMMEDIATE"
        assert statements[-1] == "ROLLBACK"


def test_scope_does_not_add_future_borrowing_limits(app):
    users, selected = identities(app)
    with app.app_context():
        create_copy(app.config["DATABASE"], selected["book_id"], "SIXTH-LOAN-COPY")
        copies = get_db().execute("SELECT id FROM copies WHERE is_active=1").fetchall()
        for copy in copies:
            borrow_copy(app.config["DATABASE"], users["student"], copy["id"])
    assert len(loans(app)) == 6  # includes multiple copies of one book


def test_stale_role_and_invalid_session_are_rejected(client, app):
    users, copy = identities(app)
    login(client)
    with app.app_context():
        db = get_db()
        db.execute("UPDATE users SET role='admin' WHERE id=?", (users["student"],))
        db.commit()
    assert client.post(f"/copies/{copy['id']}/borrow").status_code == 403
    with client.session_transaction() as session:
        session["user_id"] = 2**63
    assert client.post(f"/copies/{copy['id']}/borrow").status_code == 302
    assert loans(app) == []


def test_insert_database_failure_rolls_back_and_returns_safe_500(client, app):
    _, copy = identities(app)
    login(client)
    with app.app_context():
        db = get_db()
        db.execute("""CREATE TRIGGER fail_loan BEFORE INSERT ON loans
                      BEGIN SELECT RAISE(ABORT, 'private SQL database failure'); END""")
        db.commit()
    response = client.post(f"/copies/{copy['id']}/borrow")
    assert response.status_code == 500
    assert "private" not in response.get_data(as_text=True)
    assert loans(app) == []
    # Failure releases the transaction/connection so the next write can succeed.
    with app.app_context():
        db = get_db()
        db.execute("DROP TRIGGER fail_loan")
        db.commit()
    assert client.post(f"/copies/{copy['id']}/borrow").status_code == 303


def test_service_rejects_naive_clock_without_partial_write(app):
    users, copy = identities(app)
    with app.app_context(), pytest.raises(ValueError):
        borrow_copy(app.config["DATABASE"], users["student"], copy["id"], now=datetime(2026, 1, 1))
    assert loans(app) == []
