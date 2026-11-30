import sqlite3

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from .auth import login_required
from .catalog import get_book_detail, search_books
from .db import get_db
from .domain import Conflict, Forbidden, NotFound
from .services import borrow_copy

bp = Blueprint("main", __name__)


@bp.app_errorhandler(sqlite3.Error)
def _render_catalog_unavailable(_error=None):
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
@login_required
def borrow_copy_route(copy_id: int):
    if g.user["role"] != "student":
        abort(403)
    try:
        receipt = borrow_copy(current_app.config["DATABASE"], g.user["id"], copy_id)
    except Forbidden:
        abort(403)
    except NotFound:
        return render_template("errors/404.html", not_found_heading="馆藏副本不存在",
                               not_found_message="请求的馆藏副本不存在或已被移除。"), 404
    except Conflict as error:
        return render_template("errors/409.html", message=str(error)), 409
    except sqlite3.Error:
        return _render_catalog_unavailable()
    flash(f"借阅成功，应还时间：{receipt.due_at}（UTC）。", "success")
    return redirect(url_for("main.book_detail", book_id=receipt.book_id), code=303)
