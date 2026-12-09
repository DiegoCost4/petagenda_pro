"""Gera um banco SQLite de DEMONSTRAÇÃO com dados sintéticos.

Uso exclusivo em ambiente local (capturas de tela, testes visuais, treinamento).
Nunca aponte para o banco de produção: o script recusa qualquer arquivo que já
exista e só aceita SQLite.

    python -m scripts.seed_demo caminho/novo-demo.db

Os nomes e telefones são inventados. As datas são relativas ao dia da execução.
"""
import os
import random
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

FIRST_NAMES = [
    "Ana", "Bruno", "Carla", "Daniel", "Eduarda", "Felipe", "Gabriela", "Henrique", "Isabela", "João",
    "Karina", "Lucas", "Mariana", "Nicolas", "Olívia", "Pedro", "Rafaela", "Samuel", "Tatiane", "Vinícius",
    "Beatriz", "Caio", "Débora", "Fábio", "Helena", "Igor", "Juliana", "Leonardo", "Marcela", "Otávio",
    "Paula", "Renato", "Sofia", "Thiago", "Vanessa", "Yasmin", "André", "Camila", "Diego", "Letícia",
]
LAST_NAMES = ["Silva", "Souza", "Oliveira", "Costa", "Pereira", "Almeida", "Ribeiro", "Martins", "Rocha", "Lima", "Barros", "Teixeira"]
PET_NAMES = [
    "Thor", "Mel", "Bob", "Luna", "Nina", "Max", "Pipoca", "Fred", "Belinha", "Toby", "Amora", "Zeca", "Lola",
    "Simba", "Bidu", "Maya", "Paçoca", "Theo", "Kira", "Billy", "Cookie", "Pandora", "Marley", "Lili", "Rex",
    "Jade", "Bolt", "Mia", "Chico", "Pérola", "Duke", "Bela", "Ozzy", "Frida", "Tobias", "Cacau", "Snoopy",
    "Princesa", "Bento", "Malu", "Nala", "Pingo", "Sushi", "Teca", "Uva", "Vida", "Zoe", "Biscoito", "Docinho",
    "Fumaça", "Gaia", "Juju", "Lucky", "Mike", "Neguinho",
]
BREEDS = {
    "Pequeno": ["Shih-tzu", "Lhasa Apso", "Yorkshire", "Maltês", "Poodle", "Spitz", "SRD"],
    "Médio": ["Beagle", "Cocker", "Border Collie", "Bulldog Francês", "SRD"],
    "Grande": ["Golden Retriever", "Labrador", "Pastor Alemão", "Husky", "SRD"],
}


