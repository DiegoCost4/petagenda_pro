"""Testes do Dashboard gerencial (app/analytics.py e rota /dashboard/)."""
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from flask import g

from app import analytics as A
from app import create_app
from app.extensions import db
from app.models import (
    Agendamento, AgendamentoServico, HorarioFuncionamento, Pacote, PacoteCliente, Pagamento, Pet,
    Servico, Tutor, User, UsoPacote,
)
from config import Config

DIA = date(2030, 3, 4)  # segunda-feira, longe de dados reais e do "hoje" da máquina


class AnalyticsBase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        url = f"sqlite:///{Path(self.directory.name) / 'petagenda.db'}"
        with patch.object(Config, 'SQLALCHEMY_DATABASE_URI', url):
            self.app = create_app()
        self.app.config['TESTING'] = True
        self.context = self.app.app_context()
        self.context.push()
        self.admin = User(nome='Admin', email='admin@example.com', senha_hash='x', role='admin', ativo=True)
        self.operador = User(nome='Operador', email='op@example.com', senha_hash='x', role='operador', ativo=True)
        self.banho = Servico(nome='Banho', porte='Médio', duracao_minutos=60, valor=Decimal('50'))
        self.unhas = Servico(nome='Corte de unhas', porte='Todos', duracao_minutos=0, valor=Decimal('20'))
        self.tutor = Tutor(nome='Tutor Teste', telefone='31999990000')
        db.session.add_all([self.admin, self.operador, self.banho, self.unhas, self.tutor])
        db.session.flush()
        self.pet = Pet(tutor_id=self.tutor.id, nome='Rex', porte='Médio')
        self.modelo = Pacote(servico_id=self.banho.id, nome='4 banhos', quantidade_atendimentos=4, valor=Decimal('180'))
        db.session.add_all([self.pet, self.modelo])
        # horário conhecido para a segunda-feira: 08:00-12:00, sem pausa
        horario = HorarioFuncionamento.query.filter_by(dia_semana=0).first()
        if not horario:
            horario = HorarioFuncionamento(dia_semana=0, nome_dia='Segunda', hora_inicio='08:00', hora_fim='12:00')
            db.session.add(horario)
        horario.hora_inicio, horario.hora_fim, horario.pausa_inicio, horario.pausa_fim, horario.ativo = '08:00', '12:00', None, None, True
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.context.pop()
        self.directory.cleanup()

    def login(self, user):
        with self.client.session_transaction() as session:
            session['_user_id'] = str(user.id)
            session['_fresh'] = True
        if hasattr(g, '_login_user'):
            del g._login_user

    def agendar(self, data=DIA, inicio='08:00', fim='09:00', valor='50', status='Entregue', servicos=None, **extra):
        ag = Agendamento(tutor_id=self.tutor.id, pet_id=self.pet.id, servico_id=self.banho.id, data=data,
                         hora_inicio=inicio, hora_fim=fim, valor=Decimal(valor), status=status, **extra)
        db.session.add(ag)
        db.session.flush()
        for ordem, servico in enumerate(servicos or [self.banho]):
            db.session.add(AgendamentoServico(agendamento_id=ag.id, servico_id=servico.id, ordem=ordem,
                                              valor=servico.valor, duracao_minutos=servico.duracao_minutos))
        return ag

    def pagar(self, ag, data=DIA, forma='Pix'):
        ag.pago = True
        db.session.add(Pagamento(agendamento_id=ag.id, valor=ag.valor, forma_pagamento=forma, data_pagamento=data))

    def vender_pacote(self, inicio=DIA, pago=True, **extra):
        pc = PacoteCliente(pacote_id=self.modelo.id, tutor_id=self.tutor.id, pet_id=self.pet.id, data_inicio=inicio,
                           data_fim=inicio + timedelta(days=29), quantidade_total=4, valor=Decimal('180'),
                           pago=pago, data_pagamento=inicio if pago else None, forma_pagamento='Pix' if pago else None,
                           status='Ativo', **extra)
        db.session.add(pc)
        db.session.flush()
        return pc


