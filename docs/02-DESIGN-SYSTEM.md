# PetAgenda Pro — Design System

Fonte única: `app/static/css/style.css` (tokens e componentes) e `app/templates/components/ui.html` (macros Jinja). Comportamentos globais ficam em `app/static/js/app.js`; gráficos, em `app/static/js/charts.js`.

## 1. Princípios

1. **Tablet primeiro.** A equipe opera de pé, com uma mão, entre um banho e outro. Toda ação frequente tem alvo de toque de 44px ou mais e não depende de passar o mouse.
2. **Uma decisão por tela.** A tela mostra o que fazer agora (próximo atendimento, o que cobrar, o que vence). Detalhes ficam a um toque.
3. **Status nunca só por cor.** Pílulas têm ponto + texto. Alertas têm ícone + título. Variações têm seta + sinal.
4. **Sóbrio.** Superfícies brancas, neutros levemente esverdeados, uma cor de marca e um acento quente pontual. Sem gradientes decorativos.
5. **Confirmar o que não se desfaz.** Cancelar, faltar, excluir e estornar abrem um modal com texto claro. Envios são protegidos contra toque duplo.

## 2. Tokens

| Grupo | Tokens | Uso |
|---|---|---|
| Marca | `--brand-50` … `--brand-900` (verde-pinho, base `#0B8E6B`) | Ações primárias, item ativo da navegação, série 1 dos gráficos, rampa do mapa de calor |
| Acento | `--accent-500 #C2561C`, `--accent-50` | Linha "agora" da agenda, série 2 dos gráficos. Nunca como status |
| Tinta | `--ink-900/800/700/500/400` | Texto principal → secundário → desabilitado |
| Superfícies | `--bg`, `--surface`, `--surface-2`, `--surface-sunken`, `--line`, `--line-strong` | Fundo da página, cartões, áreas rebaixadas, divisórias |
| Status | `--ok-*`, `--warn-*`, `--danger-*`, `--info-*`, `--violet-*`, `--neutral-*` (tons 50/500/700) | Exclusivos de estado (pago, a receber, cancelado…) |
| Gráficos | `--chart-1`, `--chart-2`, `--chart-grid`, `--chart-axis` | Séries e eixos |
| Tipografia | `--font-sans` (Plus Jakarta Sans), `--text-xs` 12px … `--text-2xl` 28px | Corpo em `--text-base` (15px) |
| Espaço | `--space-1` 4px … `--space-8` 32px | Escala de 4px |
| Raio | `--radius-sm` 8, `--radius` 12, `--radius-lg` 16, `--radius-pill` | Campos e botões 12, cartões 16 |
| Sombra | `--shadow-1`, `--shadow-2`, `--shadow-pop` | Cartão em repouso, cartão elevado, menus e dicas |
| Toque | `--tap` 44px, `--tap-lg` 52px | Altura mínima de botões, campos e chips (chips: 40px, sempre com espaçamento) |

As cores de gráfico foram validadas para daltonismo (ΔE ≥ 10 entre as séries 1 e 2 nas simulações de protanopia, deuteranopia e tritanopia) e contraste ≥ 3:1 sobre o branco.

## 3. Layout e navegação

| Largura | Navegação | Observação |
|---|---|---|
| < 768px (celular) | Barra superior + **barra inferior** (Hoje, Agenda, + Agendar, Clientes, Mais). "Mais" abre uma folha com os demais módulos | Rolagem horizontal zero em 390px |
| 768–1279px (tablet) | **Trilho lateral** de 88px com ícone + rótulo | Todos os módulos visíveis, inclusive Financeiro e Hotelzinho |
| ≥ 1280px | **Barra lateral** completa de 248px, agrupada em Operação, Gestão e Ajustes | — |

A barra superior mostra o título da página (`{% block topbar_title %}`), "Ocultar valores", "Novo agendamento" (a partir de 768px) e o menu do usuário. O módulo Dashboard aparece apenas para administradores.

Grades: `.kpi-grid` (2 colunas; 4 a partir de 1024px; `.kpi-3` para 3), `.dash-grid.cols-2` e `.dash-grid.cols-3-1` (empilham abaixo de 1024px).

## 4. Componentes

### Macros (`components/ui.html`)

| Macro | O que faz |
|---|---|
| `status_pill(status, excluido)` | Pílula de status do atendimento com ponto colorido + texto |
| `payment_pill(item)` | Pago / A receber / Pacote / Pago (extra) |
| `package_state_pill(pc)`, `package_pay_pill(pc)` | Situação do ciclo e situação financeira, separadas |
| `validity(data_fim, encerrado)` | "Vence em N dias" / "Venceu há N dias", com cor por urgência |
| `credit_dots(total, usados, expirado)` | Créditos do pacote como pontos (usado, livre, expirado) |
| `empty_state(icon, title, text, action_url, action_label)` | Estado vazio com ação sugerida |
| `pet_avatar(pet)` | Avatar com iniciais |
| `advance_button(ag)` | Avança o atendimento para o próximo status com um toque |
| `appointment_card(ag)` | Cartão de atendimento da agenda e da tela Hoje |
| `kpi(label, value, foot, href, icon, attention)` | Indicador; `attention` destaca em âmbar |

