from __future__ import annotations

from functools import wraps
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db

bp = Blueprint("auth", __name__, url_prefix="/auth")
_DUMMY_PASSWORD_HASH = generate_password_hash("not-a-real-password")


def _safe_next(target: str | None) -> str | None:
    if not target:
        return None
    parts = urlsplit(target)
    if (
        parts.scheme
        or parts.netloc
        or not target.startswith("/")
        or target.startswith("//")
        or "\\" in target
    ):
        return None
    return target


@bp.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT id, username, password_hash, role FROM users WHERE username = ?",
            (username,),
        ).fetchone()

        password_hash = user["password_hash"] if user is not None else _DUMMY_PASSWORD_HASH
        password_matches = check_password_hash(password_hash, password)
        if user is None or not password_matches:
            flash("用户名或密码错误。", "error")
            return render_template("auth/login.html"), 401

        session.clear()
        session["user_id"] = user["id"]
        destination = _safe_next(request.args.get("next")) or url_for("main.index")
        return redirect(destination)

    return render_template("auth/login.html")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


def load_logged_in_user() -> None:
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return

    g.user = get_db().execute(
        "SELECT id, username, role FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if g.user is None:
        session.clear()


def _redirect_to_login():
    target = request.full_path if request.query_string else request.path
    return redirect(url_for("auth.login", next=target))


def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return _redirect_to_login()
        return view(**kwargs)

    return wrapped_view


def admin_required(view):
    """要求当前用户为管理员；匿名用户仍先进入登录流程。"""

    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return _redirect_to_login()
        if g.user["role"] != "admin":
            abort(403, description="当前账户没有访问此管理功能的权限。")
        return view(**kwargs)

    return wrapped_view


def student_required(view):
    """要求当前用户为学生；匿名用户仍先进入登录流程。"""

    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return _redirect_to_login()
        if g.user["role"] != "student":
            abort(403, description="当前账户没有访问此学生功能的权限。")
        return view(**kwargs)

    return wrapped_view


def init_app(app) -> None:
    app.before_request(load_logged_in_user)
