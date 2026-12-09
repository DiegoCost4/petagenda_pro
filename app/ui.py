"""Auxiliares de apresentação (filtros Jinja e contexto de navegação).

Nada aqui altera dados: só formata valores e conta pendências para a navegação.
"""
from datetime import date
from functools import wraps
import unicodedata

from flask import abort
from flask_login import current_user

DIAS_SEMANA = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
DIAS_CURTOS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]
MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

# Próxima etapa sugerida para o avanço em um toque. Usa o mesmo endpoint de
# status já existente; nenhuma transição nova é criada.
PROXIMO_STATUS = {
    "Agendado": ("Confirmado", "Confirmar", "bi-check2"),
    "Confirmado": ("Em atendimento", "Iniciar", "bi-play-fill"),
    "Em atendimento": ("Pronto", "Marcar pronto", "bi-stars"),
    "Pronto": ("Entregue", "Entregar", "bi-bag-check"),
}


def slug(value: str) -> str:
    text = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode().lower()
    return "-".join(text.split())


def status_class(status, excluido=False):
    return "st-excluido" if excluido else f"st-{slug(status)}"


def initials(name):
    parts = [p for p in (name or "").split() if p]
    if not parts:
        return "?"
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


def data_extenso(value, com_dia=True):
    if not value:
        return "-"
    base = f"{value.day} de {MESES[value.month - 1]}"
    return f"{DIAS_SEMANA[value.weekday()]}, {base}" if com_dia else base


def data_curta(value):
    return f"{value.day:02d} {MESES_CURTOS[value.month - 1]}" if value else "-"


def duracao(minutes):
    minutes = int(minutes or 0)
    h, m = divmod(minutes, 60)
    if h and m:
        return f"{h}h{m:02d}"
    return f"{h}h" if h else f"{m}min"


def dias_ate(value, hoje=None):
    if not value:
        return None
    return (value - (hoje or date.today())).days


def admin_required(view):
    """Restringe dados gerenciais ao papel administrador (hoje, todos os usuários)."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated or getattr(current_user, "role", None) != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def register_ui(app):
    app.add_template_filter(status_class, "status_class")
    app.add_template_filter(initials, "initials")
    app.add_template_filter(data_extenso, "data_extenso")
    app.add_template_filter(data_curta, "data_curta")
    app.add_template_filter(dias_ate, "dias_ate")
    app.add_template_filter(duracao, "duracao")
    app.jinja_env.globals.update(
        PROXIMO_STATUS=PROXIMO_STATUS,
        DIAS_CURTOS=DIAS_CURTOS,
        MESES_CURTOS=MESES_CURTOS,
    )

    @app.context_processor
    def inject_navigation():
        if not current_user.is_authenticated:
            return {}
        from .models import PacoteCliente
        hoje = date.today()
        renovacoes = PacoteCliente.query.filter(
            PacoteCliente.status == "Ativo",
            PacoteCliente.data_fim < hoje,
            ~PacoteCliente.proximo_ciclo.has(),
        ).count()
        return {
            "nav_renovacoes": renovacoes,
            "is_admin": getattr(current_user, "role", None) == "admin",
            "hoje_global": hoje,
        }
