import sqlite3

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from .auth import login_required, student_required
from .catalog import get_book_detail, search_books
from .db import get_db
from .domain import Conflict, Forbidden, NotFound
from .services import borrow_copy

bp = Blueprint("main", __name__)


def _render_catalog_unavailable():
    return render_template("errors/500.html"), 500


@bp.app_errorhandler(403)
def forbidden(_error):
    return render_template("errors/403.html"), 403


@bp.get("/")
@login_required
def index():
    try:
        result_page = search_books(
            get_db(),
            query=request.args.get("q", ""),
            page=request.args.get("page"),
        )
    except sqlite3.Error:
        return _render_catalog_unavailable()
    return render_template("index.html", result_page=result_page)


@bp.get("/books/<int:book_id>")
@login_required
def book_detail(book_id: int):
    try:
        detail = get_book_detail(get_db(), book_id)
    except NotFound:
        return render_template("errors/404.html"), 404
    except sqlite3.Error:
        return _render_catalog_unavailable()
    return render_template("book_detail.html", detail=detail)


@bp.post("/copies/<int:copy_id>/borrow")
@student_required
def borrow_copy_route(copy_id: int):
    try:
        book_id = borrow_copy(current_app.config["DATABASE"], copy_id, g.user["id"])
        loan = get_db().execute(
            """SELECT due_at FROM loans WHERE copy_id = ? AND user_id = ?
               ORDER BY id DESC LIMIT 1""", (copy_id, g.user["id"])
        ).fetchone()
    except Forbidden:
        return render_template("errors/403.html"), 403
    except NotFound:
        return render_template(
            "errors/404.html", not_found_heading="馆藏副本不存在",
            not_found_message="请求的馆藏副本不存在或已被移除。",
        ), 404
    except Conflict as error:
        return render_template("errors/409.html", message=str(error)), 409
    except sqlite3.Error:
        return _render_catalog_unavailable()

    flash(f"借阅成功，应还时间：{loan['due_at']}（UTC）。", "success")
    return redirect(url_for("main.book_detail", book_id=book_id), code=303)
