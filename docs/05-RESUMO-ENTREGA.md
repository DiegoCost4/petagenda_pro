# PetAgenda Pro — Resumo da entrega: redesign e Dashboard gerencial

Branch `redesign/saas-dashboard`, **não publicada**. Documentos:

| # | Documento | Conteúdo |
|---|---|---|
| 1 | `01-DIAGNOSTICO.md` | Arquitetura, regras preservadas, problemas de UX, inconsistências, plano |
| 2 | `02-DESIGN-SYSTEM.md` | Tokens, componentes, navegação, gráficos, acessibilidade |
| 3 | `03-INDICADORES.md` | Definição, fonte, fórmula e limitação de cada indicador |
| 4 | `04-DEPLOY-ROLLBACK.md` | Publicação, verificação e reversão |
| — | `evidencias/antes/`, `evidencias/depois/` | Capturas de tela com base demo sintética |

## 1. Melhorias entregues

### Navegação tablet-first
- O menu superior que cortava módulos no tablet foi substituído por três layouts: barra lateral (≥ 1280px), trilho com ícones e rótulos (768–1279px) e barra inferior com botão central "Agendar" (celular).
- Financeiro e Hotelzinho agora ficam visíveis no tablet.
- Contador de renovações pendentes no próprio menu.

### Hoje (tela inicial)
- Hierarquia clara: em atendimento, a seguir, concluídos, a receber hoje e horários livres.
- Central "Precisa de atenção" com links diretos para pacotes vencendo, pagamentos pendentes e cobranças dos últimos 30 dias.

### Agenda
- Linha do tempo do dia com os **horários livres** visíveis. Tocar em um horário livre abre o agendamento já com data e hora.
- Faixa da semana com a contagem por dia e filtros por status com contadores.
- Status avança com **um toque** no próprio cartão. Antes eram três toques e uma troca de tela.
- Atendimento: etapas de status em botões, pagamento com escolha da forma por toque, WhatsApp e ações destrutivas com confirmação.
- Formulário em 4 seções:
  - busca de tutor também pelo nome do pet;
  - serviços em cartões;
  - horários disponíveis em botões;
  - barra de salvar fixa.

### Clientes, Pets, Pacotes e Financeiro
- **Clientes**: busca pelo nome do pet, pets, última e próxima visita e pacotes ativos em cada linha.
- **Pacotes**:
  - cartões com créditos em pontos, validade e situação de pagamento separada da situação do ciclo;
  - filtros "Vencendo em 7 dias" e "Pagamento pendente".
- **Financeiro**:
  - períodos rápidos;
  - recebimento rápido com escolha da forma de pagamento (corrige U7: antes era sempre Pix);
  - abas de atendimentos, pacotes e hotel;
  - distribuição por forma.

### Dashboard gerencial (novo, `/dashboard/`, só administradores)
- **Filtro global**: Hoje, Esta semana, Este mês, Mês anterior, 30 e 90 dias, Este ano, Personalizado. Cada período é comparado automaticamente ao período anterior equivalente.
- **Visão geral**:
  - faturamento, recebido, a receber, ticket médio, atendimentos, ocupação, clientes, cancelamentos;
  - gráfico de faturamento × recebido;
  - origem da receita;
  - serviços;
  - **central de oportunidades e alertas** com links e WhatsApp.
- **Financeiro**: competência × caixa, formas de pagamento, composição por origem, crescimento mensal.
- **Atendimentos**: evolução, status, ocupação real pela grade de horários, mapa de calor dia × hora e serviços com receita rateada.
- **Clientes**: novos, recorrentes, taxa de retorno, intervalo entre visitas, tempo sem visita, os 10 que mais faturaram e lista "para reativar".
- **Pacotes**: vendas novas × renovações, taxa de renovação, créditos disponíveis e uso, vencimentos, pagamentos pendentes, vendas por modelo.
- Receita de pacote **nunca é contada duas vezes**. **Não há lucro nem margem**, porque o sistema não registra custos.

### Qualidade transversal
- Modal de confirmação próprio, no lugar do `confirm()` nativo.
- Proteção contra toque duplo em todos os envios.
- Mensagens de sucesso que somem sozinhas.
- Consultas N+1 eliminadas nas listas (carregamento antecipado e agregações).
- Corrigida a rolagem horizontal de 39px que existia em **todas** as telas no celular.

## 2. Antes × depois

Capturas em `docs/evidencias/antes/` e `docs/evidencias/depois/`, com os mesmos nomes de arquivo por tela e resolução.

| Aspecto | Antes | Depois |
|---|---|---|
| Tablet em retrato (768px) | Menu cortado; Financeiro e Hotel escondidos | Trilho lateral com todos os módulos |
| Celular (390px) | 39px de rolagem horizontal em todas as telas | 0px em todas as 17 telas |
| Mudar status do atendimento | Abrir → select → salvar | 1 toque no cartão |
| Escolher horário | `<select>` | Botões com os horários livres; horários livres também na agenda |
| Escolher tutor | `<select>` com 70+ nomes | Busca por nome, telefone ou pet |
| Receber pelo Financeiro | Sempre registrado como Pix | Forma escolhida na hora |
| Indicadores gerenciais | 8 números no Início | Dashboard com 5 abas, comparação e alertas |
| Tipografia e estilo | Duas famílias, raios de 8 a 28px, gradientes | Uma família, escala de tokens, sem gradientes |

