"""Dashboard gerencial (somente leitura, restrito a administradores)."""
from datetime import date

from flask import Blueprint, render_template, request
from flask_login import login_required

from app import analytics
from app.ui import admin_required

bp = Blueprint("gerencial", __name__, url_prefix="/dashboard")


@bp.route("/")
@login_required
@admin_required
def index():
    hoje = date.today()
    aba = request.args.get("aba", "visao")
    if aba not in {chave for chave, _, _ in analytics.ABAS}:
        aba = "visao"
    periodo = analytics.periodo_from_args(
        request.args.get("periodo"), request.args.get("inicio"), request.args.get("fim"), hoje=hoje,
    )
    dados = analytics.dados_aba(aba, periodo, hoje=hoje)
    return render_template(
        "dashboard/gerencial.html",
        aba=aba,
        abas=analytics.ABAS,
        presets=analytics.PRESETS,
        periodo=periodo,
        hoje=hoje,
        variacao=analytics.variacao,
        **dados,
    )
