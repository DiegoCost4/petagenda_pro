# Fase 1 — Diagnóstico do PetAgenda Pro

Data da análise: 09/12/2026 · Branch: `redesign/saas-dashboard` (criada a partir de `main@902b1b1`)

## 1. Arquitetura e tecnologias

| Camada | Tecnologia | Observação |
|---|---|---|
| Backend | Flask 3.0 + Blueprints (10 módulos) | Renderização no servidor (Jinja2), sem SPA |
| ORM / banco | Flask-SQLAlchemy 3.1, SQLite local ou PostgreSQL | Migração aditiva própria (`flask upgrade-safe`), sem Alembic em uso |
| Autenticação | Flask-Login | Todos os usuários são criados com `role="admin"` |
| Front-end | Bootstrap 5.3 + Bootstrap Icons via CDN, CSS próprio (~720 linhas), JS vanilla | PWA (manifest + service worker) |
| Testes | `unittest` (39 testes, todos passando) | Cobrem agenda, pacotes, ciclos, exclusão lógica, Natal |
| Deploy | GitHub Actions → SSH → `deploy-petagenda` | **Qualquer push em `main` publica em produção** |

Estrutura: `app/models.py` (entidades), `app/routes/*.py` (um blueprint por módulo), `app/templates/<módulo>/*.html`, `app/utils.py` (regras de horário), `app/package_cycles.py` e `app/package_validity.py` (regras de pacote).

## 2. Modelo de dados

```
Tutor 1─N Pet
Tutor/Pet 1─N Agendamento N─1 Servico (principal)
Agendamento 1─N AgendamentoServico N─1 Servico   (vários serviços por atendimento)
Agendamento 1─1 Pagamento                         (único por agendamento — impede duplicidade)
Agendamento 1─1 UsoPacote N─1 PacoteCliente       (consumo de crédito)
Pacote (modelo) 1─N PacoteCliente (ciclo vendido); ciclos encadeados por contrato_id / ciclo_anterior_id
RenovacaoPacote: decisão (Aprovada/Recusada) por ciclo
Hospedagem N─N Pet (hotelzinho), HospedagemEvento (auditoria)
HorarioFuncionamento, BloqueioAgenda, SystemSetting, User
```

## 3. Regras de negócio mapeadas (preservadas integralmente)

- **Agenda em faixa única:** `has_conflict` impede sobreposição entre atendimentos, exceto pets do mesmo tutor no mesmo horário de início. Bloqueios e pausa contam como ocupados.
- **Ativo x inativo:** `is_ativo` = não excluído e status fora de {Cancelado, Faltou}. Só atendimentos ativos consomem crédito e ocupam horário.
- **Cancelar** mantém o item visível; **excluir** é lógico (`excluido_em`, `excluido_por_id`), libera o horário, devolve o crédito e preserva o pagamento.
- **Pacotes:** validade fixa de 30 dias (`vencimento = início + 30`), crédito consumido por `UsoPacote`; valor do agendamento já desconta o serviço coberto (`calcular_valor_cobrado`), portanto **a receita do pacote não é contada de novo no atendimento**.
- **Renovação:** decisão humana; normal encerra o ciclo e registra créditos expirados; antecipada cria o próximo ciclo sem encerrar o atual.
- **Pagamento de pacote encerrado** é permitido e só altera campos financeiros; segundo pagamento é recusado ("já foi registrado").
- **Pagamento de atendimento:** linha única em `pagamentos` (UNIQUE `agendamento_id`); pagar de novo atualiza, nunca duplica.
- **Ocultar valores:** classe `sensitive-value` + preferência em `localStorage`.

## 4. Diagnóstico de experiência (evidências em `docs/evidencias/antes/`)