## 3. Testes e validação

| Verificação | Resultado |
|---|---|
| Testes automatizados | **52 de 52 OK**: 39 existentes, mantidos sem alteração de expectativa, e 13 novos do Dashboard |
| Varredura visual | 17 telas × 6 resoluções (768×1024, 1024×768, 800×1280, 1280×800, 1366×768, 390×844) = **102 capturas**: todas HTTP 200, rolagem horizontal 0, nenhum erro de console. Relatório em `evidencias/depois/relatorio-varredura.json` |
| Servidor | Nenhum erro (traceback) durante a varredura |
| Conferência numérica | Faturamento, recebido e a receber do Dashboard iguais ao Financeiro no mesmo período, na base demo |
| Desempenho | 10–100 ms por aba do Dashboard na base demo |

Os 13 testes novos cobrem:
- dupla contagem de pacotes;
- competência × recebido;
- cancelados, faltas e excluídos;
- ocupação com sobreposição e bloqueio;
- mapa de calor;
- clientes novos e sem visita;
- presets e período anterior;
- datas inválidas;
- acesso negado a não administradores;
- todas as abas × todos os períodos;
- ausência de escrita no banco.

Ajuste feito em testes existentes: nenhum. Dois testes exigiram adaptar o **HTML**, não o teste:
- a pílula de pagamento extra passou a dizer "Pago (extra)";
- os dados de busca de tutor foram para um bloco JSON, mantendo a `<option ... selected>` esperada.

## 4. Mudanças de comportamento de interface (sem mudança de regra de negócio)

| Mudança | Motivo | Como desfazer |
|---|---|---|
| A lista de Clientes abre filtrada em **Ativos** (antes mostrava todos) | Foco na base em uso | Filtro "Todos" ao lado da busca; o padrão está em `tutores.index` (`mostrar`) |
| O botão "Cancelar pacote" saiu da lista de pacotes e ficou só no detalhe do pacote | Evitar toque acidental numa ação destrutiva em lista | Recolocar o formulário em `pacotes/index.html` |
| O alerta de aniversário aparece só na tela Hoje | Reduzir ruído nas demais telas | `base.html` |

## 5. Inconsistências que aguardam sua aprovação

Encontradas no diagnóstico e **não alteradas**, conforme combinado. Para cada uma, aprove a correção proposta ou mantenha como está.

| # | Inconsistência | Proposta |
|---|---|---|
| I1 | O "Pendente" do Financeiro é previsto − recebido: mistura bases e pode ficar negativo. O Financeiro também soma ao "previsto" pacotes pagos no período mas iniciados antes | Calcular item a item, como o Dashboard já faz ("A receber do período") |
| I2 | `financeiro.pagar` aceita atendimento excluído ou cancelado se chamado diretamente | Recusar no servidor |
| I3 | O pagamento registrado pelo formulário do agendamento usa a data do atendimento como data do recebimento, o que afeta o "Recebido" por período | Usar a data do dia (ou perguntar) |
| I4 | Todo usuário é administrador; não há papel "operador" | Criar o papel sem acesso a Financeiro e Dashboard |
| I5 | Formulários sem proteção CSRF | Ativar `CSRFProtect` (Flask-WTF) |
| I6 | O `next` do login aceita URL externa (redirecionamento aberto) | Aceitar só caminhos internos |
| I7 | Horários de check-in, check-out e exclusão exibidos em UTC | Converter para o fuso local |

I2, I5 e I6 são de segurança e de baixo risco de corrigir; recomendo começar por elas.

## 6. Limitações

- **Ocupação** usa a grade de horários atual. Se o horário de funcionamento mudou no passado, a ocupação histórica é aproximada (não há histórico da grade).
- **Recebido** depende das datas de pagamento registradas; enquanto I3 existir, parte dos recebimentos fica datada no dia do atendimento.
- **Ciclos encerrados** dependem de `encerrado_em`; registros antigos sem essa data não aparecem na contagem do período.
- **Serviços** agrupam todos os portes pelo nome; a receita por serviço é um rateio proporcional ao preço, não um valor registrado item a item.
- **Lucro e margem** não existem por falta de custos e despesas no sistema.
- O Dashboard não exporta dados (CSV/PDF); a impressão do navegador funciona e oculta menus e filtros.

## 7. Recomendações (fundamentadas nos dados disponíveis)

1. **Aprovar I2, I5 e I6** (segurança) e **I3** (melhora a confiabilidade do "Recebido").
2. **Criar o papel operador (I4)** antes de ampliar a equipe com acesso ao sistema; o Dashboard já está preparado (403 para outros papéis).
3. **Registrar custos básicos** (produtos, comissão) se quiser acompanhar margem no futuro; até lá o painel continua sem esse indicador.
4. **Revisar a central de alertas no início do dia**: cobranças pendentes, pacotes vencendo e clientes sem visita são contagens diretas dos registros, sem estimativa, e cada alerta leva à tela onde se age.
5. **Guardar o histórico da grade de horários**, caso a ocupação histórica precise ser exata.

## 8. Próximo passo

Revisar a branch e, se aprovada, seguir `04-DEPLOY-ROLLBACK.md`. **O merge em `main` publica em produção automaticamente.**
