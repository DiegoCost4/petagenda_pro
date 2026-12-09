# PetAgenda Pro — Dicionário de indicadores do Dashboard

Implementação: `app/analytics.py` (somente leitura). Rota: `/dashboard/` (apenas administradores). Testes: `tests/test_analytics.py`.

## Regras gerais

| Regra | Definição |
|---|---|
| **Atendimento ativo** | `excluido_em` nulo **e** status diferente de Cancelado e Faltou. Mesmo critério de `Agendamento.is_ativo` e do Financeiro |
| **Atendimento realizado** | Ativo com status Pronto ou Entregue |
| **Excluído** | Nunca entra em nenhum cálculo. A aba Atendimentos mostra apenas a contagem, como informação |
| **Cancelado / Faltou** | Ficam fora do faturamento, da ocupação e das contagens de clientes. Entram só na taxa de cancelamento. O pagamento de um item cancelado continua contando como **recebido**, porque o dinheiro entrou |
| **Receita de pacote** | Entra **uma única vez**, na venda (`data_inicio` do ciclo). O atendimento coberto por pacote só soma o valor extra cobrado: `Agendamento.valor` já exclui o serviço coberto. Assim não há dupla contagem |
| **Competência x caixa** | Faturamento usa a data do serviço ou da venda. Recebido usa a data em que o pagamento entrou |
| **Lucro / margem** | **Não exibidos.** O sistema não registra custos nem despesas |

## Filtro de período e comparação

| Opção | Período | Período anterior comparado |
|---|---|---|
| Hoje | hoje | ontem |
| Esta semana | segunda até hoje | mesmos dias da semana anterior |
| Este mês | dia 1 até hoje | mesmo intervalo de dias do mês anterior (ex.: 01–09/11 contra 01–09/12) |
| Mês anterior | mês fechado | mês fechado anterior |
| Últimos 30 / 90 dias | 30 / 90 dias até hoje | 30 / 90 dias imediatamente anteriores |
| Este ano | 1º de janeiro até hoje | mesmo intervalo do ano anterior |
| Personalizado | datas informadas (invertidas são corrigidas; máximo de 3 anos) | mesma duração, imediatamente antes |

**Variação (Δ%)** = (atual − anterior) ÷ anterior × 100. Quando o anterior é zero, o painel mostra "sem base" em vez de um percentual infinito. Indicadores em percentual (ocupação, taxas) mostram a diferença em **pontos percentuais (p.p.)**. Em "cancelamentos e faltas", subir é vermelho.

**Agrupamento dos gráficos:** por dia (até 31 dias), por semana iniciando na segunda (até 182 dias) ou por mês.

---

## Financeiro

| Indicador | Objetivo | Fonte | Fórmula | Limitações |
|---|---|---|---|---|
| **Faturamento (competência)** | Quanto foi vendido no período | `agendamentos`, `pacotes_clientes`, `hospedagens` | Σ `valor` dos atendimentos ativos com `data` no período + Σ `valor` dos ciclos de pacote com `data_inicio` no período e status ≠ Cancelado + Σ `total` das hospedagens com `entrada` no período e status ≠ Cancelado | Valor do atendimento é o informado no cadastro; descontos manuais aparecem já descontados |
| **Recebido** | Dinheiro que entrou | `pagamentos`, `pacotes_clientes`, `hospedagens` | Σ `pagamentos.valor` com `data_pagamento` no período + Σ pacotes pagos com `data_pagamento` no período + Σ hospedagens pagas com `data_pagamento` no período | Pagamentos registrados pelo formulário do agendamento usam a data do atendimento (inconsistência I3) |
| **A receber do período** | O que foi vendido no período e ainda não foi pago | mesmas | Atendimentos ativos com `pago = falso` e `valor > 0` + pacotes não pagos (status ≠ Cancelado) com início no período + hospedagens não pagas com entrada no período. Calculado **item a item** | Não é "faturamento − recebido". O Financeiro faz essa subtração; ver I1 |
| **Ticket médio** | Valor médio cobrado por atendimento | `agendamentos` | Σ `valor` dos atendimentos ativos ÷ nº de atendimentos ativos com `valor > 0` | Exclui atendimentos 100% cobertos por pacote (valor zero), que distorceriam a média para baixo |
| **Origem do faturamento** | Peso de avulsos, pacotes e hotel | mesmas | As três parcelas do faturamento, separadas. "Atendimentos avulsos e extras" inclui os extras cobrados em atendimentos de pacote | — |
| **Via pacote / Avulsos** | Volume por modalidade | `usos_pacote` | Atendimentos ativos com registro em `usos_pacote` / demais | — |
| **Formas de pagamento** | Distribuição do recebido | mesmas do Recebido | Recebido agrupado por `forma_pagamento`; percentual sobre o total recebido | Forma vazia aparece como "Não informado" |
| **Crescimento mensal** | Tendência | mesmas do Faturamento | Faturamento por mês (últimos 6 meses). Variação contra o mês anterior | O mês corrente é parcial e **não** recebe variação, para não comparar mês incompleto com mês fechado |
| **Composição por origem** | Conferência | mesmas | Faturamento, recebido e a receber por origem, com variação do faturamento | Recebido pode incluir pagamento de itens de outros períodos |