def main(target: str):
    path = Path(target).resolve()
    if path.exists():
        raise SystemExit(f"Recusado: {path} já existe. Informe um arquivo novo.")
    path.parent.mkdir(parents=True, exist_ok=True)
    os.environ["DATABASE_URL"] = f"sqlite:///{path.as_posix()}"

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app import create_app, seed_defaults
    from app.extensions import db
    from app.models import (
        Agendamento, AgendamentoServico, Hospedagem, HospedagemPet, Pacote, PacoteCliente,
        Pagamento, Pet, RenovacaoPacote, Servico, Tutor, UsoPacote, User, BloqueioAgenda,
        HotelConfig,
    )
    from app.package_validity import vencimento

    app = create_app()
    if not app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:///"):
        raise SystemExit("Recusado: o gerador só roda em SQLite local.")

    rng = random.Random(20261209)
    hoje = date.today()
    with app.app_context():
        db.create_all()
        seed_defaults()
        admin = User.query.filter_by(email="admin@petagenda.local").first()
        if db.session.get(HotelConfig, 1) is None:
            db.session.add(HotelConfig(id=1, diaria_padrao=Decimal("80")))
        servicos = Servico.query.all()
        banho = {s.porte: s for s in servicos if s.nome == "Banho"}
        banho_tosa = {s.porte: s for s in servicos if s.nome == "Banho + Tosa"}
        extras = [s for s in servicos if s.porte == "Todos"]
        hidratacao = Servico(nome="Hidratação", porte="Todos", duracao_minutos=0, valor=Decimal("25"), ativo=True)
        db.session.add(hidratacao)
        extras.append(hidratacao)

        modelos = [
            Pacote(servico=banho["Pequeno"], nome="Mensal 4 banhos P", quantidade_atendimentos=4, valor=Decimal("180"), ativo=True),
            Pacote(servico=banho["Médio"], nome="Mensal 4 banhos M", quantidade_atendimentos=4, valor=Decimal("250"), ativo=True),
            Pacote(servico=banho["Grande"], nome="Mensal 4 banhos G", quantidade_atendimentos=4, valor=Decimal("360"), ativo=True),
            Pacote(servico=banho["Pequeno"], nome="Quinzenal 2 banhos P", quantidade_atendimentos=2, valor=Decimal("95"), ativo=True),
        ]
        db.session.add_all(modelos)

        tutores, pets = [], []
        usados = set()
        for i in range(44):
            while True:
                nome = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
                if nome not in usados:
                    usados.add(nome)
                    break
            criado = datetime.combine(hoje - timedelta(days=rng.randint(5, 260)), time(10))
            tutor = Tutor(nome=nome, telefone=f"(31) 9{rng.randint(1000, 9999)}-{rng.randint(1000, 9999)}",
                          bairro=rng.choice(["Centro", "Savassi", "Funcionários", "Pampulha", "Buritis", "Sion"]),
                          ativo=True, created_at=criado, updated_at=criado)
            tutores.append(tutor)
            for _ in range(1 if rng.random() < 0.72 else 2):
                porte = rng.choices(["Pequeno", "Médio", "Grande"], [6, 3, 2])[0]
                pet = Pet(tutor=tutor, nome=PET_NAMES[len(pets) % len(PET_NAMES)], especie="Cachorro" if rng.random() < .9 else "Gato",
                          porte=porte, raca=rng.choice(BREEDS[porte]), sexo=rng.choice(["Macho", "Fêmea"]), ativo=True,
                          restricoes="Sensível a secador" if rng.random() < .1 else None,
                          data_aniversario=(hoje + timedelta(days=rng.randint(1, 6))).replace(year=2020) if len(pets) == 3 else None)
                pets.append(pet)
        db.session.add_all(tutores + pets)
        db.session.flush()

        # Contratos de pacote em ciclos mensais encadeados.
        ciclos = []
        for pet in rng.sample([p for p in pets if p.especie == "Cachorro"], 20):
            modelo = next(m for m in modelos if m.servico.porte == pet.porte) if rng.random() < .85 else modelos[3]
            if modelo.servico.porte != pet.porte:
                modelo = next(m for m in modelos if m.servico.porte == pet.porte)
            inicio = hoje - timedelta(days=rng.randint(10, 170))
            anterior = None
            raiz = None
            while True:
                fim = vencimento(inicio)
                ciclo = PacoteCliente(pacote=modelo, tutor_id=pet.tutor_id, pet_id=pet.id, data_inicio=inicio, data_fim=fim,
                                      dia_ancora=inicio.day, quantidade_total=modelo.quantidade_atendimentos, valor=modelo.valor,
                                      status="Ativo", pago=False)
                if anterior:
                    ciclo.ciclo_anterior_id = anterior.id
                    ciclo.contrato_id = raiz.id
                    ciclo.tipo_renovacao = "Normal"
                    ciclo.aprovado_em = datetime.combine(inicio, time(9))
                    ciclo.aprovado_por_id = admin.id
                db.session.add(ciclo)
                db.session.flush()
                raiz = raiz or ciclo
                if anterior:
                    db.session.add(RenovacaoPacote(ciclo_anterior_id=anterior.id, novo_ciclo_id=ciclo.id, decisao="Aprovada",
                                                   tipo="Normal", usuario_id=admin.id, decidida_em=datetime.combine(inicio, time(9))))
                ciclos.append(ciclo)
                proximo = fim + timedelta(days=1)
                if fim < hoje - timedelta(days=3) and rng.random() < .82:
                    ciclo.status = "Encerrado"
                    ciclo.encerrado_em = proximo
                    anterior, inicio = ciclo, proximo
                    continue
                if fim < hoje and rng.random() < .4:
                    ciclo.status = "Encerrado"
                    ciclo.encerrado_em = proximo
                    db.session.add(RenovacaoPacote(ciclo_anterior_id=ciclo.id, decisao="Recusada", tipo="Normal",
                                                   usuario_id=admin.id, decidida_em=datetime.combine(proximo, time(9))))
                break
            for ciclo_item in [c for c in ciclos if c.pet_id == pet.id]:
                if ciclo_item.data_inicio < hoje - timedelta(days=20) or rng.random() < .65:
                    ciclo_item.pago = True
                    ciclo_item.forma_pagamento = rng.choices(["Pix", "Cartão de crédito", "Dinheiro"], [6, 3, 1])[0]
                    ciclo_item.data_pagamento = min(hoje, ciclo_item.data_inicio + timedelta(days=rng.choice([0, 0, 1, 3])))
        db.session.flush()

        usos_por_ciclo = {c.id: 0 for c in ciclos}

        def ciclo_para(pet, dia):
            for c in ciclos:
                if c.pet_id == pet.id and c.data_inicio <= dia <= c.data_fim and usos_por_ciclo[c.id] < c.quantidade_total:
                    return c
            return None

        clientes_frequentes = rng.sample(pets, 26)
        db.session.add(BloqueioAgenda(data=hoje + timedelta(days=2), hora_inicio="12:00", hora_fim="13:30", motivo="Manutenção da banheira"))
        inicio_hist = hoje - timedelta(days=185)
        dia = inicio_hist
        while dia <= hoje + timedelta(days=14):
            if dia.weekday() == 6:
                dia += timedelta(days=1)
                continue
            fim_expediente = 14 * 60 if dia.weekday() == 5 else 18 * 60
            crescimento = 0.75 + 0.35 * ((dia - inicio_hist).days / 185)
            alvo = max(2, int(rng.gauss(6.2 if dia <= hoje else 3.2, 1.6) * crescimento))
            minuto = 8 * 60
            feitos = 0
            while feitos < alvo and minuto < fim_expediente - 60:
                minuto += rng.choice([0, 0, 0, 30, 60])
                pet = rng.choice(clientes_frequentes if rng.random() < .7 else pets)
                ciclo = ciclo_para(pet, dia) if dia >= hoje - timedelta(days=200) else None
                if ciclo and rng.random() < .85:
                    principal = ciclo.pacote.servico
                else:
                    ciclo = None
                    principal = (banho_tosa if rng.random() < .3 and pet.porte in banho_tosa else banho)[pet.porte]
                itens = [principal] + ([rng.choice(extras)] if rng.random() < .22 else [])
                duracao = sum(s.duracao_minutos for s in itens)
                if minuto + duracao > fim_expediente:
                    break
                inicio_txt = f"{minuto // 60:02d}:{minuto % 60:02d}"
                fim_min = minuto + duracao
                fim_txt = f"{fim_min // 60:02d}:{fim_min % 60:02d}"
                total = sum(Decimal(s.valor) for s in itens)
                valor = total - (Decimal(principal.valor) if ciclo else 0)
                if dia < hoje:
                    status = rng.choices(["Entregue", "Cancelado", "Faltou", "Agendado"], [90, 5, 3, 2])[0]
                elif dia == hoje:
                    status = "Entregue" if minuto < 10 * 60 else ("Em atendimento" if minuto < 11 * 60 else rng.choice(["Agendado", "Confirmado"]))
                else:
                    status = rng.choice(["Agendado", "Agendado", "Confirmado"])
                ag = Agendamento(tutor_id=pet.tutor_id, pet_id=pet.id, servico_id=principal.id, data=dia,
                                 hora_inicio=inicio_txt, hora_fim=fim_txt, valor=valor, status=status, pago=False)
                db.session.add(ag)
                db.session.flush()
                for ordem, s in enumerate(itens):
                    db.session.add(AgendamentoServico(agendamento_id=ag.id, servico_id=s.id, ordem=ordem,
                                                      valor=s.valor, duracao_minutos=s.duracao_minutos))
                if ciclo:
                    db.session.add(UsoPacote(pacote_cliente_id=ciclo.id, agendamento_id=ag.id, data_consumo=dia, quantidade=1))
                    if status not in {"Cancelado", "Faltou"}:
                        usos_por_ciclo[ciclo.id] += 1
                    if valor <= 0:
                        ag.forma_pagamento, ag.pago = "Pacote", True
                if valor > 0 and status == "Entregue" and rng.random() < .93:
                    forma = rng.choices(["Pix", "Dinheiro", "Cartão de débito", "Cartão de crédito"], [62, 10, 12, 16])[0]
                    ag.pago, ag.forma_pagamento = True, forma
                    db.session.add(Pagamento(agendamento_id=ag.id, valor=valor, forma_pagamento=forma, status="Pago",
                                             data_pagamento=min(hoje, dia + timedelta(days=rng.choice([0] * 9 + [2])))))
                if dia < hoje and rng.random() < .015:
                    ag.excluido_em = datetime.combine(dia, time(7))
                    ag.excluido_por_id = admin.id
                minuto = fim_min
                feitos += 1
            dia += timedelta(days=1)

        for i in range(6):
            tutor = rng.choice(tutores)
            entrada = hoje + timedelta(days=rng.randint(-60, 10))
            diarias = rng.randint(1, 5)
            total = Decimal("80") * diarias * len(tutor.pets)
            status = "Finalizado" if entrada + timedelta(days=diarias) < hoje else ("Hospedado" if entrada <= hoje else "Agendado")
            h = Hospedagem(tutor_id=tutor.id, entrada=entrada, saida=entrada + timedelta(days=diarias), diaria=Decimal("80"),
                           diarias=diarias, subtotal=total, desconto_percentual=0, desconto_valor=0, total=total, status=status,
                           pago=status == "Finalizado", data_pagamento=entrada + timedelta(days=diarias) if status == "Finalizado" else None,
                           forma_pagamento="Pix" if status == "Finalizado" else None)
            db.session.add(h)
            db.session.flush()
            for pet in tutor.pets:
                db.session.add(HospedagemPet(hospedagem_id=h.id, pet_id=pet.id))
        db.session.commit()
        print(f"Base de demonstração criada em {path}")
        print(f"Agendamentos: {Agendamento.query.count()} | Pacotes: {PacoteCliente.query.count()} | Tutores: {Tutor.query.count()}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
