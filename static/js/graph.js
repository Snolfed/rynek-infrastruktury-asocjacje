// Graf asocjacji (d3-force): węzeł = słowo (rozmiar = wsparcie), strzałka = reguła (grubość = ufność,
// kolor = lift). Reguły z kilkoma słowami po którejś stronie idą przez mały węzeł pośredni.

import { liftScale, pct, num, ruleKey, REDUCED_MOTION } from "./util.js";

const ARROW = 7;

export function createGraph(svgEl, { onWord, onRule, coveredFrom = () => Infinity }) {
  const svg = d3.select(svgEl);
  const root = svg.append("g");
  const linkLayer = root.append("g");
  const nodeLayer = root.append("g");
  const zoom = d3.zoom().scaleExtent([0.15, 5]).on("zoom", (e) => root.attr("transform", e.transform));
  svg.call(zoom).on("dblclick.zoom", null);

  const pos = new Map(); // położenia z poprzedniego układu, żeby graf nie skakał przy zmianie progów
  let nodes = [];
  let links = [];
  let sim = null;
  let selected = null;
  let focusWord = null;
  let color = () => "";
  let needsFit = false;

  function update(rules, elementy, n, word = null) {
    focusWord = word;
    color = liftScale(d3.max(rules, (r) => r.lift) || 1);
    const words = new Map();
    const mids = [];
    links = [];
    const W = (w) => {
      if (!words.has(w)) words.set(w, { id: "w:" + w, word: w, type: "word", sup: (elementy[w] || 0) / n, rules: [] });
      return words.get(w);
    };
    for (const r of rules) {
      const key = ruleKey(r);
      [...r.lhs, ...r.rhs].forEach((w) => W(w).rules.push(key));
      if (r.lhs.length === 1 && r.rhs.length === 1) {
        links.push({ source: W(r.lhs[0]), target: W(r.rhs[0]), rule: r, key, arrow: true, own: true });
      } else {
        const m = { id: "r:" + key, type: "mid", rule: r, key, rules: [key] };
        mids.push(m);
        r.lhs.forEach((a) => links.push({ source: W(a), target: m, rule: r, key, arrow: false }));
        r.rhs.forEach((b) => links.push({ source: m, target: W(b), rule: r, key, arrow: true }));
      }
    }
    nodes = [...words.values(), ...mids];
    for (const d of nodes) {
      d.r = d.type === "word" ? 6 + Math.sqrt(d.sup) * 38 : 4.5;
      const p = pos.get(d.id);
      if (p) Object.assign(d, p);
    }
    draw();
    layout();
  }

  function draw() {
    const lg = linkLayer
      .selectAll("g.lk")
      .data(links, (l) => `${l.key}|${l.source.id}|${l.target.id}`)
      .join((enter) => {
        const g = enter.append("g").attr("class", "lk");
        g.append("path").attr("class", "link");
        g.append("path").attr("class", "arrow");
        g.append("path").attr("class", "hit");
        return g;
      });
    lg.select(".link");
    lg.select(".arrow");
    lg.select(".hit");
    // strzałki prostych reguł są osobnymi celami dla klawiatury; złożone reguły mają węzeł pośredni
    lg.classed("hitwrap", (l) => l.own)
      .attr("tabindex", (l) => (l.own ? 0 : null))
      .attr("role", (l) => (l.own ? "button" : null))
      .attr("aria-label", (l) => (l.own ? label(l.rule) : null))
      .on("click", (e, l) => onRule(l.rule))
      .on("keydown", (e, l) => activate(e, () => onRule(l.rule)))
      .on("mouseenter focus", (e, l) => highlight(new Set([l.key])))
      .on("mouseleave blur", () => highlight(null));

    const ng = nodeLayer
      .selectAll("g.node")
      .data(nodes, (d) => d.id)
      .join((enter) => {
        const g = enter.append("g").attr("tabindex", 0).attr("role", "button");
        g.append("circle");
        g.append("text");
        return g;
      })
      .attr("class", (d) => `node ${d.type}`)
      .attr("aria-label", (d) => (d.type === "word" ? `${d.word}: wsparcie ${pct(d.sup)}, reguł w grafie: ${d.rules.length}` : label(d.rule)))
      .on("click", (e, d) => (d.type === "word" ? onWord(d.word) : onRule(d.rule)))
      .on("keydown", (e, d) => activate(e, () => (d.type === "word" ? onWord(d.word) : onRule(d.rule))))
      .on("mouseenter focus", (e, d) => highlight(new Set(d.rules)))
      .on("mouseleave blur", () => highlight(null))
      .call(
        d3.drag()
          .on("start", (e, d) => {
            if (!e.active) sim.alphaTarget(0.2).restart();
            d.fx = d.x;
            d.fy = d.y;
          })
          .on("drag", (e, d) => {
            d.fx = e.x;
            d.fy = e.y;
          })
          .on("end", (e, d) => {
            if (!e.active) sim.alphaTarget(0);
            d.fx = d.fy = null;
            pos.set(d.id, { x: d.x, y: d.y });
          }),
      );
    ng.select("circle").attr("r", (d) => d.r);
    ng.select("text").text((d) => (d.type === "word" ? d.word : "")).attr("x", (d) => d.r + 4).attr("dy", "0.35em");
    restyle();
  }

  function label(r) {
    return `Reguła ${ruleKey(r)}: ufność ${pct(r.ufnosc)}, lift ${num(r.lift)}`;
  }

  function activate(e, fn) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fn();
    }
  }

  function restyle() {
    linkLayer.selectAll("g.lk").each(function (l) {
      const g = d3.select(this);
      g.select(".link").attr("stroke", color(l.rule.lift)).attr("stroke-width", 1 + l.rule.ufnosc * 4);
      g.select(".arrow").attr("fill", color(l.rule.lift));
    });
    nodeLayer.selectAll("g.node.mid circle").attr("fill", (d) => color(d.rule.lift));
    nodeLayer.selectAll("g.node").classed("focus", (d) => d.type === "word" && d.word === focusWord);
    select(selected);
  }

  function layout() {
    sim?.stop();
    const { width, height } = svgEl.getBoundingClientRect();
    sim = d3
      .forceSimulation(nodes)
      .force("link", d3.forceLink(links).distance((l) => (l.own ? 130 : 60)).strength(0.4))
      .force("charge", d3.forceManyBody().strength((d) => (d.type === "word" ? -560 : -120)))
      // podpis stoi na prawo od koła, więc dłuższe słowo potrzebuje więcej miejsca
      .force("collide", d3.forceCollide((d) => d.r + (d.type === "word" ? 8 + Math.min(d.word.length, 16) * 2.4 : 5)))
      .force("x", d3.forceX((width || 800) / 2).strength(0.05))
      .force("y", d3.forceY((height || 500) / 2).strength(0.08))
      .stop();
    // układ liczony od razu do końca: graf pojawia się spokojny, bez minuty drgania
    for (let i = 0; i < 300; i++) sim.tick();
    nodes.forEach((d) => pos.set(d.id, { x: d.x, y: d.y }));
    sim.on("tick", ticked);
    ticked();
    needsFit = !fit(false);
  }

  function geometry(l) {
    const s = l.source;
    const t = l.target;
    const dx = t.x - s.x;
    const dy = t.y - s.y;
    const bend = l.own ? 0.15 : 0; // A→B i B→A wyginają się w przeciwne strony
    const cx = (s.x + t.x) / 2 - dy * bend;
    const cy = (s.y + t.y) / 2 + dx * bend;
    const dir = (p) => {
      const vx = p.x - cx;
      const vy = p.y - cy;
      const len = Math.hypot(vx, vy) || 1;
      return [vx / len, vy / len];
    };
    const [su, sv] = dir(s);
    const [tu, tv] = dir(t);
    const sx = s.x - su * (s.r + 1);
    const sy = s.y - sv * (s.r + 1);
    const tipX = t.x - tu * (t.r + 2);
    const tipY = t.y - tv * (t.r + 2);
    const w = 2.5 + l.rule.ufnosc * 2.5;
    const bx = tipX - tu * (l.arrow ? ARROW + w : 0);
    const by = tipY - tv * (l.arrow ? ARROW + w : 0);
    const path = `M${sx},${sy}Q${cx},${cy} ${bx},${by}`;
    const head = l.arrow ? `M${tipX},${tipY}L${bx - tv * w},${by + tu * w}L${bx + tv * w},${by - tu * w}Z` : null;
    return { path, head };
  }

  function ticked() {
    linkLayer.selectAll("g.lk").each(function (l) {
      const g = d3.select(this);
      const { path, head } = geometry(l);
      g.select(".link").attr("d", path);
      g.select(".hit").attr("d", path);
      g.select(".arrow").attr("d", head);
    });
    nodeLayer.selectAll("g.node").attr("transform", (d) => `translate(${d.x},${d.y})`);
  }

  function highlight(keys) {
    svg.classed("dim", !!keys);
    linkLayer.selectAll("g.lk").each(function (l) {
      d3.select(this).selectAll(".link, .arrow").classed("hot", !!keys && keys.has(l.key));
    });
    nodeLayer.selectAll("g.node").classed("hot", (d) => !!keys && d.rules.some((k) => keys.has(k)));
  }

  function select(key) {
    selected = key;
    linkLayer.selectAll("g.lk").each(function (l) {
      d3.select(this).selectAll(".link, .arrow").classed("sel", l.key === key);
    });
    nodeLayer.selectAll("g.node.mid").classed("sel", (d) => d.key === key);
  }

  // Zwraca false, gdy SVG jest ukryte (inna zakładka): dopasowanie trzeba wtedy powtórzyć po pokazaniu.
  function fit(animate = true) {
    const box = svgEl.getBoundingClientRect();
    const height = box.height;
    const width = Math.min(box.right, coveredFrom()) - box.left; // część zasłonięta prawym panelem się nie liczy
    if (!box.width || !height) return false;
    if (!nodes.length) return true;
    const x0 = d3.min(nodes, (d) => d.x - d.r);
    const x1 = d3.max(nodes, (d) => d.x + d.r + (d.type === "word" ? d.word.length * 7 + 6 : 0));
    const y0 = d3.min(nodes, (d) => d.y - d.r);
    const y1 = d3.max(nodes, (d) => d.y + d.r);
    const pad = 28;
    const k = Math.min(1.8, (width - 2 * pad) / (x1 - x0 || 1), (height - 2 * pad) / (y1 - y0 || 1));
    const t = d3.zoomIdentity.translate(width / 2 - (k * (x0 + x1)) / 2, height / 2 - (k * (y0 + y1)) / 2).scale(k);
    (animate && !REDUCED_MOTION ? svg.transition().duration(280).ease(d3.easeCubicOut) : svg).call(zoom.transform, t);
    needsFit = false;
    return true;
  }

  function zoomBy(f) {
    (REDUCED_MOTION ? svg : svg.transition().duration(220).ease(d3.easeCubicOut)).call(zoom.scaleBy, f);
  }

  function shown() {
    if (needsFit) fit(false);
  }

  function themeChanged() {
    color = liftScale(d3.max(links, (l) => l.rule.lift) || 1);
    restyle();
  }

  return { update, select, fit, zoomBy, shown, themeChanged };
}
