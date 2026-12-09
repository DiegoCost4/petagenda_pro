"""Indicadores do Dashboard gerencial.

Somente leitura: nenhuma função deste módulo grava no banco. As definições,
fórmulas e limitações de cada indicador estão em docs/03-INDICADORES.md.

Regras gerais aplicadas em todo o módulo:
- Atendimento "ativo" = não excluído (excluido_em nulo) e status fora de
  Cancelado/Faltou. É o mesmo critério de ``Agendamento.is_ativo``.
- Atendimento "realizado" = status Entregue ou Pronto.
- Receita de pacote entra uma única vez, na venda (data_inicio do ciclo). O
  atendimento coberto por pacote só contribui com o valor extra cobrado
  (o campo ``Agendamento.valor`` já exclui o serviço coberto).
- Não há indicador de lucro ou margem: o sistema não registra custos.
"""
from __future__ import annotations

import calendar
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import and_, case, func
from sqlalchemy.orm import joinedload, selectinload

from .extensions import db
from .models import (
    Agendamento, AgendamentoServico, BloqueioAgenda, HorarioFuncionamento, Hospedagem,
    PacoteCliente, Pagamento, RenovacaoPacote, Tutor, UsoPacote,
)

ZERO = Decimal("0")
INATIVOS = ("Cancelado", "Faltou")
REALIZADOS = ("Entregue", "Pronto")
DIAS_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MAX_DIAS_PERSONALIZADO = 1096  # ~3 anos: limita o custo das consultas

PRESETS = [
    ("hoje", "Hoje"),
    ("semana", "Esta semana"),
    ("mes", "Este mês"),
    ("mes_anterior", "Mês anterior"),
    ("30d", "Últimos 30 dias"),
    ("90d", "Últimos 90 dias"),
    ("ano", "Este ano"),
    ("personalizado", "Personalizado"),
]
ABAS = [
    ("visao", "Visão geral", "bi-grid-1x2"),
    ("financeiro", "Financeiro", "bi-cash-coin"),
    ("atendimentos", "Atendimentos", "bi-calendar2-check"),
    ("clientes", "Clientes", "bi-people"),
    ("pacotes", "Pacotes", "bi-ticket-perforated"),
]


# --------------------------------------------------------------------------- período
@dataclass(frozen=True)
class Periodo:
    chave: str
    inicio: date
    fim: date

    @property
    def dias(self) -> int:
        return (self.fim - self.inicio).days + 1

    @property
    def rotulo(self) -> str:
        return dict(PRESETS).get(self.chave, "Personalizado")

    def contem(self, d) -> bool:
        return d is not None and self.inicio <= d <= self.fim