| # | Problema | Onde | Impacto |
|---|---|---|---|
| U1 | Navegação superior corta módulos em 768–1024px; Financeiro e Hotelzinho só aparecem no menu do usuário | `base.html` | Alto: módulos "somem" no tablet em retrato |
| U2 | Rolagem horizontal de 39px em **todas** as páginas a 390px | CSS global | Médio |
| U3 | Botões do cabeçalho quebram em duas linhas no tablet | `base.html` | Baixo/visual |
| U4 | "Início" mostra 8 indicadores com o mesmo peso; nenhuma hierarquia entre operação e alerta | `dashboard/index.html` | Médio |
| U5 | Agenda é uma lista sem horários livres; mudar status exige abrir o atendimento, escolher no select e confirmar (3 toques + navegação) | `agenda/*` | Alto: tarefa repetida dezenas de vezes por dia |
| U6 | Escolha de horário por `<select>`; lista de 70+ tutores em `<select>` sem busca | `agenda/form.html` | Alto no tablet |
| U7 | Botão "Pagar" do financeiro registra **sempre Pix** (campo oculto) | `financeiro/index.html` | Médio: forma de pagamento errada no relatório |
| U8 | Situação do pacote e situação financeira competem no mesmo visual; sem filtro "vencendo" ou "pagamento pendente" | `pacotes/index.html` | Médio |
| U9 | Busca de tutores não encontra pelo nome do pet | `tutores.index` | Médio |
| U10 | Confirmações usam `confirm()` nativo; não há proteção contra toque duplo em envios | global | Médio |
| U11 | Mistura de duas famílias tipográficas, sombras e raios inconsistentes (8px a 28px), gradientes | `style.css` | Visual |

## 5. Desempenho

- Listas carregam relações sob demanda (N+1): tutores→pets, pacotes→usos→agendamento (para calcular saldo), formulário de agenda→pets por tutor.
- `dashboard.index` carrega **todos** os pacotes ativos em Python para contar vencimentos.
- Volume atual (≈200 agendamentos) não sente; o painel gerencial precisa de consultas agregadas e carregamento por aba.

## 6. Inconsistências encontradas (documentadas, **não alteradas** — aguardam aprovação)

| # | Inconsistência | Arquivo | Proposta |
|---|---|---|---|
| I1 | "Pendente" do Financeiro = previsto − recebido. Mistura bases: recebimentos no período podem ser de itens de outro período, e o valor pode ficar negativo | `routes/financeiro.py` | Calcular pendente item a item (o painel gerencial já faz assim) |
| I2 | `financeiro.pagar` aceita agendamento excluído ou cancelado se chamado diretamente (a tela não oferece o botão) | `routes/financeiro.py` | Recusar no servidor |
| I3 | Pagamento registrado pelo formulário do agendamento usa a **data do atendimento** como data de recebimento | `routes/agenda.py` | Usar a data do dia ou pedir a data |
| I4 | Não há papéis distintos: todo usuário novo é administrador | `routes/configuracoes.py` | Criar papel "operador" sem acesso ao financeiro/painel |
| I5 | Formulários POST sem token CSRF | global | Adicionar Flask-WTF `CSRFProtect` |
| I6 | Parâmetro `next` do login aceita URL externa (redirecionamento aberto) | `routes/auth.py` | Aceitar só caminhos internos |
| I7 | Horários de check-in/out e exclusão exibidos em UTC | templates de hotel/agenda | Converter para o fuso local |

## 7. Plano de implementação

| Fase | Entregas | Commit |
|---|---|---|
| 1 — Diagnóstico | Este documento, gerador de base demo, evidências "antes" | `docs: diagnóstico` |
| 2 — Design System | Tokens, componentes, navegação tablet-first (barra lateral/trilho/barra inferior), modal de confirmação, proteção contra toque duplo | `feat(ui): design system` |
| 3 — Redesign operacional | Hoje, Agenda (linha do tempo, horários livres, avanço de status em 1 toque), Atendimento, Formulário (horários em botões, busca de tutor), Clientes, Pets, Pacotes, Financeiro, Renovações | `feat(ui): telas operacionais` |
| 4 — Dashboard gerencial | Módulo `/dashboard` com 5 abas, filtros de período, comparação, gráficos SVG sem dependência, central de oportunidades | `feat: dashboard gerencial` |
| 5 — Testes | Testes de indicadores e permissões, regressão completa, varredura visual em 6 resoluções | `test: ...` |
| 6 — Documentação | Design system, indicadores, deploy/rollback | `docs: ...` |

Restrições respeitadas: sem mudança de esquema, sem nova dependência Python, nenhuma regra de negócio alterada, nenhum push para `main`.
