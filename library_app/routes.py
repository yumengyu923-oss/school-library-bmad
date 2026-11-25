import sqlite3

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from .auth import login_required, student_required
from .catalog import get_book_detail, search_books
from .circulation import list_personal_loans, list_personal_reservations
from .db import get_db
from .domain import Conflict, Forbidden, NotFound
from .services import (
    borrow_copy,
    cancel_reservation,
    create_reservation,
    refresh_expired_holds,
    return_loan,
)

bp = Blueprint("main", __name__)


def _render_catalog_unavailable():
    return render_template("errors/500.html"), 500


def _render_loans_unavailable():
    return (
        render_template(
            "errors/500.html",
            error_heading="暂时无法读取借阅记录",
            error_message="系统暂时无法读取借阅记录，请稍后重试。",
        ),
        500,
    )


def _render_reservations_unavailable():
    return (
        render_template(
            "errors/500.html",
            error_heading="暂时无法读取预约",
            error_message="系统暂时无法读取预约信息，请稍后重试。",
        ),
        500,
    )


def _render_reservation_not_found():
    return (
        render_template(
            "errors/404.html",
            not_found_heading="预约不存在",
            not_found_message="请求的预约不存在或无法访问。",
        ),
        404,
    )


def _render_copy_not_found():
    return (
        render_template(
            "errors/404.html",
            not_found_heading="馆藏副本不存在",
            not_found_message="请求的馆藏副本不存在或已被移除。",
        ),
        404,
    )


def _render_loan_not_found():
    return (
        render_template(
            "errors/404.html",
            not_found_heading="借阅记录不存在",
            not_found_message="请求的借阅记录不存在或无法访问。",
        ),
        404,
    )


@bp.app_errorhandler(403)
def forbidden(error):
    return render_template("errors/403.html", forbidden_message=error.description), 403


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
        refresh_expired_holds(current_app.config["DATABASE"], book_id=book_id)
        detail = get_book_detail(get_db(), book_id)
    except NotFound:
        return render_template("errors/404.html"), 404
    except Conflict as error:
        return render_template("errors/conflict.html", message=str(error)), 409
    except sqlite3.Error:
        return _render_catalog_unavailable()
    return render_template("book_detail.html", detail=detail)


@bp.post("/copies/<int:copy_id>/borrow")
@student_required
def borrow(copy_id: int):
    try:
        receipt = borrow_copy(
            current_app.config["DATABASE"], g.user["id"], copy_id
        )
    except NotFound:
        return _render_copy_not_found()
    except Conflict as error:
        return render_template("errors/conflict.html", message=str(error)), 409
    except Forbidden:
        abort(403, description="当前账户没有访问此学生功能的权限。")
    except sqlite3.Error:
        return _render_catalog_unavailable()

    flash(f"借阅成功，应还时间：{receipt.due_at}。", "success")
    return redirect(url_for("main.book_detail", book_id=receipt.book_id), code=303)


@bp.post("/loans/<int:loan_id>/return")
@student_required
def return_loan_route(loan_id: int):
    try:
        receipt = return_loan(
            current_app.config["DATABASE"], g.user["id"], loan_id
        )
    except NotFound:
        return _render_loan_not_found()
    except Conflict as error:
        return render_template("errors/conflict.html", message=str(error)), 409
    except Forbidden:
        abort(403, description="当前账户没有权限归还该借阅。")
    except sqlite3.Error:
        return _render_catalog_unavailable()

    flash(f"归还成功，归还时间：{receipt.returned_at}。", "success")
    return redirect(url_for("main.book_detail", book_id=receipt.book_id), code=303)


@bp.get("/loans")
@student_required
def personal_loans():
    try:
        loan_list = list_personal_loans(
            get_db(), g.user["id"], request.args.get("view")
        )
    except sqlite3.Error:
        return _render_loans_unavailable()
    return render_template("loans.html", loan_list=loan_list)


@bp.post("/books/<int:book_id>/reservations")
@student_required
def reserve_book(book_id: int):
    try:
        receipt = create_reservation(
            current_app.config["DATABASE"], g.user["id"], book_id
        )
    except NotFound:
        return render_template("errors/404.html"), 404
    except Conflict as error:
        return render_template("errors/conflict.html", message=str(error)), 409
    except Forbidden:
        abort(403, description="当前账户没有访问此学生功能的权限。")
    except sqlite3.Error:
        return _render_catalog_unavailable()

    flash(f"预约成功，当前排队位置：{receipt.queue_position}。", "success")
    return redirect(url_for("main.book_detail", book_id=receipt.book_id), code=303)


@bp.get("/reservations")
@student_required
def personal_reservations():
    try:
        refresh_expired_holds(current_app.config["DATABASE"])
        reservation_list = list_personal_reservations(get_db(), g.user["id"])
    except Conflict as error:
        return render_template("errors/conflict.html", message=str(error)), 409
    except sqlite3.Error:
        return _render_reservations_unavailable()
    return render_template(
        "reservations.html", reservation_list=reservation_list
    )


@bp.post("/reservations/<int:reservation_id>/cancel")
@student_required
def cancel_reservation_route(reservation_id: int):
    try:
        cancel_reservation(
            current_app.config["DATABASE"], g.user["id"], reservation_id
        )
    except NotFound:
        return _render_reservation_not_found()
    except Conflict as error:
        return render_template("errors/conflict.html", message=str(error)), 409
    except Forbidden:
        abort(403, description="当前账户没有权限取消该预约。")
    except sqlite3.Error:
        return _render_reservations_unavailable()

    flash("预约已取消。", "success")
    return redirect(url_for("main.personal_reservations"), code=303)