def _add_months(d: date, n: int) -> date:
    total = d.year * 12 + (d.month - 1) + n
    year, month = divmod(total, 12)
    month += 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def _parse(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date() if value else None
    except (TypeError, ValueError):
        return None


def periodo_from_args(chave=None, inicio=None, fim=None, hoje=None) -> Periodo:
    """Resolve o filtro global. Períodos "até hoje" terminam na data atual."""
    hoje = hoje or date.today()
    chave = chave if chave in dict(PRESETS) else None
    ini, fi = _parse(inicio), _parse(fim)
    if chave is None:
        chave = "personalizado" if (ini or fi) else "mes"
    if chave == "hoje":
        return Periodo(chave, hoje, hoje)
    if chave == "semana":
        return Periodo(chave, hoje - timedelta(days=hoje.weekday()), hoje)
    if chave == "mes":
        return Periodo(chave, hoje.replace(day=1), hoje)
    if chave == "mes_anterior":
        fim_ant = hoje.replace(day=1) - timedelta(days=1)
        return Periodo(chave, fim_ant.replace(day=1), fim_ant)
    if chave == "30d":
        return Periodo(chave, hoje - timedelta(days=29), hoje)
    if chave == "90d":
        return Periodo(chave, hoje - timedelta(days=89), hoje)
    if chave == "ano":
        return Periodo(chave, date(hoje.year, 1, 1), hoje)
    ini = ini or hoje.replace(day=1)
    fi = fi or hoje
    if fi < ini:
        ini, fi = fi, ini
    if (fi - ini).days + 1 > MAX_DIAS_PERSONALIZADO:
        ini = fi - timedelta(days=MAX_DIAS_PERSONALIZADO - 1)
    return Periodo("personalizado", ini, fi)


def periodo_anterior(p: Periodo) -> Periodo:
    """Período anterior equivalente, usado nas comparações (Δ%)."""
    if p.chave == "semana":
        return Periodo(p.chave, p.inicio - timedelta(days=7), p.fim - timedelta(days=7))
    if p.chave == "mes":
        return Periodo(p.chave, _add_months(p.inicio, -1), _add_months(p.fim, -1))
    if p.chave == "mes_anterior":
        fim = p.inicio - timedelta(days=1)
        return Periodo(p.chave, fim.replace(day=1), fim)
    if p.chave == "ano":
        return Periodo(p.chave, _add_months(p.inicio, -12), _add_months(p.fim, -12))
    fim = p.inicio - timedelta(days=1)
    return Periodo(p.chave, fim - timedelta(days=p.dias - 1), fim)


def variacao(atual, anterior):
    """Variação percentual. ``None`` quando não há base de comparação."""
    atual, anterior = float(atual or 0), float(anterior or 0)
    if anterior == 0:
        return None
    return round((atual - anterior) / anterior * 100, 1)


def _entre(col, p: Periodo):
    return and_(col >= p.inicio, col <= p.fim)


def _ativo():
    return and_(Agendamento.excluido_em.is_(None), Agendamento.status.notin_(INATIVOS))


def _dec(v) -> Decimal:
    return Decimal(v or 0)


# --------------------------------------------------------------------------- séries
def granularidade(p: Periodo) -> str:
    if p.dias <= 31:
        return "dia"
    if p.dias <= 182:
        return "semana"
    return "mes"


def _bucket(d: date, g: str) -> date:
    if g == "semana":
        return d - timedelta(days=d.weekday())
    if g == "mes":
        return d.replace(day=1)
    return d


def _buckets(p: Periodo, g: str):
    keys, cur = [], _bucket(p.inicio, g)
    while cur <= p.fim:
        keys.append(cur)
        cur = _add_months(cur, 1) if g == "mes" else cur + timedelta(days=7 if g == "semana" else 1)
    return keys


def _rotulo_bucket(k: date, g: str) -> str:
    if g == "mes":
        return f"{MESES[k.month - 1]}/{str(k.year)[2:]}"
    if g == "semana":
        return f"sem. {k:%d/%m}"
    return f"{k:%d/%m}"


def _serie(p: Periodo, g: str, pares):
    """Agrupa pares (data, valor) nos baldes do período."""
    acc = defaultdict(float)
    for d, v in pares:
        if d is not None and p.contem(d):
            acc[_bucket(d, g)] += float(v or 0)
    return [round(acc.get(k, 0.0), 2) for k in _buckets(p, g)]


# --------------------------------------------------------------------------- financeiro
def resumo_financeiro(p: Periodo) -> dict:
    """Competência x recebido no período, por origem."""
    at = db.session.query(
        func.coalesce(func.sum(Agendamento.valor), 0),
        func.count(Agendamento.id),
        func.coalesce(func.sum(case((Agendamento.valor > 0, 1), else_=0)), 0),
        func.coalesce(func.sum(case((and_(Agendamento.pago.is_(False), Agendamento.valor > 0), Agendamento.valor), else_=0)), 0),
    ).filter(_ativo(), _entre(Agendamento.data, p)).one()
    pc = db.session.query(
        func.coalesce(func.sum(PacoteCliente.valor), 0),
        func.count(PacoteCliente.id),
        func.coalesce(func.sum(case((PacoteCliente.pago.is_(False), PacoteCliente.valor), else_=0)), 0),
    ).filter(PacoteCliente.status != "Cancelado", _entre(PacoteCliente.data_inicio, p)).one()
    ho = db.session.query(
        func.coalesce(func.sum(Hospedagem.total), 0),
        func.count(Hospedagem.id),
        func.coalesce(func.sum(case((Hospedagem.pago.is_(False), Hospedagem.total), else_=0)), 0),
    ).filter(Hospedagem.status != "Cancelado", _entre(Hospedagem.entrada, p)).one()

    rec_at = _dec(db.session.query(func.coalesce(func.sum(Pagamento.valor), 0))
                  .filter(_entre(Pagamento.data_pagamento, p)).scalar())
    rec_pc = _dec(db.session.query(func.coalesce(func.sum(PacoteCliente.valor), 0))
                  .filter(PacoteCliente.pago.is_(True), _entre(PacoteCliente.data_pagamento, p)).scalar())
    rec_ho = _dec(db.session.query(func.coalesce(func.sum(Hospedagem.total), 0))
                  .filter(Hospedagem.pago.is_(True), _entre(Hospedagem.data_pagamento, p)).scalar())

    comp_at, comp_pc, comp_ho = _dec(at[0]), _dec(pc[0]), _dec(ho[0])
    cobrados = int(at[2] or 0)
    return {
        "competencia": comp_at + comp_pc + comp_ho,
        "recebido": rec_at + rec_pc + rec_ho,
        "a_receber": _dec(at[3]) + _dec(pc[2]) + _dec(ho[2]),
        "origem": [
            {"chave": "atendimentos", "nome": "Atendimentos avulsos e extras", "competencia": comp_at, "recebido": rec_at, "a_receber": _dec(at[3]), "qtd": int(at[1] or 0)},
            {"chave": "pacotes", "nome": "Pacotes vendidos", "competencia": comp_pc, "recebido": rec_pc, "a_receber": _dec(pc[2]), "qtd": int(pc[1] or 0)},
            {"chave": "hotel", "nome": "Hotelzinho", "competencia": comp_ho, "recebido": rec_ho, "a_receber": _dec(ho[2]), "qtd": int(ho[1] or 0)},
        ],
        "atendimentos_ativos": int(at[1] or 0),
        "atendimentos_cobrados": cobrados,
        "ticket_medio": (comp_at / cobrados) if cobrados else ZERO,
    }


def formas_pagamento(p: Periodo):
    totais = defaultdict(lambda: ZERO)
    consultas = [
        db.session.query(Pagamento.forma_pagamento, func.sum(Pagamento.valor))
        .filter(_entre(Pagamento.data_pagamento, p)).group_by(Pagamento.forma_pagamento),
        db.session.query(PacoteCliente.forma_pagamento, func.sum(PacoteCliente.valor))
        .filter(PacoteCliente.pago.is_(True), _entre(PacoteCliente.data_pagamento, p)).group_by(PacoteCliente.forma_pagamento),
        db.session.query(Hospedagem.forma_pagamento, func.sum(Hospedagem.total))
        .filter(Hospedagem.pago.is_(True), _entre(Hospedagem.data_pagamento, p)).group_by(Hospedagem.forma_pagamento),
    ]
    for consulta in consultas:
        for forma, total in consulta.all():
            totais[forma or "Não informado"] += _dec(total)
    soma = sum(totais.values(), ZERO)
    return [
        {"nome": nome, "valor": valor, "pct": round(float(valor / soma * 100), 1) if soma else 0}
        for nome, valor in sorted(totais.items(), key=lambda kv: kv[1], reverse=True)
    ]


def evolucao_financeira(p: Periodo) -> dict:
    g = granularidade(p)
    comp = []
    comp += db.session.query(Agendamento.data, func.sum(Agendamento.valor)).filter(
        _ativo(), _entre(Agendamento.data, p)).group_by(Agendamento.data).all()
    comp += db.session.query(PacoteCliente.data_inicio, func.sum(PacoteCliente.valor)).filter(
        PacoteCliente.status != "Cancelado", _entre(PacoteCliente.data_inicio, p)).group_by(PacoteCliente.data_inicio).all()
    comp += db.session.query(Hospedagem.entrada, func.sum(Hospedagem.total)).filter(
        Hospedagem.status != "Cancelado", _entre(Hospedagem.entrada, p)).group_by(Hospedagem.entrada).all()
    rec = []
    rec += db.session.query(Pagamento.data_pagamento, func.sum(Pagamento.valor)).filter(
        _entre(Pagamento.data_pagamento, p)).group_by(Pagamento.data_pagamento).all()
    rec += db.session.query(PacoteCliente.data_pagamento, func.sum(PacoteCliente.valor)).filter(
        PacoteCliente.pago.is_(True), _entre(PacoteCliente.data_pagamento, p)).group_by(PacoteCliente.data_pagamento).all()
    rec += db.session.query(Hospedagem.data_pagamento, func.sum(Hospedagem.total)).filter(
        Hospedagem.pago.is_(True), _entre(Hospedagem.data_pagamento, p)).group_by(Hospedagem.data_pagamento).all()
    keys = _buckets(p, g)
    return {
        "tipo": "linha",
        "granularidade": g,
        "moeda": True,
        "rotulos": [_rotulo_bucket(k, g) for k in keys],
        "series": [
            {"nome": "Faturamento (competência)", "cor": "var(--chart-1)", "valores": _serie(p, g, comp)},
            {"nome": "Recebido", "cor": "var(--chart-2)", "valores": _serie(p, g, rec)},
        ],
    }


def receita_mensal_comparativa(hoje=None, meses=6) -> dict:
    """Faturamento por competência nos últimos N meses fechados + mês atual (crescimento)."""
    hoje = hoje or date.today()
    p = Periodo("personalizado", _add_months(hoje.replace(day=1), -(meses - 1)), hoje)
    g = "mes"
    comp = []
    comp += db.session.query(Agendamento.data, Agendamento.valor).filter(_ativo(), _entre(Agendamento.data, p)).all()
    comp += db.session.query(PacoteCliente.data_inicio, PacoteCliente.valor).filter(
        PacoteCliente.status != "Cancelado", _entre(PacoteCliente.data_inicio, p)).all()
    comp += db.session.query(Hospedagem.entrada, Hospedagem.total).filter(
        Hospedagem.status != "Cancelado", _entre(Hospedagem.entrada, p)).all()
    valores = _serie(p, g, comp)
    keys = _buckets(p, g)
    linhas = []
    for i, k in enumerate(keys):
        anterior = valores[i - 1] if i else None
        parcial = k == hoje.replace(day=1)
        linhas.append({
            "mes": _rotulo_bucket(k, g),
            "valor": valores[i],
            # mês em andamento não é comparado a um mês fechado (comparação enganosa)
            "variacao": variacao(valores[i], anterior) if anterior is not None and not parcial else None,
            "parcial": parcial,
        })
    return {"linhas": linhas}


# --------------------------------------------------------------------------- agenda / ocupação
def _uniao(intervalos):
    out = []
    for a, b in sorted(intervalos):
        if b <= a:
            continue
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _subtrair(base, cortes):
    resultado = list(base)
    for c0, c1 in cortes:
        novo = []
        for a, b in resultado:
            if c1 <= a or c0 >= b:
                novo.append((a, b))
                continue
            if c0 > a:
                novo.append((a, c0))
            if c1 < b:
                novo.append((c1, b))
        resultado = novo
    return resultado


def _intersecao(a_list, b_list) -> int:
    total = 0
    for a0, a1 in a_list:
        for b0, b1 in b_list:
            total += max(0, min(a1, b1) - max(a0, b0))
    return total


def _min(hhmm) -> int:
    h, m = (hhmm or "00:00").split(":")
    return int(h) * 60 + int(m)


class _Grade:
    """Horário de funcionamento e bloqueios, carregados uma vez por requisição."""

    def __init__(self, inicio: date, fim: date):
        self.horarios = {h.dia_semana: h for h in HorarioFuncionamento.query.filter_by(ativo=True).all()}
        self.bloqueios = defaultdict(list)
        for b in BloqueioAgenda.query.filter(BloqueioAgenda.data >= inicio, BloqueioAgenda.data <= fim).all():
            self.bloqueios[b.data].append((_min(b.hora_inicio), _min(b.hora_fim)))

    def janelas(self, dia: date):
        h = self.horarios.get(dia.weekday())
        if not h:
            return []
        cortes = list(self.bloqueios.get(dia, []))
        if h.pausa_inicio and h.pausa_fim:
            cortes.append((_min(h.pausa_inicio), _min(h.pausa_fim)))
        return _subtrair([(_min(h.hora_inicio), _min(h.hora_fim))], cortes)

    def faixa_horas(self):
        if not self.horarios:
            return list(range(8, 18))
        ini = min(_min(h.hora_inicio) for h in self.horarios.values()) // 60
        fim = max(_min(h.hora_fim) for h in self.horarios.values())
        return list(range(ini, (fim + 59) // 60))


def _linhas_agenda(p: Periodo):
    """Linhas leves (sem ORM completo) de todos os agendamentos do período."""
    return db.session.query(
        Agendamento.id, Agendamento.data, Agendamento.hora_inicio, Agendamento.hora_fim,
        Agendamento.status, Agendamento.excluido_em, Agendamento.valor, Agendamento.tutor_id,
        Agendamento.pet_id,
    ).filter(_entre(Agendamento.data, p)).all()


def _eh_ativo(r) -> bool:
    return r.excluido_em is None and r.status not in INATIVOS


def ocupacao(p: Periodo, linhas=None, grade=None) -> dict:
    grade = grade or _Grade(p.inicio, p.fim)
    linhas = linhas if linhas is not None else _linhas_agenda(p)
    por_dia = defaultdict(list)
    for r in linhas:
        if _eh_ativo(r):
            ini = _min(r.hora_inicio)
            por_dia[r.data].append((ini, max(_min(r.hora_fim), ini + 1)))
    aberto = ocupado = dias_abertos = 0
    diario = []
    d = p.inicio
    while d <= p.fim:
        jan = grade.janelas(d)
        minutos = sum(b - a for a, b in jan)
        usado = _intersecao(_uniao(por_dia.get(d, [])), jan) if minutos else 0
        if minutos:
            dias_abertos += 1
        aberto += minutos
        ocupado += usado
        diario.append({"data": d, "aberto": minutos, "ocupado": usado,
                       "pct": round(usado / minutos * 100) if minutos else None})
        d += timedelta(days=1)
    return {
        "pct": round(ocupado / aberto * 100, 1) if aberto else None,
        "minutos_abertos": aberto,
        "minutos_ocupados": ocupado,
        "dias_abertos": dias_abertos,
        "diario": diario,
    }


def heatmap(linhas, grade: _Grade) -> dict:
    cont = Counter()
    for r in linhas:
        if _eh_ativo(r):
            cont[(r.data.weekday(), _min(r.hora_inicio) // 60)] += 1
    horas = grade.faixa_horas()
    extra = sorted({h for (_, h) in cont if h not in horas})
    horas = sorted(set(horas) | set(extra))
    dias = sorted(set(grade.horarios) | {d for (d, _) in cont})
    maximo = max(cont.values(), default=0)
    linhas_hm = []
    for d in dias:
        linhas_hm.append({
            "dia": DIAS_SEMANA[d],
            "celulas": [{"hora": h, "qtd": cont.get((d, h), 0),
                         "nivel": (0 if not cont.get((d, h)) else min(5, 1 + int(cont[(d, h)] / maximo * 4.999)))}
                        for h in horas],
        })
    pico = [{"dia": DIAS_SEMANA[d], "hora": h, "qtd": q} for (d, h), q in cont.most_common(3)]
    return {"horas": horas, "linhas": linhas_hm, "maximo": maximo, "picos": pico}


def resumo_atendimentos(p: Periodo, linhas=None, grade=None) -> dict:
    linhas = linhas if linhas is not None else _linhas_agenda(p)
    grade = grade or _Grade(p.inicio, p.fim)
    nao_excluidos = [r for r in linhas if r.excluido_em is None]
    status = Counter(r.status for r in nao_excluidos)
    ativos = [r for r in nao_excluidos if r.status not in INATIVOS]
    cancelados, faltas = status.get("Cancelado", 0), status.get("Faltou", 0)
    hoje = date.today()
    com_pacote = 0
    if ativos:
        com_pacote = db.session.query(func.count(UsoPacote.id)).join(
            Agendamento, UsoPacote.agendamento_id == Agendamento.id
        ).filter(_ativo(), _entre(Agendamento.data, p)).scalar() or 0
    occ = ocupacao(p, linhas, grade)
    return {
        "total": len(nao_excluidos),
        "ativos": len(ativos),
        "realizados": sum(1 for r in ativos if r.status in REALIZADOS),
        "futuros": sum(1 for r in ativos if r.data > hoje),
        "cancelados": cancelados,
        "faltas": faltas,
        "excluidos": sum(1 for r in linhas if r.excluido_em is not None),
        "taxa_cancelamento": round((cancelados + faltas) / len(nao_excluidos) * 100, 1) if nao_excluidos else None,
        "com_pacote": com_pacote,
        "avulsos": len(ativos) - com_pacote,
        "pets": len({r.pet_id for r in ativos}),
        "ocupacao": occ,
        "media_dia": round(len(ativos) / occ["dias_abertos"], 1) if occ["dias_abertos"] else None,
        "por_status": sorted(status.items(), key=lambda kv: kv[1], reverse=True),
    }


def evolucao_atendimentos(p: Periodo, linhas) -> dict:
    g = granularidade(p)
    ativos = [(r.data, 1) for r in linhas if _eh_ativo(r)]
    perdidos = [(r.data, 1) for r in linhas if r.excluido_em is None and r.status in INATIVOS]
    return {
        "tipo": "barras",
        "empilhado": True,
        "granularidade": g,
        "rotulos": [_rotulo_bucket(k, g) for k in _buckets(p, g)],
        "series": [
            {"nome": "Atendimentos ativos", "cor": "var(--chart-1)", "valores": _serie(p, g, ativos)},
            {"nome": "Cancelados e faltas", "cor": "var(--chart-2)", "valores": _serie(p, g, perdidos)},
        ],
    }


def ranking_servicos(p: Periodo, limite=12):
    """Quantidade e receita por serviço. A receita do atendimento é rateada entre os
    serviços cobrados proporcionalmente ao preço de cada item; o serviço coberto
    pelo pacote conta na quantidade, mas não recebe receita (já entrou na venda)."""
    ags = (Agendamento.query.filter(_ativo(), _entre(Agendamento.data, p))
           .options(selectinload(Agendamento.servicos_itens).joinedload(AgendamentoServico.servico),
                    joinedload(Agendamento.servico),
                    joinedload(Agendamento.pacote_uso).joinedload(UsoPacote.pacote_cliente).joinedload(PacoteCliente.pacote))
           .all())
    stats = defaultdict(lambda: {"qtd": 0, "qtd_pacote": 0, "receita": ZERO})
    for ag in ags:
        itens = [(it.servico, _dec(it.valor)) for it in ag.servicos_itens if it.servico]
        if not itens and ag.servico:
            itens = [(ag.servico, _dec(ag.servico.valor))]
        coberto = None
        if ag.pacote_uso and ag.pacote_uso.pacote_cliente and ag.pacote_uso.pacote_cliente.pacote:
            coberto = ag.pacote_uso.pacote_cliente.pacote.servico_id
        cobrados, marcado = [], False
        for servico, valor in itens:
            st = stats[servico.nome]
            st["qtd"] += 1
            if coberto and not marcado and servico.id == coberto:
                st["qtd_pacote"] += 1
                marcado = True
            else:
                cobrados.append((servico, valor))
        total_ag, base = _dec(ag.valor), sum((v for _, v in cobrados), ZERO)
        for servico, valor in cobrados:
            parte = (total_ag * valor / base) if base else (total_ag / len(cobrados))
            stats[servico.nome]["receita"] += parte
    linhas = [{"nome": nome, **v} for nome, v in stats.items()]
    linhas.sort(key=lambda x: (x["qtd"], x["receita"]), reverse=True)
    return linhas[:limite]


# --------------------------------------------------------------------------- clientes
def _ultimas_visitas(hoje):
    ultima = dict(db.session.query(Agendamento.tutor_id, func.max(Agendamento.data))
                  .filter(_ativo(), Agendamento.data <= hoje).group_by(Agendamento.tutor_id).all())
    futuros = {t for (t,) in db.session.query(Agendamento.tutor_id).filter(_ativo(), Agendamento.data > hoje).distinct()}
    return ultima, futuros


def sem_visita(hoje=None, minimo=60, limite=None):
    """Tutores ativos cuja última visita foi há ``minimo``+ dias e sem agendamento futuro."""
    hoje = hoje or date.today()
    ultima, futuros = _ultimas_visitas(hoje)
    candidatos = [(tid, (hoje - d).days) for tid, d in ultima.items() if tid not in futuros and (hoje - d).days >= minimo]
    candidatos.sort(key=lambda x: x[1])
    total = len(candidatos)
    if limite:
        candidatos = candidatos[:limite]
    tutores = {t.id: t for t in Tutor.query.filter(Tutor.id.in_([c[0] for c in candidatos]), Tutor.ativo.is_(True)).all()} if candidatos else {}
    itens = [{"tutor": tutores[tid], "dias": dias, "ultima": hoje - timedelta(days=dias)} for tid, dias in candidatos if tid in tutores]
    return {"total": total, "itens": itens}


def resumo_clientes(p: Periodo, anterior: Periodo, linhas=None, hoje=None) -> dict:
    hoje = hoje or date.today()
    linhas = linhas if linhas is not None else _linhas_agenda(p)
    base = db.session.query(func.count(Tutor.id)).filter(Tutor.ativo.is_(True)).scalar() or 0
    atendidos = {r.tutor_id for r in linhas if _eh_ativo(r)}
    primeira = dict(db.session.query(Agendamento.tutor_id, func.min(Agendamento.data))
                    .filter(_ativo()).group_by(Agendamento.tutor_id).all())
    novos = {t for t in atendidos if p.contem(primeira.get(t))}
    atendidos_ant = {t for (t,) in db.session.query(Agendamento.tutor_id)
                     .filter(_ativo(), _entre(Agendamento.data, anterior)).distinct()}
    voltaram = atendidos_ant & atendidos

    ultima, futuros = _ultimas_visitas(hoje)
    ativos_ids = {t for (t,) in db.session.query(Tutor.id).filter(Tutor.ativo.is_(True))}
    faixas = {"30": 0, "60": 0, "90": 0}
    for tid, d in ultima.items():
        if tid not in ativos_ids or tid in futuros:
            continue
        dias = (hoje - d).days
        if dias >= 90:
            faixas["90"] += 1
        elif dias >= 60:
            faixas["60"] += 1
        elif dias >= 30:
            faixas["30"] += 1
    nunca = len(ativos_ids - set(ultima) - futuros)

    # intervalo entre visitas por pet, nos últimos 12 meses
    visitas = defaultdict(set)
    for pet_id, d in db.session.query(Agendamento.pet_id, Agendamento.data).filter(
            _ativo(), Agendamento.data <= hoje, Agendamento.data >= hoje - timedelta(days=365)):
        visitas[pet_id].add(d)
    gaps = []
    for datas in visitas.values():
        ordenadas = sorted(datas)
        gaps += [(b - a).days for a, b in zip(ordenadas, ordenadas[1:])]

    return {
        "base": base,
        "atendidos": len(atendidos),
        "novos": len(novos),
        "recorrentes": len(atendidos - novos),
        "atendidos_anterior": len(atendidos_ant),
        "taxa_retorno": round(len(voltaram) / len(atendidos_ant) * 100, 1) if atendidos_ant else None,
        "sem_visita": faixas,
        "nunca_atendidos": nunca,
        "intervalo_medio": round(statistics.mean(gaps), 1) if gaps else None,
        "intervalo_mediana": statistics.median(gaps) if gaps else None,
        "pets_com_retorno": sum(1 for v in visitas.values() if len(v) > 1),
    }


def top_clientes(p: Periodo, limite=10):
    receita = defaultdict(lambda: ZERO)
    visitas = Counter()
    for tid, total, qtd in db.session.query(Agendamento.tutor_id, func.sum(Agendamento.valor), func.count(Agendamento.id)).filter(
            _ativo(), _entre(Agendamento.data, p)).group_by(Agendamento.tutor_id):
        receita[tid] += _dec(total)
        visitas[tid] += qtd
    for tid, total in db.session.query(PacoteCliente.tutor_id, func.sum(PacoteCliente.valor)).filter(
            PacoteCliente.status != "Cancelado", _entre(PacoteCliente.data_inicio, p)).group_by(PacoteCliente.tutor_id):
        receita[tid] += _dec(total)
    for tid, total in db.session.query(Hospedagem.tutor_id, func.sum(Hospedagem.total)).filter(
            Hospedagem.status != "Cancelado", _entre(Hospedagem.entrada, p)).group_by(Hospedagem.tutor_id):
        receita[tid] += _dec(total)
    top = sorted(((tid, v) for tid, v in receita.items() if v > 0), key=lambda kv: kv[1], reverse=True)[:limite]
    tutores = {t.id: t for t in Tutor.query.filter(Tutor.id.in_([t for t, _ in top])).all()} if top else {}
    return [{"tutor": tutores[tid], "receita": v, "visitas": visitas.get(tid, 0)} for tid, v in top if tid in tutores]


# --------------------------------------------------------------------------- pacotes
def resumo_pacotes(p: Periodo, hoje=None) -> dict:
    hoje = hoje or date.today()
    vendidos = db.session.query(
        func.count(PacoteCliente.id),
        func.coalesce(func.sum(PacoteCliente.valor), 0),
        func.coalesce(func.sum(case((PacoteCliente.ciclo_anterior_id.is_(None), 1), else_=0)), 0),
    ).filter(PacoteCliente.status != "Cancelado", _entre(PacoteCliente.data_inicio, p)).one()
    ativos = (PacoteCliente.query.filter(PacoteCliente.status == "Ativo", PacoteCliente.data_fim >= hoje,
                                         PacoteCliente.encerrado_em.is_(None))
              .options(selectinload(PacoteCliente.usos).joinedload(UsoPacote.agendamento)).all())
    vigentes = [pc for pc in ativos if pc.data_inicio <= hoje]
    nao_pagos = db.session.query(func.count(PacoteCliente.id), func.coalesce(func.sum(PacoteCliente.valor), 0)).filter(
        PacoteCliente.status != "Cancelado", PacoteCliente.pago.is_(False)).one()
    ini_dt, fim_dt = datetime.combine(p.inicio, datetime.min.time()), datetime.combine(p.fim + timedelta(days=1), datetime.min.time())
    decisoes = Counter(dict(db.session.query(RenovacaoPacote.decisao, func.count(RenovacaoPacote.id)).filter(
        RenovacaoPacote.decidida_em >= ini_dt, RenovacaoPacote.decidida_em < fim_dt).group_by(RenovacaoPacote.decisao).all()))
    expirados = db.session.query(func.coalesce(func.sum(RenovacaoPacote.creditos_expirados), 0)).filter(
        RenovacaoPacote.decidida_em >= ini_dt, RenovacaoPacote.decidida_em < fim_dt).scalar() or 0
    pendentes = db.session.query(func.count(PacoteCliente.id)).filter(
        PacoteCliente.status == "Ativo", PacoteCliente.data_fim < hoje, ~PacoteCliente.proximo_ciclo.has()).scalar() or 0
    encerrados = db.session.query(func.count(PacoteCliente.id)).filter(_entre(PacoteCliente.encerrado_em, p)).scalar() or 0
    decididas = decisoes.get("Aprovada", 0) + decisoes.get("Recusada", 0)
    consumidos = sum(pc.consumidos for pc in vigentes)
    contratados = sum(pc.quantidade_total or 0 for pc in vigentes)
    return {
        "vendidos": int(vendidos[0] or 0),
        "vendidos_valor": _dec(vendidos[1]),
        "novos": int(vendidos[2] or 0),
        "renovados": int(vendidos[0] or 0) - int(vendidos[2] or 0),
        "ativos": len(vigentes),
        "futuros": len(ativos) - len(vigentes),
        "vencendo_7": sum(1 for pc in vigentes if pc.data_fim <= hoje + timedelta(days=7)),
        "creditos_disponiveis": sum(pc.saldo_utilizavel for pc in vigentes),
        "uso_pct": round(consumidos / contratados * 100, 1) if contratados else None,
        "nao_pagos": int(nao_pagos[0] or 0),
        "nao_pagos_valor": _dec(nao_pagos[1]),
        "renovacoes_aprovadas": decisoes.get("Aprovada", 0),
        "renovacoes_recusadas": decisoes.get("Recusada", 0),
        "taxa_renovacao": round(decisoes.get("Aprovada", 0) / decididas * 100, 1) if decididas else None,
        "creditos_expirados": int(expirados),
        "renovacoes_pendentes": int(pendentes),
        "encerrados": int(encerrados),
    }


def pacotes_por_modelo(p: Periodo):
    from .models import Pacote
    rows = db.session.query(Pacote.nome, func.count(PacoteCliente.id), func.sum(PacoteCliente.valor)).join(
        Pacote, PacoteCliente.pacote_id == Pacote.id).filter(
        PacoteCliente.status != "Cancelado", _entre(PacoteCliente.data_inicio, p)).group_by(Pacote.nome).all()
    return sorted(({"nome": n, "qtd": q, "valor": _dec(v)} for n, q, v in rows), key=lambda x: x["valor"], reverse=True)


def evolucao_pacotes(p: Periodo) -> dict:
    g = granularidade(p)
    rows = db.session.query(PacoteCliente.data_inicio, PacoteCliente.ciclo_anterior_id).filter(
        PacoteCliente.status != "Cancelado", _entre(PacoteCliente.data_inicio, p)).all()
    return {
        "tipo": "barras",
        "empilhado": True,
        "granularidade": g,
        "rotulos": [_rotulo_bucket(k, g) for k in _buckets(p, g)],
        "series": [
            {"nome": "Novos contratos", "cor": "var(--chart-1)", "valores": _serie(p, g, [(d, 1) for d, c in rows if c is None])},
            {"nome": "Renovações", "cor": "var(--chart-2)", "valores": _serie(p, g, [(d, 1) for d, c in rows if c is not None])},
        ],
    }


def pacotes_vencendo(hoje=None, dias=7, limite=8):
    hoje = hoje or date.today()
    itens = (PacoteCliente.query.filter(PacoteCliente.status == "Ativo", PacoteCliente.encerrado_em.is_(None),
                                        PacoteCliente.data_inicio <= hoje,
                                        PacoteCliente.data_fim >= hoje, PacoteCliente.data_fim <= hoje + timedelta(days=dias))
             .options(joinedload(PacoteCliente.tutor), joinedload(PacoteCliente.pet), joinedload(PacoteCliente.pacote),
                      selectinload(PacoteCliente.usos).joinedload(UsoPacote.agendamento))
             .order_by(PacoteCliente.data_fim).all())
    return {"total": len(itens), "itens": itens[:limite]}


# --------------------------------------------------------------------------- alertas
def alertas(p: Periodo, hoje=None, comparativo=None) -> list:
    """Central de oportunidades e alertas. Cada item aponta para a tela onde agir.

    ``comparativo`` = (ativos_atual, ativos_anterior) para o alerta de queda de volume.
    """
    hoje = hoje or date.today()
    itens = []

    sv = sem_visita(hoje, minimo=60, limite=6)
    if sv["total"]:
        itens.append({
            "nivel": "warn", "icone": "bi-person-dash",
            "titulo": f"{sv['total']} cliente(s) sem visita há 60 dias ou mais",
            "texto": "Sem agendamento futuro. Os mais recentes são os mais fáceis de recuperar.",
            "link": ("tutores.index", {"mostrar": "todos"}), "link_rotulo": "Ver clientes",
            "clientes": sv["itens"],
        })

    venc = pacotes_vencendo(hoje)
    if venc["total"]:
        itens.append({
            "nivel": "warn", "icone": "bi-hourglass-split",
            "titulo": f"{venc['total']} pacote(s) vencem nos próximos 7 dias",
            "texto": "Créditos não usados expiram no vencimento. Vale lembrar o cliente.",
            "link": ("pacotes.index", {"situacao": "vencendo"}), "link_rotulo": "Ver pacotes",
            "pacotes": venc["itens"],
        })

    pend = db.session.query(func.count(PacoteCliente.id)).filter(
        PacoteCliente.status == "Ativo", PacoteCliente.data_fim < hoje, ~PacoteCliente.proximo_ciclo.has()).scalar() or 0
    if pend:
        itens.append({
            "nivel": "info", "icone": "bi-arrow-repeat",
            "titulo": f"{pend} renovação(ões) aguardando decisão",
            "texto": "Pacotes vencidos que ainda não foram renovados nem encerrados.",
            "link": ("pacotes.renovacoes", {}), "link_rotulo": "Decidir",
        })

    abertos = db.session.query(func.count(Agendamento.id), func.coalesce(func.sum(Agendamento.valor), 0),
                               func.min(Agendamento.data)).filter(
        _ativo(), Agendamento.pago.is_(False), Agendamento.valor > 0, Agendamento.data < hoje).one()
    if abertos[0]:
        itens.append({
            "nivel": "danger", "icone": "bi-cash-stack",
            "titulo": f"{abertos[0]} atendimento(s) passado(s) sem pagamento",
            "texto": "Atendimentos ativos com valor a cobrar e sem pagamento registrado.",
            "valor": _dec(abertos[1]),
            "link": ("financeiro.index", {"data_ini": abertos[2].isoformat(), "data_fim": (hoje - timedelta(days=1)).isoformat()}),
            "link_rotulo": "Cobrar",
        })

    npg = db.session.query(func.count(PacoteCliente.id), func.coalesce(func.sum(PacoteCliente.valor), 0)).filter(
        PacoteCliente.status != "Cancelado", PacoteCliente.pago.is_(False)).one()
    if npg[0]:
        itens.append({
            "nivel": "danger", "icone": "bi-ticket-perforated",
            "titulo": f"{npg[0]} pacote(s) com pagamento pendente",
            "texto": "Inclui ciclos ativos e encerrados que ainda não foram pagos.",
            "valor": _dec(npg[1]),
            "link": ("pacotes.index", {"situacao": "pendente", "status": ""}), "link_rotulo": "Ver pacotes",
        })

    prox = Periodo("personalizado", hoje + timedelta(days=1), hoje + timedelta(days=7))
    occ = ocupacao(prox)
    vazios = [d for d in occ["diario"] if d["aberto"] and d["pct"] is not None and d["pct"] < 30]
    if vazios:
        itens.append({
            "nivel": "brand", "icone": "bi-calendar-plus",
            "titulo": f"{len(vazios)} dia(s) com agenda abaixo de 30% nos próximos 7 dias",
            "texto": "Boa janela para oferecer horários a clientes sem visita recente.",
            "dias": vazios,
        })

    if comparativo:
        atual, anterior = comparativo
        var = variacao(atual, anterior)
        if anterior >= 5 and var is not None and var <= -15:
            itens.append({
                "nivel": "danger", "icone": "bi-graph-down-arrow",
                "titulo": f"Volume de atendimentos {abs(var):.0f}% abaixo do período anterior",
                "texto": f"{atual} atendimentos ativos contra {anterior} no período anterior equivalente.",
                "link": ("agenda.index", {}), "link_rotulo": "Abrir agenda",
            })

    ult90 = Periodo("personalizado", hoje - timedelta(days=89), hoje)
    linhas = _linhas_agenda(ult90)
    hm = heatmap(linhas, _Grade(ult90.inicio, ult90.fim))
    if hm["picos"] and hm["picos"][0]["qtd"] >= 3:
        texto = ", ".join(f"{x['dia']} {x['hora']:02d}h ({x['qtd']})" for x in hm["picos"])
        itens.append({
            "nivel": "ok", "icone": "bi-clock-history",
            "titulo": "Horários de maior procura (últimos 90 dias)",
            "texto": f"{texto}. Priorize estes horários para clientes de pacote e evite bloqueios neles.",
        })
    return itens


# --------------------------------------------------------------------------- abas
def dados_aba(aba: str, p: Periodo, hoje=None) -> dict:
    """Calcula apenas o necessário para a aba pedida (carregamento sob demanda)."""
    hoje = hoje or date.today()
    ant = periodo_anterior(p)
    out = {"anterior": ant}
    if aba == "visao":
        grade = _Grade(min(p.inicio, ant.inicio), p.fim)
        linhas, linhas_ant = _linhas_agenda(p), _linhas_agenda(ant)
        fin, fin_ant = resumo_financeiro(p), resumo_financeiro(ant)
        at, at_ant = resumo_atendimentos(p, linhas, grade), resumo_atendimentos(ant, linhas_ant, grade)
        out.update(
            fin=fin, fin_ant=fin_ant, at=at, at_ant=at_ant,
            cli=resumo_clientes(p, ant, linhas, hoje),
            evolucao=evolucao_financeira(p),
            servicos=ranking_servicos(p, limite=5),
            alertas=alertas(p, hoje, comparativo=(at["ativos"], at_ant["ativos"])),
        )
    elif aba == "financeiro":
        out.update(
            fin=resumo_financeiro(p), fin_ant=resumo_financeiro(ant),
            formas=formas_pagamento(p),
            evolucao=evolucao_financeira(p),
            mensal=receita_mensal_comparativa(hoje),
        )
    elif aba == "atendimentos":
        grade = _Grade(min(p.inicio, ant.inicio), p.fim)
        linhas, linhas_ant = _linhas_agenda(p), _linhas_agenda(ant)
        out.update(
            at=resumo_atendimentos(p, linhas, grade), at_ant=resumo_atendimentos(ant, linhas_ant, grade),
            evolucao=evolucao_atendimentos(p, linhas),
            heatmap=heatmap(linhas, grade),
            servicos=ranking_servicos(p),
        )
    elif aba == "clientes":
        linhas = _linhas_agenda(p)
        out.update(
            cli=resumo_clientes(p, ant, linhas, hoje),
            cli_ant=resumo_clientes(ant, periodo_anterior(ant), None, hoje),
            top=top_clientes(p),
            sem_visita=sem_visita(hoje, minimo=60, limite=12),
        )
    elif aba == "pacotes":
        out.update(
            pac=resumo_pacotes(p, hoje), pac_ant=resumo_pacotes(ant, hoje),
            evolucao=evolucao_pacotes(p),
            modelos=pacotes_por_modelo(p),
            vencendo=pacotes_vencendo(hoje, limite=12),
            fin=resumo_financeiro(p),
        )
    return out
