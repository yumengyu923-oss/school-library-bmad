from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from werkzeug.security import check_password_hash, generate_password_hash

from library_app import create_app
from library_app.db import get_db, init_db


def test_unauthenticated_user_is_redirected_to_login(client):
    response = client.get("/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/login?next=/")


def test_student_can_log_in_and_session_only_contains_user_id(client):
    response = client.post(
        "/auth/login", data={"username": "student", "password": "student123"}
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")

    with client.session_transaction() as session:
        assert set(session) == {"user_id"}

    page = client.get("/")
    assert page.status_code == 200
    assert "student" in page.get_data(as_text=True)


def test_admin_can_log_in(client, app):
    response = client.post(
        "/auth/login", data={"username": "admin", "password": "admin123"}
    )
    assert response.status_code == 302
    page = client.get("/")
    assert page.status_code == 200
    assert "检索学校图书馆书目" in page.get_data(as_text=True)
    assert "admin（管理员）" in page.get_data(as_text=True)

    with app.app_context():
        admin_id = get_db().execute(
            "SELECT id FROM users WHERE username = 'admin'"
        ).fetchone()["id"]
    with client.session_transaction() as session:
        assert dict(session) == {"user_id": admin_id}


def test_unknown_user_and_wrong_password_share_the_same_error(client):
    unknown = client.post(
        "/auth/login", data={"username": "nobody", "password": "wrong"}
    )
    wrong_password = client.post(
        "/auth/login", data={"username": "student", "password": "wrong"}
    )

    assert unknown.status_code == wrong_password.status_code == 401
    assert "用户名或密码错误" in unknown.get_data(as_text=True)
    assert "用户名或密码错误" in wrong_password.get_data(as_text=True)
    assert unknown.get_data() == wrong_password.get_data()
    with client.session_transaction() as session:
        assert "user_id" not in session


def test_logout_clears_session_and_protected_page_requires_login(client):
    client.post("/auth/login", data={"username": "student", "password": "student123"})
    response = client.post("/auth/logout")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/login")
    assert client.get("/").status_code == 302

    repeated = client.post("/auth/logout")
    assert repeated.status_code == 302


@pytest.mark.parametrize(
    "target",
    [
        "https://example.com/phishing",
        "//example.com/phishing",
        "/\\example.com/phishing",
    ],
)
def test_external_next_url_is_not_used(client, target):
    response = client.post(
        "/auth/login",
        query_string={"next": target},
        data={"username": "student", "password": "student123"},
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/"


def test_safe_internal_next_path_preserves_query_string(client):
    response = client.post(
        "/auth/login",
        query_string={"next": "/?q=distributed+systems"},
        data={"username": "student", "password": "student123"},
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/?q=distributed+systems"


def test_login_required_preserves_original_query_string(client):
    response = client.get("/", query_string={"q": "distributed systems"})

    assert response.status_code == 302
    location = urlsplit(response.headers["Location"])
    assert location.path == "/auth/login"
    assert parse_qs(location.query) == {"next": ["/?q=distributed+systems"]}


def test_demo_passwords_are_hashed(app):
    with app.app_context():
        users = get_db().execute(
            "SELECT username, password_hash FROM users ORDER BY username"
        ).fetchall()

    assert [user["username"] for user in users] == [
        "admin",
        "student",
        "student2",
        "student3",
    ]
    hashes = {user["username"]: user["password_hash"] for user in users}
    assert hashes["student"] != "student123"
    assert hashes["student2"] != "student2123"
    assert hashes["student3"] != "student3123"
    assert hashes["admin"] != "admin123"
    assert check_password_hash(hashes["student"], "student123")
    assert check_password_hash(hashes["student2"], "student2123")
    assert check_password_hash(hashes["student3"], "student3123")
    assert check_password_hash(hashes["admin"], "admin123")


def test_initialization_is_idempotent(app):
    with app.app_context():
        connection = get_db()
        reader_hash = generate_password_hash("reader-password")
        connection.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            ("reader", reader_hash, "student"),
        )
        connection.execute(
            "UPDATE users SET role = 'admin' WHERE username = 'student'"
        )
        connection.commit()
        init_db()
        init_db()
        users = connection.execute(
            "SELECT username, password_hash, role FROM users ORDER BY username"
        ).fetchall()

    assert len(users) == 5
    users_by_name = {user["username"]: dict(user) for user in users}
    assert users_by_name["student"]["role"] == "admin"
    assert users_by_name["student2"]["role"] == "student"
    assert users_by_name["student3"]["role"] == "student"
    assert users_by_name["reader"] == {
        "username": "reader",
        "password_hash": reader_hash,
        "role": "student",
    }


def test_deleted_user_is_removed_from_session_on_next_request(client, app):
    client.post("/auth/login", data={"username": "student", "password": "student123"})
    with app.app_context():
        connection = get_db()
        connection.execute("DELETE FROM users WHERE username = 'student'")
        connection.commit()

    response = client.get("/")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/login?next=/")
    with client.session_transaction() as session:
        assert "user_id" not in session


def test_role_change_is_visible_on_next_request(client, app):
    client.post("/auth/login", data={"username": "student", "password": "student123"})
    with app.app_context():
        connection = get_db()
        connection.execute(
            "UPDATE users SET role = 'admin' WHERE username = 'student'"
        )
        connection.commit()

    page = client.get("/")

    assert page.status_code == 200
    assert "student（管理员）" in page.get_data(as_text=True)


def test_init_db_command_initializes_fresh_database(tmp_path):
    database = tmp_path / "cli-library.sqlite"
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "DATABASE": str(database),
            "DATABASE_BUSY_TIMEOUT_MS": 1000,
        }
    )

    result = app.test_cli_runner().invoke(args=["init-db"])

    assert result.exit_code == 0, result.output
    assert "数据库已初始化" in result.output
    with app.app_context():
        usernames = [
            row["username"]
            for row in get_db().execute(
                "SELECT username FROM users ORDER BY username"
            ).fetchall()
        ]
    assert usernames == ["admin", "student", "student2", "student3"]


def test_default_configuration_uses_instance_database_and_random_secret(monkeypatch):
    monkeypatch.setenv("LIBRARY_SECRET_KEY", "")
    first = create_app({"TESTING": True})
    second = create_app({"TESTING": True})

    assert Path(first.config["DATABASE"]) == Path(first.instance_path) / "library.db"
    assert first.config["SECRET_KEY"]
    assert first.config["SECRET_KEY"] != "dev-only-change-me"
    assert first.config["SECRET_KEY"] != second.config["SECRET_KEY"]


def test_tests_use_temporary_database(app, tmp_path):
    database = Path(app.config["DATABASE"]).resolve()
    assert database.parent == tmp_path.resolve()
    assert database.name == "test-library.sqlite"
