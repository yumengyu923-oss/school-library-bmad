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
from .circulation import list_admin_loans
from .db import get_db
from .domain import Conflict, NotFound, ValidationError
from .services import create_book, create_copy, deactivate_copy, update_book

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


def _render_copy_not_found():
    return (
        render_template(
            "errors/404.html",
            not_found_heading="馆藏副本不存在",
            not_found_message="请求的馆藏副本不存在或已被移除。",
        ),
        404,
    )


def _render_database_error():
    return render_template("errors/500.html"), 500


def _render_loans_database_error():
    return (
        render_template(
            "errors/500.html",
            error_heading="暂时无法读取借阅记录",
            error_message="系统暂时无法读取借阅记录，请稍后重试。",
        ),
        500,
    )


def _render_copy_form(
    *, book_id: int, barcode: str = "", errors: dict[str, str] | None = None,
    status: int = 200
):
    return (
        render_template(
            "admin/copy_form.html",
            book_id=book_id,
            barcode=barcode,
            errors=errors or {},
        ),
        status,
    )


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


@bp.route("/books/<int:book_id>/copies/new", methods=("GET", "POST"))
@admin_required
def new_copy(book_id: int):
    if request.method == "GET":
        try:
            get_book_detail(get_db(), book_id)
        except NotFound:
            return _render_not_found()
        except sqlite3.Error:
            return _render_database_error()
        return _render_copy_form(book_id=book_id)

    barcode = request.form.get("barcode", "")
    try:
        create_copy(current_app.config["DATABASE"], book_id, barcode)
    except ValidationError as error:
        return _render_copy_form(
            book_id=book_id,
            barcode=barcode,
            errors=error.field_errors,
            status=400,
        )
    except Conflict as error:
        return _render_copy_form(
            book_id=book_id,
            barcode=barcode,
            errors=error.field_errors,
            status=409,
        )
    except NotFound:
        return _render_not_found()
    except sqlite3.Error:
        return _render_database_error()

    flash("馆藏副本已新增。", "success")
    return redirect(url_for("main.book_detail", book_id=book_id), code=303)


@bp.post("/copies/<int:copy_id>/deactivate")
@admin_required
def deactivate_copy_route(copy_id: int):
    try:
        book_id = deactivate_copy(current_app.config["DATABASE"], copy_id)
    except NotFound:
        return _render_copy_not_found()
    except Conflict as error:
        return render_template("errors/conflict.html", message=str(error)), 409
    except sqlite3.Error:
        return _render_database_error()

    flash("馆藏副本已停用。", "success")
    return redirect(url_for("main.book_detail", book_id=book_id), code=303)


@bp.get("/loans")
@admin_required
def loans():
    try:
        loan_list = list_admin_loans(get_db(), request.args.get("status"))
    except sqlite3.Error:
        return _render_loans_database_error()
    return render_template("admin/loans.html", loan_list=loan_list)
