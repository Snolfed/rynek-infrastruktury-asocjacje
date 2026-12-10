// Wykres punktowy reguł: wsparcie (oś x, logarytmiczna) × ufność (oś y), kolor = lift.

import { liftScale, pct, num, ruleKey, ruleHTML } from "./util.js";

export function createScatter(svgEl, tipEl, { onRule }) {
  const svg = d3.select(svgEl);
  let last = null;

  function render(result, selectedKey) {
    last = [result, selectedKey];
    svg.selectAll("*").remove();
    const { width, height } = svgEl.getBoundingClientRect();
    if (!width || !height || !result?.reguly.length) return;
    const m = { l: 56, r: 20, t: 16, b: 46 };
    const rules = [...result.reguly].sort((a, b) => a.lift - b.lift); // najsilniejsze na wierzchu
    const color = liftScale(d3.max(rules, (r) => r.lift));
    const xs = d3.extent(rules, (r) => r.wsparcie);
    const x = d3.scaleLog().domain([xs[0] * 0.9, xs[1] * 1.1]).range([m.l, width - m.r]);
    const y = d3.scaleLinear().domain([d3.min(rules, (r) => r.ufnosc) - 0.02, 1]).range([height - m.b, m.t]).nice();

    svg.append("g").attr("class", "grid").attr("transform", `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(6).tickSize(-(width - m.l - m.r)).tickFormat(""))
      .call((g) => g.select(".domain").remove());
    svg.append("g").attr("class", "axis").attr("transform", `translate(0,${height - m.b})`)
      .call(d3.axisBottom(x).ticks(6, (v) => pct(v, v < 0.01 ? 1 : 0)));
    svg.append("g").attr("class", "axis").attr("transform", `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(6).tickFormat((v) => pct(v, 0)));
    svg.append("text").attr("class", "axis-title").attr("x", width - m.r).attr("y", height - 8).attr("text-anchor", "end").text("wsparcie (skala log.)");
    svg.append("text").attr("class", "axis-title").attr("transform", `translate(14,${m.t}) rotate(-90)`).attr("text-anchor", "end").text("ufność");

    const jitter = (r) => ((hash(ruleKey(r)) % 100) / 100 - 0.5) * 6; // wiele reguł ma te same liczby
    svg.append("g").selectAll("circle").data(rules).join("circle")
      .attr("cx", (r) => x(r.wsparcie) + jitter(r))
      .attr("cy", (r) => y(r.ufnosc) + jitter({ lhs: r.rhs, rhs: r.lhs }))
      .attr("r", (r) => (ruleKey(r) === selectedKey ? 7 : 4.5))
      .attr("fill", (r) => color(r.lift))
      .classed("sel", (r) => ruleKey(r) === selectedKey)
      .on("mouseenter", (e, r) => {
        tipEl.innerHTML = `<b>${ruleHTML(r)}</b>wsparcie ${pct(r.wsparcie)} · ufność ${pct(r.ufnosc)} · lift ${num(r.lift)}`;
        tipEl.hidden = false;
        const [px, py] = d3.pointer(e, tipEl.parentElement);
        const right = px > tipEl.parentElement.clientWidth - 260;
        tipEl.style.left = (right ? px - tipEl.offsetWidth - 12 : px + 12) + "px";
        tipEl.style.top = py + 12 + "px";
      })
      .on("mouseleave", () => (tipEl.hidden = true))
      .on("click", (e, r) => onRule(r));
    svg.select("circle.sel").raise();
  }

  return { render, rerender: () => last && render(...last) };
}

function hash(s) {
  let h = 0;
  for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return h;
}
