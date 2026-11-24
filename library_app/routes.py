from flask import Blueprint, render_template

from .auth import login_required

bp = Blueprint("main", __name__)


@bp.app_errorhandler(403)
def forbidden(_error):
    return render_template("errors/403.html"), 403


@bp.get("/")
@login_required
def index():
    return render_template("index.html")
