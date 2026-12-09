from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required
from datetime import date
from sqlalchemy import or_, func
from sqlalchemy.orm import selectinload, joinedload
from app.extensions import db
from app.models import Tutor, Pet, PacoteCliente, Hospedagem, Agendamento, AgendamentoServico, UsoPacote

bp = Blueprint("tutores", __name__, url_prefix="/tutores")


@bp.route("/")
@login_required
def index():
    q = request.args.get("q", "").strip()
    mostrar = request.args.get("mostrar", "ativos")
    query = Tutor.query.options(selectinload(Tutor.pets))
    if q:
        like = f"%{q}%"
        query = query.filter(or_(
            Tutor.nome.ilike(like), Tutor.telefone.ilike(like), Tutor.email.ilike(like),
            Tutor.pets.any(Pet.nome.ilike(like)),
        ))
    if mostrar == "ativos":
        query = query.filter(Tutor.ativo.is_(True))
    tutores = query.order_by(Tutor.nome).all()
    hoje = date.today()
    ultima_visita = dict(
        db.session.query(Agendamento.tutor_id, func.max(Agendamento.data))
        .filter(Agendamento.excluido_em.is_(None), Agendamento.status.notin_(["Cancelado", "Faltou"]), Agendamento.data <= hoje)
        .group_by(Agendamento.tutor_id).all()
    )
    proxima_visita = dict(
        db.session.query(Agendamento.tutor_id, func.min(Agendamento.data))
        .filter(Agendamento.excluido_em.is_(None), Agendamento.status.notin_(["Cancelado", "Faltou"]), Agendamento.data > hoje)
        .group_by(Agendamento.tutor_id).all()
    )
    pacotes_ativos = dict(
        db.session.query(PacoteCliente.tutor_id, func.count(PacoteCliente.id))
        .filter(PacoteCliente.status == "Ativo", PacoteCliente.data_inicio <= hoje, PacoteCliente.data_fim >= hoje)
        .group_by(PacoteCliente.tutor_id).all()
    )
    return render_template(
        "tutores/index.html", tutores=tutores, q=q, mostrar=mostrar, hoje=hoje,
        ultima_visita=ultima_visita, proxima_visita=proxima_visita, pacotes_ativos=pacotes_ativos,
    )


@bp.route("/novo", methods=["GET", "POST"])
@login_required
def novo():
    if request.method == "POST":
        tutor = Tutor(
            nome=request.form.get("nome", "").strip(),
            telefone=request.form.get("telefone", "").strip(),
            email=request.form.get("email", "").strip() or None,
            endereco=request.form.get("endereco", "").strip() or None,
            bairro=request.form.get("bairro", "").strip() or None,
            observacoes=request.form.get("observacoes", "").strip() or None,
            ativo=True,
        )
        if not tutor.nome or not tutor.telefone:
            flash("Nome e telefone são obrigatórios.", "warning")
            return render_template("tutores/form.html", tutor=tutor)
        db.session.add(tutor)
        db.session.commit()
        flash("Tutor cadastrado com sucesso.", "success")
        return redirect(url_for("tutores.detalhe", tutor_id=tutor.id))
    return render_template("tutores/form.html", tutor=None)


@bp.route("/<int:tutor_id>")
@login_required
def detalhe(tutor_id):
    tutor = db.get_or_404(Tutor, tutor_id)
    pacotes_cliente = (
        PacoteCliente.query
        .options(selectinload(PacoteCliente.usos).joinedload(UsoPacote.agendamento), joinedload(PacoteCliente.pacote), joinedload(PacoteCliente.pet))
        .filter_by(tutor_id=tutor.id)
        .order_by(PacoteCliente.status, PacoteCliente.data_fim.desc())
        .all()
    )
    hospedagens = Hospedagem.query.filter_by(tutor_id=tutor.id).order_by(Hospedagem.entrada.desc()).all()
    historico = (
        Agendamento.query.filter(Agendamento.tutor_id == tutor.id, Agendamento.excluido_em.is_(None))
        .options(joinedload(Agendamento.pet), selectinload(Agendamento.servicos_itens).joinedload(AgendamentoServico.servico),
                 joinedload(Agendamento.servico), joinedload(Agendamento.pacote_uso))
        .order_by(Agendamento.data.desc(), Agendamento.hora_inicio.desc()).limit(30).all()
    )
    return render_template("tutores/detalhe.html", tutor=tutor, pacotes_cliente=pacotes_cliente, hospedagens=hospedagens, historico=historico, hoje=date.today())


@bp.route("/<int:tutor_id>/editar", methods=["GET", "POST"])
@login_required
def editar(tutor_id):
    tutor = db.get_or_404(Tutor, tutor_id)
    if request.method == "POST":
        tutor.nome = request.form.get("nome", "").strip()
        tutor.telefone = request.form.get("telefone", "").strip()
        tutor.email = request.form.get("email", "").strip() or None
        tutor.endereco = request.form.get("endereco", "").strip() or None
        tutor.bairro = request.form.get("bairro", "").strip() or None
        tutor.observacoes = request.form.get("observacoes", "").strip() or None
        tutor.ativo = bool(request.form.get("ativo"))
        if not tutor.nome or not tutor.telefone:
            flash("Nome e telefone são obrigatórios.", "warning")
            return render_template("tutores/form.html", tutor=tutor)
        db.session.commit()
        flash("Tutor atualizado com sucesso.", "success")
        return redirect(url_for("tutores.detalhe", tutor_id=tutor.id))
    return render_template("tutores/form.html", tutor=tutor)


@bp.route("/<int:tutor_id>/excluir", methods=["POST"])
@login_required
def excluir(tutor_id):
    tutor = db.get_or_404(Tutor, tutor_id)
    tutor.ativo = False
    db.session.commit()
    flash("Tutor inativado com sucesso.", "info")
    return redirect(url_for("tutores.index"))