class FinanceiroTests(AnalyticsBase):
    def test_pacote_nao_e_contado_duas_vezes(self):
        pc = self.vender_pacote()
        coberto = self.agendar(valor='0', inicio='08:00', fim='09:00')
        coberto_extra = self.agendar(valor='20', inicio='09:00', fim='10:00', servicos=[self.banho, self.unhas])
        for ag in (coberto, coberto_extra):
            db.session.add(UsoPacote(pacote_cliente_id=pc.id, agendamento_id=ag.id, data_consumo=DIA))
        avulso = self.agendar(valor='50', inicio='10:00', fim='11:00')
        self.pagar(avulso)
        db.session.commit()

        fin = A.resumo_financeiro(A.Periodo('personalizado', DIA, DIA))
        self.assertEqual(fin['competencia'], Decimal('250'))  # 180 pacote + 0 + 20 extra + 50 avulso
        self.assertEqual(fin['recebido'], Decimal('230'))     # 180 pacote + 50 avulso
        self.assertEqual(fin['a_receber'], Decimal('20'))     # só o extra não pago
        origem = {o['chave']: o for o in fin['origem']}
        self.assertEqual(origem['pacotes']['competencia'], Decimal('180'))
        self.assertEqual(origem['atendimentos']['competencia'], Decimal('70'))
        # ticket médio considera só atendimentos com valor cobrado (20 e 50)
        self.assertEqual(fin['ticket_medio'], Decimal('35'))

        servicos = {s['nome']: s for s in A.ranking_servicos(A.Periodo('personalizado', DIA, DIA))}
        self.assertEqual(servicos['Banho']['qtd'], 3)
        self.assertEqual(servicos['Banho']['qtd_pacote'], 2)
        self.assertEqual(servicos['Banho']['receita'], Decimal('50'))
        self.assertEqual(servicos['Corte de unhas']['receita'], Decimal('20'))
        self.assertEqual(sum(s['receita'] for s in servicos.values()), origem['atendimentos']['competencia'])

    def test_competencia_e_recebido_usam_datas_diferentes(self):
        ag = self.agendar(data=DIA - timedelta(days=40))
        self.pagar(ag, data=DIA)
        db.session.commit()
        p = A.Periodo('personalizado', DIA, DIA)
        fin = A.resumo_financeiro(p)
        self.assertEqual(fin['competencia'], Decimal('0'))
        self.assertEqual(fin['recebido'], Decimal('50'))
        formas = A.formas_pagamento(p)
        self.assertEqual(formas[0]['nome'], 'Pix')
        self.assertEqual(formas[0]['pct'], 100.0)

    def test_cancelados_faltas_e_excluidos_fora_do_faturamento(self):
        from datetime import datetime
        self.agendar(inicio='08:00', fim='09:00', valor='50')
        self.agendar(inicio='09:00', fim='10:00', valor='50', status='Cancelado')
        self.agendar(inicio='10:00', fim='11:00', valor='50', status='Faltou')
        self.agendar(inicio='11:00', fim='12:00', valor='50', excluido_em=datetime(2030, 3, 4, 12))
        cancelado_pago = self.agendar(inicio='11:00', fim='12:00', valor='30', status='Cancelado')
        self.pagar(cancelado_pago)
        db.session.commit()
        p = A.Periodo('personalizado', DIA, DIA)
        fin = A.resumo_financeiro(p)
        self.assertEqual(fin['competencia'], Decimal('50'))
        self.assertEqual(fin['recebido'], Decimal('30'))  # pagamento preservado continua contando como recebido
        at = A.resumo_atendimentos(p)
        self.assertEqual(at['ativos'], 1)
        self.assertEqual(at['total'], 4)          # excluído fica fora
        self.assertEqual(at['excluidos'], 1)
        self.assertEqual(at['cancelados'], 2)
        self.assertEqual(at['faltas'], 1)
        self.assertEqual(at['taxa_cancelamento'], 75.0)

    def test_mes_em_andamento_nao_tem_variacao(self):
        self.agendar(data=DIA)
        self.agendar(data=DIA - timedelta(days=31), inicio='09:00', fim='10:00')
        db.session.commit()
        linhas = A.receita_mensal_comparativa(hoje=DIA, meses=3)['linhas']
        self.assertTrue(linhas[-1]['parcial'])
        self.assertIsNone(linhas[-1]['variacao'])


class AtendimentosTests(AnalyticsBase):
    def test_ocupacao_usa_horario_funcionamento_e_bloqueios(self):
        from app.models import BloqueioAgenda
        self.agendar(inicio='08:00', fim='09:00')
        self.agendar(inicio='08:30', fim='09:30')  # sobreposição não conta duas vezes
        db.session.add(BloqueioAgenda(data=DIA, hora_inicio='11:00', hora_fim='12:00', motivo='Teste'))
        db.session.commit()
        occ = A.ocupacao(A.Periodo('personalizado', DIA, DIA))
        self.assertEqual(occ['minutos_abertos'], 180)
        self.assertEqual(occ['minutos_ocupados'], 90)
        self.assertEqual(occ['pct'], 50.0)
        self.assertEqual(occ['dias_abertos'], 1)

    def test_heatmap_conta_apenas_ativos(self):
        self.agendar(inicio='08:00', fim='09:00')
        self.agendar(inicio='08:30', fim='09:30', status='Cancelado')
        db.session.commit()
        p = A.Periodo('personalizado', DIA, DIA)
        hm = A.heatmap(A._linhas_agenda(p), A._Grade(DIA, DIA))
        seg = next(l for l in hm['linhas'] if l['dia'] == 'Seg')
        self.assertEqual(next(c for c in seg['celulas'] if c['hora'] == 8)['qtd'], 1)
        self.assertEqual(hm['maximo'], 1)