**Conferência:** com a mesma janela de datas, "Faturamento" do Dashboard é igual a "Previsto" do Financeiro quando não há pacote pago no período com início fora dele. O Financeiro também lista esses pacotes no previsto (ver I1).

## Atendimentos

| Indicador | Fórmula | Observações |
|---|---|---|
| **Atendimentos ativos** | Contagem de atendimentos ativos no período | Inclui os futuros dentro do período |
| **Realizados** | Ativos com status Pronto ou Entregue | Na base real, a equipe usa "Entregue" na quase totalidade dos casos |
| **Ainda por vir** | Ativos com data posterior a hoje | Só aparece com período personalizado que inclua datas futuras |
| **Cancelamentos e faltas** | (Cancelados + Faltou) ÷ atendimentos não excluídos | Excluídos ficam fora do numerador e do denominador |
| **Ocupação da agenda** | Minutos ocupados ÷ minutos disponíveis | Disponível = horário de funcionamento do dia da semana − pausa − bloqueios do dia. Ocupado = **união** dos intervalos dos atendimentos ativos (sobreposições não contam duas vezes), recortada pelo disponível. **Limitação:** usa a grade de horários **atual**; se o horário mudou no passado, a ocupação histórica é aproximada |
| **Média por dia aberto** | Ativos ÷ dias com horário de funcionamento ativo no período | — |
| **Pets atendidos** | Pets distintos com atendimento ativo | — |
| **Evolução** | Ativos e cancelados+faltas por dia/semana/mês (barras empilhadas) | — |
| **Por status** | Contagem por status (não excluídos) + excluídos à parte | — |
| **Mapa de calor** | Atendimentos ativos por dia da semana × hora de início | A intensidade é relativa ao maior valor do período |
| **Serviços** | Por nome do serviço (todos os portes juntos): quantidade, quantos foram cobertos por pacote e receita rateada | A receita do atendimento é dividida entre os serviços **cobrados** na proporção do preço de cada item. O serviço coberto pelo pacote conta na quantidade, mas não recebe receita (ela entrou na venda). A soma da receita dos serviços é igual ao faturamento de atendimentos |

## Clientes

| Indicador | Fórmula | Observações |
|---|---|---|
| **Clientes atendidos** | Tutores distintos com atendimento ativo no período | — |
| **Novos clientes** | Atendidos cujo **primeiro** atendimento ativo da história está no período | — |
| **Recorrentes** | Atendidos − novos | — |
| **Taxa de retorno** | % dos tutores atendidos no período anterior que voltaram no período atual | Períodos curtos (Hoje) tendem a mostrar taxas baixas |
| **Base ativa** | Tutores com `ativo = verdadeiro` | — |
| **Intervalo entre visitas** | Para cada pet, dias entre visitas consecutivas (datas distintas) nos últimos 12 meses. Mostra mediana e média de todos os intervalos | Independe do filtro de período |
| **Tempo sem visita** | Tutores ativos **sem agendamento futuro**, pela data do último atendimento ativo: 30–59, 60–89 e 90+ dias; "nunca atendidos" = sem nenhum atendimento ativo | Situação de hoje, independe do filtro |
| **Clientes que mais faturaram** | Σ atendimentos + pacotes vendidos + hospedagens do tutor no período (mesmas regras do faturamento) | Top 10 |
| **Para reativar** | Tutores ativos com última visita há 60+ dias e sem agendamento futuro, ordenados do mais recente ao mais antigo | Os mais recentes tendem a ser os mais fáceis de recuperar. Link para a ficha, o WhatsApp e um novo agendamento |

