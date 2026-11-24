import sqlite3

from flask import Blueprint, render_template, request

from .auth import login_required
from .catalog import get_book_detail, search_books
from .db import get_db
from .domain import NotFound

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
