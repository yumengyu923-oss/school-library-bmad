import sqlite3

from flask import Blueprint, render_template, request

from .auth import login_required
from .catalog import search_books
from .db import get_db

bp = Blueprint("main", __name__)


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
        return render_template("errors/500.html"), 500
    return render_template("index.html", result_page=result_page)