## Pacotes

| Indicador | Fórmula | Observações |
|---|---|---|
| **Pacotes vendidos** | Ciclos com `data_inicio` no período e status ≠ Cancelado. Novos = sem `ciclo_anterior_id`; renovações = com `ciclo_anterior_id` | Renovação antecipada começa no dia seguinte ao fim do ciclo atual, então pode cair no período seguinte |
| **Receita de pacotes** | Σ valor dos vendidos | É a mesma parcela "Pacotes" do faturamento |
| **Taxa de renovação** | Aprovadas ÷ (aprovadas + recusadas), pelas decisões registradas em `renovacoes_pacote` no período (`decidida_em`) | Pendências ainda não decididas não entram |
| **Renovações pendentes** | Ciclos ativos vencidos sem próximo ciclo | Mesmo critério da tela Renovações e do contador do menu |
| **Pacotes ativos** | Status Ativo, sem `encerrado_em`, vigentes hoje (`data_inicio` ≤ hoje ≤ `data_fim`); "a iniciar" = ativos com início futuro | Situação de hoje |
| **Créditos disponíveis** | Σ `saldo_utilizavel` dos ciclos vigentes (o mesmo cálculo da tela de pacotes) | — |
| **Uso dos créditos** | Créditos consumidos ÷ créditos contratados nos ciclos vigentes | — |
| **Vencem em 7 dias** | Ciclos vigentes com `data_fim` entre hoje e hoje + 7 | — |
| **Pagamento pendente** | Ciclos com status ≠ Cancelado e `pago = falso` (inclui encerrados) | Situação de hoje |
| **Ciclos encerrados** | Ciclos com `encerrado_em` no período | Registros antigos sem `encerrado_em` não aparecem |
| **Créditos expirados** | Σ `creditos_expirados` das decisões de renovação do período | — |
| **Participação no faturamento** | Receita de pacotes ÷ faturamento total | — |
| **Por modelo** | Vendidos e receita por modelo de pacote | — |

## Central de oportunidades e alertas (Visão geral)

Situação de **hoje**, exceto a queda de volume, que segue o período. Cada alerta leva à tela onde se age.

| Alerta | Regra | Destino |
|---|---|---|
| Clientes sem visita há 60+ dias | Tutores ativos, última visita há 60+ dias, sem agendamento futuro. Mostra os 6 mais recentes com WhatsApp | Ficha do cliente / Clientes |
| Pacotes vencendo em 7 dias | Ciclos vigentes que vencem em até 7 dias, com créditos restantes | Pacotes › Vencendo |
| Renovações aguardando decisão | Mesmo critério de "Renovações pendentes" | Renovações |
| Atendimentos passados sem pagamento | Ativos, `valor > 0`, não pagos, com data anterior a hoje (qualquer data) | Financeiro com o intervalo correspondente |
| Pacotes com pagamento pendente | Mesmo critério do indicador | Pacotes › Pagamento pendente |
| Dias com agenda abaixo de 30% | Próximos 7 dias com horário aberto e ocupação < 30% | Agenda do dia |
| Queda de volume | Atendimentos ativos ≥ 15% abaixo do período anterior, com pelo menos 5 no período anterior | Agenda |
| Horários de maior procura | Os 3 pares dia × hora com mais atendimentos nos últimos 90 dias (mínimo de 3 atendimentos) | — |

Nenhum alerta é previsão: todos são contagens dos registros existentes.

## Desempenho e segurança

- Cada aba calcula apenas os próprios dados.
- Totais por `SUM`/`COUNT` com `GROUP BY` no banco. Listas usam carregamento antecipado (`joinedload`/`selectinload`), sem consultas N+1.
- Na base demo (≈ 660 agendamentos em 12 meses), cada aba responde em 10–100 ms.
- Acesso: `login_required` + `admin_required` (403 para outros papéis). Hoje todos os usuários são administradores (ver I4).
- Nenhuma função grava no banco (testado em `test_dashboard_nao_altera_o_banco`).
