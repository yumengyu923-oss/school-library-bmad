from flask import request

from library_app.auth import admin_required
from library_app.db import get_db


def _login(client, username: str, password: str) -> None:
    response = client.post(
        "/auth/login", data={"username": username, "password": password}
    )
    assert response.status_code == 302


def test_anonymous_user_is_sent_to_login_before_admin_page(client):
    response = client.get("/admin/")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/login?next=/admin/")


def test_student_cannot_view_admin_page_or_navigation(client):
    _login(client, "student", "student123")

    admin_page = client.get("/admin/")
    home_page = client.get("/")

    assert admin_page.status_code == 403
    assert "管理员工作台" not in admin_page.get_data(as_text=True)
    assert "当前账户没有访问此管理功能的权限" in admin_page.get_data(as_text=True)
    assert home_page.status_code == 200
    assert 'href="/admin/"' not in home_page.get_data(as_text=True)


def test_admin_can_view_admin_page_and_navigation(client):
    _login(client, "admin", "admin123")

    admin_page = client.get("/admin/")
    home_page = client.get("/")

    assert admin_page.status_code == 200
    assert "管理员工作台" in admin_page.get_data(as_text=True)
    assert 'href="/admin/"' in home_page.get_data(as_text=True)


def test_student_cannot_execute_admin_write_view(client, app):
    @app.post("/_test/admin-write")
    @admin_required
    def protected_write():
        connection = get_db()
        connection.execute(
            "UPDATE users SET role = ? WHERE username = 'student'",
            (request.form["role"],),
        )
        connection.commit()
        return "", 204

    _login(client, "student", "student123")

    response = client.post("/_test/admin-write", data={"role": "admin"})

    assert response.status_code == 403
    with app.app_context():
        role = get_db().execute(
            "SELECT role FROM users WHERE username = 'student'"
        ).fetchone()["role"]
    assert role == "student"


def test_admin_role_downgrade_takes_effect_on_next_request(client, app):
    _login(client, "admin", "admin123")
    with app.app_context():
        connection = get_db()
        connection.execute("UPDATE users SET role = 'student' WHERE username = 'admin'")
        connection.commit()

    admin_page = client.get("/admin/")
    home_page = client.get("/")

    assert admin_page.status_code == 403
    assert "管理员工作台" not in admin_page.get_data(as_text=True)
    assert 'href="/admin/"' not in home_page.get_data(as_text=True)


def test_deleted_admin_is_logged_out_before_admin_page(client, app):
    _login(client, "admin", "admin123")
    with app.app_context():
        connection = get_db()
        connection.execute("DELETE FROM users WHERE username = 'admin'")
        connection.commit()

    response = client.get("/admin/")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/login?next=/admin/")
    with client.session_transaction() as session:
        assert "user_id" not in session
