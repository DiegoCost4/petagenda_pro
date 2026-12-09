from flask import Blueprint, render_template
from flask_login import login_required
from app.ui import admin_required

bp = Blueprint("gerencial", __name__, url_prefix="/dashboard")


@bp.route("/")
@login_required
@admin_required
def index():
    return render_template("errors/404.html")
