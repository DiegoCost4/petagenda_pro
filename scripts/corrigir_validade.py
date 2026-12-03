"""Audita ciclos fora da regra de 30 dias e, após backup, corrige apenas a validade.

Uso: python -m scripts.corrigir_validade [--apply --backup CAMINHO]
"""
import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
from contextlib import closing
from datetime import date
from pathlib import Path

from app import create_app
from app.extensions import db
from app.models import Pacote, PacoteCliente
from app.package_validity import VALIDADE_DIAS, vencimento


def audit_models():
    return [{"tipo": "modelo", "id": modelo.id, "nome": modelo.nome,
             "validade_atual_dias": modelo.validade_dias,
             "validade_corrigida_dias": VALIDADE_DIAS}
            for modelo in Pacote.query.filter(Pacote.validade_dias != VALIDADE_DIAS)
            .order_by(Pacote.id).all()]


def audit_rows(hoje=None):
    hoje = hoje or date.today()
    result = []
    for ciclo in PacoteCliente.query.order_by(PacoteCliente.id).all():
        fim_correto = vencimento(ciclo.data_inicio)
        if ciclo.data_fim == fim_correto:
            continue
        impedimentos = []
        if ciclo.proximo_ciclo and fim_correto >= ciclo.proximo_ciclo.data_inicio:
            impedimentos.append("sobreposição com o próximo ciclo")
        if ciclo.ciclo_anterior and ciclo.data_inicio <= ciclo.ciclo_anterior.data_fim:
            impedimentos.append("sobreposição com o ciclo anterior")
        if any(uso.agendamento and uso.agendamento.is_ativo and
               not ciclo.data_inicio <= uso.agendamento.data <= fim_correto for uso in ciclo.usos):
            impedimentos.append("agendamento ativo fora da validade corrigida")
        status_atual = ciclo.status_operacional
        reativavel = (ciclo.status == "Ativo" and ciclo.encerrado_em is None and
                      ciclo.saldo > 0 and ciclo.data_inicio <= hoje <= fim_correto)
        result.append({
            "id": ciclo.id,
            "cliente": ciclo.tutor.nome,
            "pet": ciclo.pet.nome,
            "pacote": ciclo.pacote.nome,
            "servico": ciclo.pacote.servico.nome,
            "data_inicio": ciclo.data_inicio.isoformat(),
            "vencimento_atual": ciclo.data_fim.isoformat(),
            "vencimento_corrigido": fim_correto.isoformat(),
            "validade_atual_dias": (ciclo.data_fim - ciclo.data_inicio).days,
            "validade_corrigida_dias": VALIDADE_DIAS,
            "servicos_contratados": ciclo.quantidade_total,
            "servicos_utilizados": ciclo.consumidos,
            "saldo_disponivel": ciclo.saldo,
            "status_operacional": status_atual,
            "status_operacional_apos": ("Ativo" if reativavel else
                                         "Sem saldo" if ciclo.status == "Ativo" and ciclo.saldo == 0 else
                                         "Vencido" if ciclo.status == "Ativo" and fim_correto < hoje else
                                         ciclo.status),
            "status_financeiro": "Pago" if ciclo.pago else "Pendente",
            "impedimentos": impedimentos,
        })
    return result


def make_backup(destino):
    destino = Path(destino).resolve()
    if destino.exists():
        raise ValueError("O destino do backup já existe; escolha um novo arquivo.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    if db.engine.dialect.name == "sqlite":
        origem = Path(db.engine.url.database).resolve()
        if origem == destino or not origem.is_file():
            raise ValueError("Banco SQLite de origem inválido.")
        with closing(sqlite3.connect(f"file:{origem.as_posix()}?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(destino)) as target:
                source.backup(target)
                if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    destino.unlink()
                    raise ValueError("Backup SQLite reprovado no integrity_check.")
    elif db.engine.dialect.name == "postgresql":
        url = db.engine.url
        env = os.environ.copy()
        env.update({"PGHOST": url.host or "localhost", "PGPORT": str(url.port or 5432),
                    "PGUSER": url.username or "", "PGDATABASE": url.database or ""})
        if url.password:
            env["PGPASSWORD"] = url.password
        try:
            subprocess.run(["pg_dump", "--format=custom", "--file", str(destino)],
                           env=env, check=True, capture_output=True)
            subprocess.run(["pg_restore", "--list", str(destino)],
                           check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            destino.unlink(missing_ok=True)
            raise ValueError("Falha ao criar ou validar o backup PostgreSQL.") from exc
    else:
        raise ValueError("Tipo de banco não suportado para backup automático.")
    digest = hashlib.sha256()
    with destino.open("rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            digest.update(bloco)
    return digest.hexdigest()


def apply_rows(rows, models=()):
    rows = [row for row in rows if not row["impedimentos"]]
    try:
        for row in rows:
            ciclo = db.session.get(PacoteCliente, row["id"])
            if (ciclo.data_inicio.isoformat() != row["data_inicio"] or
                    ciclo.data_fim.isoformat() != row["vencimento_atual"]):
                raise ValueError(f"O ciclo {ciclo.id} mudou desde a auditoria.")
            ciclo.data_fim = vencimento(ciclo.data_inicio)
            if ciclo.status == "Ativo" and ciclo.encerrado_em is None:
                ciclo.creditos_expirados = 0
        for row in models:
            modelo = db.session.get(Pacote, row["id"])
            if modelo.validade_dias != row["validade_atual_dias"]:
                raise ValueError(f"O modelo {modelo.id} mudou desde a auditoria.")
            modelo.validade_dias = VALIDADE_DIAS
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Corrige os ciclos após criar backup")
    parser.add_argument("--backup", help="Novo caminho do backup obrigatório com --apply")
    args = parser.parse_args()
    if args.apply and not args.backup:
        parser.error("--apply exige --backup CAMINHO")
    app = create_app()
    with app.app_context():
        rows = audit_rows()
        models = audit_models()
        for row in rows:
            print(json.dumps(row, ensure_ascii=False))
        print(f"Total de ciclos divergentes: {len(rows)}")
        for row in models:
            print(json.dumps(row, ensure_ascii=False))
        print(f"Total de modelos divergentes: {len(models)}")
        if args.apply:
            digest = make_backup(args.backup)
            print(f"Backup validado: {args.backup} | SHA256 {digest}")
            apply_rows(rows, models)
            print(f"Ciclos corrigidos: {sum(not row['impedimentos'] for row in rows)}")
            print(f"Ciclos pendentes de revisão manual: {sum(bool(row['impedimentos']) for row in rows)}")
            print(f"Modelos corrigidos: {len(models)}")


if __name__ == "__main__":
    main()
