import sqlite3

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from .auth import admin_required
from .catalog import get_book_detail
from .db import get_db
from .domain import Conflict, NotFound, ValidationError
from .services import create_book, update_book

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.get("/")
@admin_required
def index():
    return render_template("admin/index.html")


def _form_values() -> dict[str, str]:
    return {
        "title": request.form.get("title", ""),
        "author": request.form.get("author", ""),
        "isbn": request.form.get("isbn", ""),
    }


def _render_book_form(
    *, form: dict[str, str], errors: dict[str, str] | None = None,
    book_id: int | None = None, status: int = 200
):
    return (
        render_template(
            "admin/book_form.html",
            form=form,
            errors=errors or {},
            book_id=book_id,
        ),
        status,
    )


def _render_not_found():
    return render_template("errors/404.html"), 404


def _render_database_error():
    return render_template("errors/500.html"), 500


@bp.route("/books/new", methods=("GET", "POST"))
@admin_required
def new_book():
    form = _form_values() if request.method == "POST" else {
        "title": "",
        "author": "",
        "isbn": "",
    }
    if request.method == "GET":
        return _render_book_form(form=form)

    try:
        book_id = create_book(current_app.config["DATABASE"], **form)
    except ValidationError as error:
        return _render_book_form(form=form, errors=error.field_errors, status=400)
    except Conflict as error:
        return _render_book_form(form=form, errors=error.field_errors, status=409)
    except sqlite3.Error:
        return _render_database_error()

    flash("书目已新增。", "success")
    return redirect(url_for("main.book_detail", book_id=book_id), code=303)


@bp.route("/books/<int:book_id>/edit", methods=("GET", "POST"))
@admin_required
def edit_book(book_id: int):
    if request.method == "GET":
        try:
            detail = get_book_detail(get_db(), book_id)
        except NotFound:
            return _render_not_found()
        except sqlite3.Error:
            return _render_database_error()
        form = {
            "title": detail.title,
            "author": detail.author,
            "isbn": detail.isbn,
        }
        return _render_book_form(form=form, book_id=book_id)

    form = _form_values()
    try:
        update_book(current_app.config["DATABASE"], book_id, **form)
    except ValidationError as error:
        return _render_book_form(
            form=form, errors=error.field_errors, book_id=book_id, status=400
        )
    except Conflict as error:
        return _render_book_form(
            form=form, errors=error.field_errors, book_id=book_id, status=409
        )
    except NotFound:
        return _render_not_found()
    except sqlite3.Error:
        return _render_database_error()

    flash("书目已更新。", "success")
    return redirect(url_for("main.book_detail", book_id=book_id), code=303)