### Classes principais

- **Botões:** `.btn-primary`, `.btn-light`, `.btn-dark`, `.btn-outline-danger`, `.btn-sm`. Altura mínima de 44px; `.is-loading` mostra o indicador de envio.
- **Chips e segmentados:** `.chip` (filtro, `.active`), `.chip-row` (rola na horizontal, sem barra), `.segmented` (abas curtas).
- **Pílulas:** `.pill.status` + classe vinda do filtro `status_class` (`st-agendado`, `st-confirmado`, `st-em-atendimento`, `st-pronto`, `st-entregue`, `st-cancelado`, `st-faltou`, `st-excluido`).
- **Listas:** `.data-list` / `.data-row` (linha tocável que substitui tabelas no celular), `.client-row`, `.pkg-card`, `.pet-card`.
- **Fichas:** `.facts` / `.fact` (rótulo + valor), `.kv` (definição em duas colunas).
- **Formulários:** `.form-section` numerada, `.form-actions` fixa no rodapé, `.slot-grid` / `.slot-btn` (horários em botões), `.service-picker` (serviços em cartões).
- **Agenda:** `.week-strip`, `.appt`, `.slot-free` (horário livre, leva ao formulário já preenchido), `.slot-block`, `.now-line`, `.status-steps`.
- **Painel gerencial:** `.dash-toolbar`, `.dash-tabs`, `.chart`, `.chart-legend`, `.chart-tip`, `.hbar-list`, `.heatmap`, `.alert-item`, `.mini-table`, `.delta-up/down/flat`.

## 5. Comportamentos globais (`app.js`)

| Atributo / classe | Efeito |
|---|---|
| `form[data-confirm="Texto"]` | Abre o modal `#confirmModal` antes de enviar. Opcionais: `data-confirm-title`, `data-confirm-ok`, `data-confirm-variant="danger"` |
| Qualquer `form[method=post]` | Proteção contra toque duplo: o botão é desabilitado e mostra carregamento |
| `[data-autosubmit]` | Envia o formulário ao mudar o valor (filtros) |
| `.date-picker` | Abre o seletor nativo de data ao tocar no campo |
| `.toast[data-autohide]` | Mensagens de sucesso somem sozinhas; erros permanecem |
| `.sensitive-value` | Escondido quando "Ocultar valores" está ativo (preferência salva no navegador) |

## 6. Gráficos (`charts.js`)

```html
<div class="chart" data-chart="meuGrafico" aria-label="Descrição"></div>
<script type="application/json" id="meuGrafico">{"tipo": "linha", "moeda": true, "rotulos": [...], "series": [{"nome": "...", "cor": "var(--chart-1)", "valores": [...]}]}</script>
```

- Tipos: `linha` (2px, cruzamento + pontos ao tocar) e `barras` (opcionalmente `empilhado`, topo arredondado de 4px, separação de 2px entre segmentos).
- Um único eixo Y com passos redondos; rótulos do eixo X espaçados para não colidir.
- Legenda automática a partir de 2 séries; dica ao tocar/passar o mouse; "Ver tabela" com os mesmos dados.
- Valores monetários respeitam "Ocultar valores".
- Mapa de calor em HTML (`.heatmap[data-heatmap]`), rampa de um só tom (`l1` claro → `l5` escuro), número em cada célula e dica por toque.
- Regra: nunca dois eixos Y; série 3+ deve virar tabela ou gráfico separado.

## 7. Acessibilidade

- Foco visível em todos os controles (`outline` de 3px da marca).
- Abas e navegação com `aria-current`; gráficos com `role="img"` e `aria-label`; tabela equivalente para leitores de tela.
- Contraste de texto ≥ 4,5:1 (texto secundário `--ink-500` sobre branco: 5,5:1).
- Nenhuma função depende só de passar o mouse.

## 8. Como criar uma tela nova

1. Estenda `base.html`, defina `title` e `topbar_title`.
2. Comece com `.page-head` (título + `.lead-text` + `.page-actions`).
3. Use `kpi` para números-chave (no máximo 4 por linha), `.panel` para blocos e `.data-list` para listas.
4. Ações destrutivas: `form` POST com `data-confirm` e `data-confirm-variant="danger"`.
5. Valide em 390, 768 e 1024px: sem rolagem horizontal, alvos ≥ 44px.
