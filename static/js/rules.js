// Tabela wszystkich reguł: sortowanie po mierze, szukanie słowa, wybór wiersza myszą albo klawiaturą.

import { $, esc, pct, num, int, conviction, ruleKey, ruleHTML } from "./util.js";

const PAGE = 200;

export function createRules({ onRule }) {
  const body = $("#rules-body");
  const more = $("#rules-more");
  const search = $("#rule-search");
  let rules = [];
  let sortBy = "lift";
  let desc = true;
  let shown = PAGE;
  let selectedKey = null;

  document.querySelectorAll("table.rules th button").forEach((b) =>
    b.addEventListener("click", () => {
      desc = sortBy === b.dataset.sort ? !desc : true;
      sortBy = b.dataset.sort;
      document.querySelectorAll("table.rules th button").forEach((x) =>
        x === b ? x.setAttribute("aria-sort", desc ? "descending" : "ascending") : x.removeAttribute("aria-sort"),
      );
      draw();
    }),
  );
  search.addEventListener("input", () => {
    shown = PAGE;
    draw();
  });
  more.addEventListener("click", () => {
    shown += PAGE;
    draw();
  });
  body.addEventListener("click", (e) => pick(e.target.closest("tr")));
  body.addEventListener("keydown", (e) => {
    const tr = e.target.closest("tr");
    if (!tr) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      pick(tr);
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      (e.key === "ArrowDown" ? tr.nextElementSibling : tr.previousElementSibling)?.focus();
    }
  });

  function pick(tr) {
    if (tr) onRule(rules[Number(tr.dataset.i)]);
  }

  function filtered() {
    const q = search.value.trim().toLowerCase();
    const val = (r) => (r[sortBy] == null ? Infinity : r[sortBy]); // conviction ∞ przy ufności 100%
    return rules
      .map((r, i) => [r, i])
      .filter(([r]) => !q || [...r.lhs, ...r.rhs].some((w) => w.toLowerCase().includes(q)))
      .sort(([a], [b]) => (desc ? val(b) - val(a) : val(a) - val(b)));
  }

  function draw() {
    const list = filtered();
    body.innerHTML = list
      .slice(0, shown)
      .map(
        ([r, i]) => `<tr tabindex="0" data-i="${i}" class="${ruleKey(r) === selectedKey ? "sel" : ""}">
          <td class="rule-text">${ruleHTML(r)}</td><td class="num">${pct(r.wsparcie)}</td><td class="num">${pct(r.ufnosc, 0)}</td>
          <td class="num"><b>${num(r.lift)}</b></td><td class="num">${conviction(r.conviction)}</td><td class="num">${int(r.liczba)}</td></tr>`,
      )
      .join("");
    more.hidden = list.length <= shown;
    more.textContent = `Pokaż więcej (jeszcze ${int(list.length - shown)})`;
    $("#rule-count").textContent = search.value.trim() ? `${int(list.length)} z ${int(rules.length)} reguł` : `${int(rules.length)} reguł`;
  }

  return {
    render(result, key) {
      rules = result?.reguly ?? [];
      selectedKey = key;
      shown = Math.max(shown, PAGE);
      draw();
    },
    select(key) {
      selectedKey = key;
      body.querySelectorAll("tr").forEach((tr) => tr.classList.toggle("sel", ruleKey(rules[Number(tr.dataset.i)]) === key));
    },
  };
}
