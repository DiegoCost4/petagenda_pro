from datetime import date, datetime, timedelta
from decimal import Decimal
from flask import Blueprint, render_template
from flask_login import login_required
from markupsafe import Markup, escape
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload, selectinload
from app.extensions import db
from app.models import Agendamento, AgendamentoServico, Tutor, Pet, Pagamento, PacoteCliente, Hospedagem, HospedagemPet
from app.package_cycles import pendencias
from app.utils import brl, free_windows

bp = Blueprint("dashboard", __name__)


@bp.app_template_filter("brl")
def brl_filter(value):
    return Markup('<span class="sensitive-value">') + escape(brl(value)) + Markup('</span>')


@bp.app_template_filter("brl_plain")
def brl_plain_filter(value):
    return brl(value)


@bp.route("/")
@login_required
def index():
    hoje = date.today()
    agendamentos_hoje = (
        Agendamento.query.filter_by(data=hoje).filter(Agendamento.excluido_em.is_(None))
        .options(
            joinedload(Agendamento.pet), joinedload(Agendamento.tutor), joinedload(Agendamento.servico),
            selectinload(Agendamento.servicos_itens).joinedload(AgendamentoServico.servico),
            joinedload(Agendamento.pacote_uso), joinedload(Agendamento.pagamento),
        )
        .order_by(Agendamento.hora_inicio).all()
    )
    ativos_hoje = [a for a in agendamentos_hoje if a.status not in ["Cancelado", "Faltou"]]
    # Mesma regra de "previsto" já usada: atendimentos ativos + pacotes iniciados/pagos hoje + hospedagens que entram hoje.
    pacotes_hoje = PacoteCliente.query.filter(
        PacoteCliente.status != "Cancelado",
        or_(PacoteCliente.data_inicio == hoje, PacoteCliente.data_pagamento == hoje),
    ).all()
    total_previsto = (
        sum((Decimal(a.valor or 0) for a in ativos_hoje), Decimal("0"))
        + sum((Decimal(p.valor or 0) for p in pacotes_hoje), Decimal("0"))
        + sum((Decimal(h.total or 0) for h in Hospedagem.query.filter(Hospedagem.entrada == hoje, Hospedagem.status != "Cancelado").all()), Decimal("0"))
    )
    total_recebido = db_total_recebido(hoje, hoje)
    proximo = next((a for a in ativos_hoje if a.status in ["Agendado", "Confirmado", "Em atendimento"]), None)

    status_count = {}
    for a in agendamentos_hoje:
        status_count[a.status] = status_count.get(a.status, 0) + 1

    agora = datetime.now().strftime("%H:%M")
    em_andamento = [a for a in ativos_hoje if a.status in {"Em atendimento", "Pronto"}]
    a_seguir = [a for a in ativos_hoje if a.status in {"Agendado", "Confirmado"} and a.hora_fim >= agora][:4]
    concluidos = [a for a in ativos_hoje if a.status == "Entregue"]
    a_receber_hoje = [a for a in ativos_hoje if not a.pago and Decimal(a.valor or 0) > 0]

    pacotes_vencendo = PacoteCliente.query.filter(
        PacoteCliente.status == "Ativo", PacoteCliente.data_fim >= hoje, PacoteCliente.data_fim <= hoje + timedelta(days=7),
    ).count()
    pacotes_nao_pagos = PacoteCliente.query.filter(PacoteCliente.pago.is_(False), PacoteCliente.status != "Cancelado").count()
    inicio_pend = hoje - timedelta(days=30)
    pendentes_anteriores = (
        db.session.query(func.count(Agendamento.id), func.coalesce(func.sum(Agendamento.valor), 0))
        .filter(
            Agendamento.data >= inicio_pend, Agendamento.data < hoje, Agendamento.excluido_em.is_(None),
            Agendamento.status.notin_(["Cancelado", "Faltou"]), Agendamento.pago.is_(False), Agendamento.valor > 0,
        ).one()
    )
    pets_hospedados = (
        db.session.query(func.count(HospedagemPet.pet_id))
        .join(Hospedagem, Hospedagem.id == HospedagemPet.hospedagem_id)
        .filter(Hospedagem.status == "Hospedado").scalar()
    )

    return render_template(
        "dashboard/index.html",
        hoje=hoje,
        agora=agora,
        agendamentos_hoje=agendamentos_hoje,
        total_agendamentos=len(ativos_hoje),
        total_previsto=total_previsto,
        total_recebido=total_recebido,
        proximo=proximo,
        status_count=status_count,
        em_andamento=em_andamento,
        a_seguir=a_seguir,
        concluidos=concluidos,
        a_receber_hoje=a_receber_hoje,
        janelas=free_windows(hoje, agendamentos_hoje),
        total_tutores=Tutor.query.filter_by(ativo=True).count(),
        total_pets=Pet.query.filter_by(ativo=True).count(),
        renovacoes_pendentes=len(pendencias(hoje)),
        pacotes_vencendo=pacotes_vencendo,
        pacotes_nao_pagos=pacotes_nao_pagos,
        pendentes_anteriores_qtd=pendentes_anteriores[0],
        pendentes_anteriores_valor=Decimal(pendentes_anteriores[1] or 0),
        inicio_pend=inicio_pend,
        pets_hospedados=pets_hospedados or 0,
        entradas_hoje=Hospedagem.query.filter_by(entrada=hoje, status="Agendado").count(),
        saidas_hoje=Hospedagem.query.filter_by(saida=hoje, status="Hospedado").count(),
    )


def db_total_recebido(data_ini, data_fim):
    total_atendimentos = (
        Pagamento.query.with_entities(func.coalesce(func.sum(Pagamento.valor), 0))
        .filter(Pagamento.data_pagamento >= data_ini, Pagamento.data_pagamento <= data_fim)
        .scalar()
    )
    total_pacotes = (
        PacoteCliente.query.with_entities(func.coalesce(func.sum(PacoteCliente.valor), 0))
        .filter(
            PacoteCliente.pago.is_(True),
            PacoteCliente.data_pagamento >= data_ini,
            PacoteCliente.data_pagamento <= data_fim,
        )
        .scalar()
    )
    total_hotel = (
        Hospedagem.query.with_entities(func.coalesce(func.sum(Hospedagem.total), 0))
        .filter(Hospedagem.pago.is_(True), Hospedagem.data_pagamento >= data_ini, Hospedagem.data_pagamento <= data_fim)
        .scalar()
    )
    return Decimal(total_atendimentos or 0) + Decimal(total_pacotes or 0) + Decimal(total_hotel or 0)
