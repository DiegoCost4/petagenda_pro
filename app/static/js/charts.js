/* PetAgenda — gráficos leves em SVG (sem dependências).
 *
 * Uso: <div class="chart" data-chart="ID_DO_JSON"></div>
 *      <script type="application/json" id="ID_DO_JSON">{...}</script>
 * Formato: { tipo: "linha"|"barras", empilhado, moeda, rotulos: [...],
 *            series: [{ nome, cor, valores: [...] }] }
 * Cada gráfico ganha legenda (2+ séries), dica ao toque/passar o mouse e
 * uma tabela equivalente ("Ver tabela") para leitura sem cor.
 */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
  const num = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });

  function fmt(v, moeda) { return moeda ? brl.format(v) : num.format(v); }
  function fmtEixo(v, moeda) {
    if (!moeda) return num.format(v);
    if (Math.abs(v) >= 1000) return "R$ " + num.format(v / 1000) + " mil";
    return "R$ " + num.format(v);
  }
  function el(tag, attrs, parent) {
    const node = document.createElementNS(NS, tag);
    for (const k in attrs) node.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(node);
    return node;
  }
  /* Passo "redondo" (1, 2, 2,5 ou 5 × 10^n) para 4 divisões no eixo. */
  function niceStep(v, ticks) {
    if (v <= 0) return 1;
    const raw = v / ticks;
    const exp = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / exp;
    const nf = f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10;
    return Math.max(nf * exp, 1);
  }
  /* Barra com topo arredondado (4px) e base reta, ancorada na linha de base. */
  function barPath(x, y, w, h, r) {
    r = Math.min(r, w / 2, h);
    if (h <= 0) return "";
    return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
  }

  function legenda(box, series) {
    if (series.length < 2) return;
    const lg = document.createElement("div");
    lg.className = "chart-legend";
    series.forEach((s) => {
      const k = document.createElement("span");
      k.className = "key";
      k.innerHTML = `<span class="swatch ${s._box ? "box" : ""}" style="background:${s.cor}"></span>`;
      k.appendChild(document.createTextNode(s.nome));
      lg.appendChild(k);
    });
    box.parentNode.insertBefore(lg, box);
  }

  function tabela(box, cfg) {
    const det = document.createElement("details");
    det.className = "chart-table-toggle";
    const sum = document.createElement("summary");
    sum.textContent = "Ver tabela";
    det.appendChild(sum);
    const wrap = document.createElement("div");
    wrap.className = "grid-scroll";
    const t = document.createElement("table");
    t.className = "mini-table";
    let html = "<thead><tr><th>Período</th>" + cfg.series.map((s) => `<th class="num">${s.nome}</th>`).join("") + "</tr></thead><tbody>";
    cfg.rotulos.forEach((r, i) => {
      html += `<tr><td>${r}</td>` + cfg.series.map((s) => `<td class="num"><span class="${cfg.moeda ? "sensitive-value" : ""}">${fmt(s.valores[i] || 0, cfg.moeda)}</span></td>`).join("") + "</tr>";
    });
    t.innerHTML = html + "</tbody>";
    wrap.appendChild(t);
    det.appendChild(wrap);
    box.parentNode.insertBefore(det, box.nextSibling);
  }

  function dica(box) {
    let tip = box.querySelector(".chart-tip");
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "chart-tip";
      tip.hidden = true;
      tip.setAttribute("role", "status");
      box.appendChild(tip);
    }
    return tip;
  }
  function mostrarDica(tip, x, y, titulo, linhas, moeda, largura) {
    tip.innerHTML = `<div class="tip-title">${titulo}</div>` + linhas.map((l) =>
      `<div class="tip-row"><span class="tip-key" style="background:${l.cor}"></span><span>${l.nome}</span><strong class="ms-auto ${moeda ? "sensitive-value" : ""}">${fmt(l.valor, moeda)}</strong></div>`
    ).join("");
    tip.hidden = false;
    const half = (tip.offsetWidth || 160) / 2;
    tip.style.left = Math.max(half, Math.min(largura - half, x)) + "px";
    tip.style.top = Math.max(y, 0) + "px";
  }

  function render(box, cfg) {
    const svgOld = box.querySelector("svg");
    if (svgOld) svgOld.remove();
    const W = Math.max(box.clientWidth, 280);
    const H = W < 520 ? 200 : 240;
    const m = { t: 12, r: 8, b: 28, l: cfg.moeda ? 64 : 36 };
    const pw = W - m.l - m.r, ph = H - m.t - m.b;
    const n = cfg.rotulos.length;
    const empilhado = cfg.tipo === "barras" && cfg.empilhado;
    let max = 0;
    for (let i = 0; i < n; i++) {
      if (empilhado) max = Math.max(max, cfg.series.reduce((a, s) => a + (s.valores[i] || 0), 0));
      else cfg.series.forEach((s) => { max = Math.max(max, s.valores[i] || 0); });
    }
    const step = niceStep(max, 4);
    const ticks = Math.max(1, Math.ceil(max / step));
    const yMax = step * ticks;
    const y = (v) => m.t + ph - (v / yMax) * ph;

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img",
      "aria-label": box.getAttribute("aria-label") || "Gráfico" });
    const grid = el("g", { class: "grid" }, svg);
    for (let i = 0; i <= ticks; i++) {
      const v = step * i;
      el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }, grid);
      const t = el("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" }, svg);
      if (cfg.moeda && i > 0) t.setAttribute("data-sensitive", "");
      t.textContent = fmtEixo(v, cfg.moeda);
    }
    const band = pw / Math.max(n, 1);
    const xc = (i) => m.l + band * i + band / 2;
    const maxLabels = Math.max(2, Math.floor(pw / 64));
    const passo = Math.ceil(n / maxLabels);
    cfg.rotulos.forEach((r, i) => {
      if (i % passo !== 0) return;
      const t = el("text", { x: xc(i), y: H - 8, "text-anchor": "middle" }, svg);
      t.textContent = r;
    });
    el("line", { class: "axis", x1: m.l, x2: W - m.r, y1: y(0), y2: y(0), stroke: "var(--chart-axis)" }, svg);

    const marks = el("g", {}, svg);
    const hover = el("g", { "pointer-events": "none" }, svg);
    if (cfg.tipo === "barras") {
      const bw = Math.max(4, Math.min(28, band * 0.62));
      for (let i = 0; i < n; i++) {
        let base = 0;
        const visiveis = cfg.series.filter((s) => (s.valores[i] || 0) > 0);
        cfg.series.forEach((s) => {
          const v = s.valores[i] || 0;
          if (v <= 0) return;
          const topo = visiveis[visiveis.length - 1] === s;
          const y0 = y(base + v), h = y(base) - y(base + v);
          const x = xc(i) - bw / 2;
          if (topo) el("path", { d: barPath(x, y0, bw, h, 4), fill: s.cor }, marks);
          else el("rect", { x, y: y0, width: bw, height: Math.max(h, 0), fill: s.cor }, marks);
          if (base > 0) el("line", { x1: x, x2: x + bw, y1: y(base), y2: y(base), stroke: "var(--surface)", "stroke-width": 2 }, marks);
          base += v;
        });
      }
    } else {
      cfg.series.forEach((s) => {
        const d = s.valores.map((v, i) => `${i ? "L" : "M"}${xc(i)},${y(v || 0)}`).join("");
        el("path", { d, fill: "none", stroke: s.cor, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, marks);
        if (n === 1) el("circle", { cx: xc(0), cy: y(s.valores[0] || 0), r: 4, fill: s.cor }, marks);
      });
    }

    const hit = el("rect", { x: m.l, y: m.t, width: pw, height: ph, fill: "transparent" }, svg);
    box.insertBefore(svg, box.firstChild);
    const tip = dica(box);
    let atual = -1;
    function mover(ev) {
      const rect = svg.getBoundingClientRect();
      const px = (ev.clientX - rect.left) * (W / rect.width);
      const i = Math.max(0, Math.min(n - 1, Math.floor((px - m.l) / band)));
      if (i === atual) return;
      atual = i;
      hover.innerHTML = "";
      if (cfg.tipo === "barras") {
        el("rect", { x: m.l + band * i, y: m.t, width: band, height: ph, fill: "var(--ink-900)", opacity: 0.05 }, hover);
      } else {
        el("line", { x1: xc(i), x2: xc(i), y1: m.t, y2: m.t + ph, stroke: "var(--chart-axis)", "stroke-dasharray": "3 3" }, hover);
        cfg.series.forEach((s) => el("circle", { cx: xc(i), cy: y(s.valores[i] || 0), r: 4.5, fill: s.cor, stroke: "var(--surface)", "stroke-width": 2 }, hover));
      }
      const linhas = cfg.series.map((s) => ({ nome: s.nome, cor: s.cor, valor: s.valores[i] || 0 }));
      if (empilhado && linhas.length > 1) linhas.push({ nome: "Total", cor: "transparent", valor: linhas.reduce((a, l) => a + l.valor, 0) });
      const topoY = cfg.tipo === "barras"
        ? y(empilhado ? linhas[linhas.length - 1].valor : Math.max(...linhas.map((l) => l.valor)))
        : y(Math.max(...linhas.map((l) => l.valor)));
      const scale = rect.width / W;
      mostrarDica(tip, xc(i) * scale, topoY * scale, cfg.rotulos[i], linhas, cfg.moeda, rect.width);
    }
    function sair() { atual = -1; hover.innerHTML = ""; tip.hidden = true; }
    hit.addEventListener("pointermove", mover);
    hit.addEventListener("pointerdown", mover);
    hit.addEventListener("pointerleave", sair);
  }

  function iniciar(box) {
    const fonte = document.getElementById(box.dataset.chart);
    if (!fonte) return;
    let cfg;
    try { cfg = JSON.parse(fonte.textContent); } catch (e) { return; }
    if (cfg.tipo === "barras") cfg.series.forEach((s) => { s._box = true; });
    legenda(box, cfg.series);
    tabela(box, cfg);
    render(box, cfg);
    let largura = box.clientWidth;
    if ("ResizeObserver" in window) {
      new ResizeObserver(() => {
        if (Math.abs(box.clientWidth - largura) < 4) return;
        largura = box.clientWidth;
        render(box, cfg);
      }).observe(box);
    }
  }

  /* Heatmap em grade HTML: dica por célula (toque ou mouse). */
  function iniciarHeatmap(grid) {
    const tip = document.createElement("div");
    tip.className = "chart-tip";
    tip.hidden = true;
    grid.style.position = "relative";
    grid.appendChild(tip);
    function mostrar(cell) {
      tip.innerHTML = `<div class="tip-title">${cell.dataset.dia} · ${cell.dataset.hora}</div><div class="tip-row"><strong>${cell.dataset.qtd}</strong><span>atendimento(s)</span></div>`;
      tip.hidden = false;
      const g = grid.getBoundingClientRect(), c = cell.getBoundingClientRect();
      const half = (tip.offsetWidth || 140) / 2;
      tip.style.left = Math.max(half, Math.min(g.width - half, c.left - g.left + c.width / 2)) + "px";
      tip.style.top = (c.top - g.top) + "px";
    }
    grid.querySelectorAll(".hm-cell[data-qtd]").forEach((cell) => {
      cell.addEventListener("pointerenter", () => mostrar(cell));
      cell.addEventListener("focus", () => mostrar(cell));
      cell.addEventListener("click", () => mostrar(cell));
    });
    grid.addEventListener("pointerleave", () => { tip.hidden = true; });
    grid.addEventListener("focusout", () => { tip.hidden = true; });
  }

  function boot() {
    document.querySelectorAll(".chart[data-chart]").forEach(iniciar);
    document.querySelectorAll(".heatmap[data-heatmap]").forEach(iniciarHeatmap);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