class ClientesTests(AnalyticsBase):
    def test_novos_recorrentes_e_sem_visita(self):
        outro = Tutor(nome='Antigo', telefone='31988880000')
        db.session.add(outro)
        db.session.flush()
        pet2 = Pet(tutor_id=outro.id, nome='Bob', porte='Médio')
        db.session.add(pet2)
        db.session.flush()
        self.agendar(data=DIA)  # primeiro atendimento do tutor de teste: novo
        db.session.add(Agendamento(tutor_id=outro.id, pet_id=pet2.id, servico_id=self.banho.id,
                                   data=DIA - timedelta(days=70), hora_inicio='08:00', hora_fim='09:00',
                                   valor=Decimal('50'), status='Entregue'))
        db.session.commit()
        p = A.Periodo('personalizado', DIA, DIA)
        cli = A.resumo_clientes(p, A.periodo_anterior(p), hoje=DIA)
        self.assertEqual(cli['atendidos'], 1)
        self.assertEqual(cli['novos'], 1)
        self.assertEqual(cli['recorrentes'], 0)
        self.assertEqual(cli['sem_visita']['60'], 1)
        sv = A.sem_visita(hoje=DIA, minimo=60)
        self.assertEqual([i['tutor'].nome for i in sv['itens']], ['Antigo'])


class PeriodoTests(unittest.TestCase):
    def test_presets_e_periodo_anterior(self):
        hoje = date(2026, 3, 31)
        mes = A.periodo_from_args('mes', hoje=hoje)
        self.assertEqual((mes.inicio, mes.fim), (date(2026, 3, 1), hoje))
        ant = A.periodo_anterior(mes)
        self.assertEqual((ant.inicio, ant.fim), (date(2026, 2, 1), date(2026, 2, 28)))
        mes_ant = A.periodo_from_args('mes_anterior', hoje=hoje)
        self.assertEqual((mes_ant.inicio, mes_ant.fim), (date(2026, 2, 1), date(2026, 2, 28)))
        self.assertEqual(A.periodo_anterior(mes_ant).inicio, date(2026, 1, 1))
        semana = A.periodo_from_args('semana', hoje=hoje)
        self.assertEqual(semana.inicio, date(2026, 3, 30))
        d30 = A.periodo_from_args('30d', hoje=hoje)
        self.assertEqual(d30.dias, 30)
        self.assertEqual(A.periodo_anterior(d30).fim, d30.inicio - timedelta(days=1))
        ano = A.periodo_from_args('ano', hoje=hoje)
        self.assertEqual(A.periodo_anterior(ano).inicio, date(2025, 1, 1))

    def test_personalizado_invertido_e_invalido(self):
        hoje = date(2026, 3, 31)
        p = A.periodo_from_args('personalizado', '2026-03-20', '2026-03-10', hoje=hoje)
        self.assertEqual((p.inicio, p.fim), (date(2026, 3, 10), date(2026, 3, 20)))
        p = A.periodo_from_args('xyz', 'lixo', None, hoje=hoje)
        self.assertEqual(p.chave, 'mes')
        p = A.periodo_from_args('personalizado', '2000-01-01', '2026-03-31', hoje=hoje)
        self.assertEqual(p.dias, A.MAX_DIAS_PERSONALIZADO)

    def test_variacao_sem_base(self):
        self.assertIsNone(A.variacao(10, 0))
        self.assertEqual(A.variacao(110, 100), 10.0)


class RotaDashboardTests(AnalyticsBase):
    def test_somente_admin_acessa(self):
        self.login(self.operador)
        self.assertEqual(self.client.get('/dashboard/').status_code, 403)
        self.client.get('/logout')

    def test_todas_as_abas_e_periodos_respondem(self):
        pc = self.vender_pacote(inicio=date.today())
        ag = self.agendar(data=date.today())
        db.session.add(UsoPacote(pacote_cliente_id=pc.id, agendamento_id=ag.id, data_consumo=date.today()))
        db.session.commit()
        self.login(self.admin)
        for aba in ('visao', 'financeiro', 'atendimentos', 'clientes', 'pacotes', 'invalida'):
            for periodo in ('hoje', 'semana', 'mes', 'mes_anterior', '30d', '90d', 'ano'):
                with self.subTest(aba=aba, periodo=periodo):
                    resp = self.client.get(f'/dashboard/?aba={aba}&periodo={periodo}')
                    self.assertEqual(resp.status_code, 200)
                    self.assertIn('Dashboard', resp.get_data(as_text=True))
        resp = self.client.get('/dashboard/?aba=financeiro&periodo=personalizado&inicio=2026-01-01&fim=2026-01-31')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('01/01/2026 a 31/01/2026', resp.get_data(as_text=True))

    def test_dashboard_nao_altera_o_banco(self):
        self.agendar(data=date.today())
        db.session.commit()
        antes = (Agendamento.query.count(), Pagamento.query.count(), PacoteCliente.query.count())
        self.login(self.admin)
        for aba in ('visao', 'financeiro', 'atendimentos', 'clientes', 'pacotes'):
            self.client.get(f'/dashboard/?aba={aba}')
        self.assertEqual(antes, (Agendamento.query.count(), Pagamento.query.count(), PacoteCliente.query.count()))


if __name__ == '__main__':
    unittest.main()
