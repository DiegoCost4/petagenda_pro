"""Regras de renovação. A consulta de pendências é derivada das datas, sem job frágil."""
from datetime import date, datetime, timedelta
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from .extensions import db
from .models import PacoteCliente, RenovacaoPacote
from .package_validity import VALIDADE_DIAS, vencimento


def pendencias(hoje=None):
    hoje = hoje or date.today()
    return (PacoteCliente.query.filter(PacoteCliente.status == "Ativo", PacoteCliente.data_fim < hoje,
                                       ~PacoteCliente.proximo_ciclo.has())
            .order_by(PacoteCliente.data_fim, PacoteCliente.id).all())


TIPO_FIM_ANTECIPADO = "Fim antecipado"


def bloqueio_fim_antecipado(ciclo, hoje=None):
    """Motivo que impede encerrar o ciclo hoje e já iniciar o próximo; None quando permitido."""
    hoje = hoje or date.today()
    if not ciclo or ciclo.status != "Ativo" or ciclo.encerrado_em:
        return "Este ciclo já foi encerrado."
    if ciclo.proximo_ciclo:
        return "Este ciclo já tem um próximo ciclo programado."
    if not ciclo.vigente_em(hoje):
        return "Só é possível encerrar antecipadamente um ciclo em vigor hoje."
    futuros = [uso.agendamento for uso in ciclo.usos
               if uso.agendamento and uso.agendamento.is_ativo and uso.agendamento.data > hoje]
    if futuros:
        datas = ", ".join(sorted({ag.data.strftime("%d/%m") for ag in futuros}))
        return f"Há agendamento(s) futuro(s) usando este ciclo ({datas}). Reagende ou retire o pacote deles antes."
    return None


def encerrar_e_renovar(ciclo_id, usuario_id, hoje=None):
    """Exceção à regra: encerra o ciclo vigente hoje e inicia o próximo hoje, no mesmo contrato."""
    hoje = hoje or date.today()
    ciclo = db.session.get(PacoteCliente, ciclo_id)
    motivo = bloqueio_fim_antecipado(ciclo, hoje)
    if motivo:
        raise ValueError(motivo)
    expirados = ciclo.saldo
    try:
        changed = db.session.execute(update(PacoteCliente).where(
            PacoteCliente.id == ciclo_id, PacoteCliente.status == "Ativo"
        ).values(status="Encerrado", encerrado_em=hoje, creditos_expirados=expirados))
        if changed.rowcount != 1:
            raise ValueError("Este ciclo já foi decidido por outro usuário.")
        novo = PacoteCliente(
            pacote_id=ciclo.pacote_id, tutor_id=ciclo.tutor_id, pet_id=ciclo.pet_id,
            contrato_id=ciclo.contrato_id or ciclo.id, ciclo_anterior_id=ciclo.id,
            data_inicio=hoje, data_fim=vencimento(hoje), dia_ancora=hoje.day,
            quantidade_total=ciclo.quantidade_total,
            valor=ciclo.valor, pago=False, status="Ativo",
            tipo_renovacao=TIPO_FIM_ANTECIPADO, aprovado_em=datetime.utcnow(), aprovado_por_id=usuario_id,
        )
        db.session.add(novo)
        db.session.flush()
        db.session.add(RenovacaoPacote(
            ciclo_anterior_id=ciclo.id, novo_ciclo_id=novo.id, decisao="Aprovada",
            tipo=TIPO_FIM_ANTECIPADO, usuario_id=usuario_id, creditos_expirados=expirados,
        ))
        db.session.commit()
        return novo
    except (IntegrityError, ValueError):
        db.session.rollback()
        raise


def decidir(ciclo_id, usuario_id, decisao, antecipada=False, hoje=None):
    hoje = hoje or date.today()
    if decisao not in {"Aprovada", "Recusada"}:
        raise ValueError("Decisão inválida.")
    ciclo = db.session.get(PacoteCliente, ciclo_id)
    if not ciclo or ciclo.status != "Ativo" or ciclo.proximo_ciclo:
        raise ValueError("Este ciclo já foi encerrado ou renovado.")
    if antecipada and not ciclo.vigente_em(hoje):
        raise ValueError("Renovação antecipada exige um ciclo vigente.")
    if not antecipada and ciclo.data_fim >= hoje:
        raise ValueError("Este pacote ainda não venceu.")
    if antecipada and decisao != "Aprovada":
        raise ValueError("A renovação antecipada precisa ser aprovada.")
    expirados = 0 if antecipada else ciclo.saldo
    tipo = "Antecipada" if antecipada else "Normal"
    try:
        if not antecipada:
            changed = db.session.execute(update(PacoteCliente).where(
                PacoteCliente.id == ciclo_id, PacoteCliente.status == "Ativo"
            ).values(status="Encerrado", encerrado_em=hoje, creditos_expirados=expirados))
            if changed.rowcount != 1:
                raise ValueError("Este ciclo já foi decidido por outro usuário.")
        novo = None
        if decisao == "Aprovada":
            inicio = ciclo.data_fim + timedelta(days=1) if antecipada else max(hoje, ciclo.data_fim + timedelta(days=1))
            novo = PacoteCliente(
                pacote_id=ciclo.pacote_id, tutor_id=ciclo.tutor_id, pet_id=ciclo.pet_id,
                contrato_id=ciclo.contrato_id or ciclo.id, ciclo_anterior_id=ciclo.id,
                data_inicio=inicio, data_fim=vencimento(inicio),
                dia_ancora=inicio.day,
                quantidade_total=ciclo.quantidade_total,
                valor=ciclo.valor, pago=False, status="Ativo",
                tipo_renovacao=tipo, aprovado_em=datetime.utcnow(), aprovado_por_id=usuario_id,
            )
            db.session.add(novo)
            db.session.flush()
        db.session.add(RenovacaoPacote(
            ciclo_anterior_id=ciclo.id, novo_ciclo_id=novo.id if novo else None,
            decisao=decisao, tipo=tipo, usuario_id=usuario_id,
            creditos_expirados=expirados,
        ))
        db.session.commit()
        return novo
    except (IntegrityError, ValueError):
        db.session.rollback()
        raise
