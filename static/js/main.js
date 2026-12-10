// Stan aplikacji: filtry i progi z lewego panelu, wynik Apriori, wybrana reguła lub słowo, zakładki.

import { $, api, toast, debounce, esc, pct, num, int, date, conviction, ruleKey, ruleHTML } from "./util.js";
import { hydrateIcons, icon } from "./icons.js";
import { cycleTheme, themeMode, onThemeChange } from "./theme.js";
import { createGraph } from "./graph.js";
import { createScatter } from "./scatter.js";
import { createRules } from "./rules.js";
import { renderSteps } from "./steps.js";
import { renderData } from "./data.js";

// Domyślne progi dobrane na zebranych newsach; pełne teksty mają dużo więcej słów, więc wyższe.
const DEFAULTS = {
  // dobrane na 1650 newsach: ok. 200 reguł (lead) i 350 (pełny tekst), obliczenia poniżej 0,5 s
  lead: { min_support: 0.01, min_confidence: 0.5, max_length: 3 },
  tresc: { min_support: 0.15, min_confidence: 0.7, max_length: 3 },
};
const SUPPORT_RANGE = { lead: [0.005, 0.2, 0.005], tresc: [0.05, 0.5, 0.01] };
const TABS = ["graf", "wykres", "reguly", "kroki", "dane"];

const state = {
  f: { zrodlo: "solr", pole: "lead", kategorie: [], od: "", do: "", kanal: "", q: "", ...DEFAULTS.lead },
  result: null,
  selected: null, // {type: "rule", key, rule} albo {type: "word", word}
  hood: null, // słowo, do którego sąsiedztwa zawężono graf
  tab: "graf",
  topN: 30,
  req: 0,
  newsReq: 0,
};
const stale = new Set();
const form = $("#filters");
const detail = $("#detail");

hydrateIcons();

const graph = createGraph($("#graph"), {
  onWord: openWord,
  onRule: openRule,
  coveredFrom: () => (detail.classList.contains("open") ? detail.offsetLeft - 12 : Infinity),
});
const scatter = createScatter($("#scatter"), $("#tip"), { onRule: openRule });
const rules = createRules({ onRule: openRule });

// --- filtry i progi --------------------------------------------------------------------------

const runSoon = debounce(run, 250);

form.querySelectorAll(".segmented").forEach((seg) =>
  seg.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || b.getAttribute("aria-pressed") === "true") return;
    seg.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    state.f[seg.dataset.name] = b.dataset.value;
    if (seg.dataset.name === "pole") setThresholds(DEFAULTS[b.dataset.value]);
    if (seg.dataset.name === "zrodlo") loadFacets();
    run();
  }),
);

form.addEventListener("input", (e) => {
  const { name, value, type } = e.target;
  if (!name) return;
  if (name === "kategoria") {
    state.f.kategorie = [...form.querySelectorAll("input[name=kategoria]:checked")].map((x) => x.value);
  } else {
    state.f[name] = type === "range" ? Number(value) : value;
  }
  showThresholds();
  if (name === "q") debouncedSearch();
  else if (type === "date" && value && !/^\d{4}-\d{2}-\d{2}$/.test(value)) return;
  else runSoon();
});
const debouncedSearch = debounce(run, 450);
form.addEventListener("submit", (e) => e.preventDefault());

$("#reset-btn").addEventListener("click", () => {
  form.querySelectorAll("input[name=kategoria]").forEach((x) => (x.checked = false));
  Object.assign(state.f, { kategorie: [], od: "", do: "", kanal: "", q: "" });
  form.q.value = form.od.value = form.do.value = form.kanal.value = "";
  setThresholds(DEFAULTS[state.f.pole]);
  run();
});

function setThresholds(t) {
  const [min, max, step] = SUPPORT_RANGE[state.f.pole];
  Object.assign(form.min_support, { min, max, step });
  Object.assign(state.f, t);
  form.min_support.value = t.min_support;
  form.min_confidence.value = t.min_confidence;
  form.max_length.value = t.max_length;
  showThresholds();
}

function showThresholds() {
  $("#sup-out").textContent = pct(state.f.min_support, 1);
  $("#conf-out").textContent = pct(state.f.min_confidence, 0);
  $("#len-out").textContent = state.f.max_length;
  $("#filters-params").textContent =
    `wsparcie ${pct(state.f.min_support, 1)} · ufność ${pct(state.f.min_confidence, 0)} · długość ${state.f.max_length}`;
}

$("#filters-toggle").addEventListener("click", (e) => {
  const open = e.currentTarget.getAttribute("aria-expanded") !== "true";
  e.currentTarget.setAttribute("aria-expanded", open);
  $("#filters-panel").classList.toggle("open", open);
});

async function loadFacets() {
  try {
    const r = await api(`/api/fasety?zrodlo=${state.f.zrodlo}`);
    $("#cats").innerHTML = Object.entries(r.kategorie)
      .map(
        ([k, n]) => `<label><input type="checkbox" name="kategoria" value="${esc(k)}"${state.f.kategorie.includes(k) ? " checked" : ""}>
          <span>${esc(k)}</span><span class="n">${int(n)}</span></label>`,
      )
      .join("");
    for (const el of [form.od, form.do]) Object.assign(el, { min: r.od || "", max: r.do || "" });
    form.od.placeholder = r.od || "";
    form.do.placeholder = r.do || "";
  } catch (e) {
    $("#cats").innerHTML = `<span class="hint">${esc(e.message)}</span>`;
  }
}

function body(extra = {}) {
  return { ...state.f, od: state.f.od || null, do: state.f.do || null, ...extra };
}

// --- obliczenia ------------------------------------------------------------------------------

async function run() {
  const id = ++state.req;
  document.body.classList.add("busy");
  $("#summary").innerHTML = `<span class="spinner"></span> Liczę reguły…`;
  try {
    const r = await api("/api/apriori", body());
    if (id !== state.req) return;
    state.result = r;
    if (state.selected?.type === "rule" && !r.reguly.some((x) => ruleKey(x) === state.selected.key)) closeDetail();
    else if (state.selected) showDetail();
    if (state.hood && !(state.hood in r.elementy)) state.hood = null;
    summarize(r);
    TABS.forEach((t) => stale.add(t));
    renderTab(state.tab);
    refreshStatus(r);
  } catch (e) {
    if (id === state.req) {
      toast(e.message);
      $("#summary").textContent = "Nie udało się policzyć reguł.";
    }
  } finally {
    if (id === state.req) document.body.classList.remove("busy");
  }
}

function summarize(r) {
  const capped = r.reguly.length < r.reguly_razem ? ` (tabela i wykres: ${int(r.reguly.length)} najmocniejszych)` : "";
  $("#summary").innerHTML = `<b>${int(r.n)}</b> newsów · <b>${int(r.reguly_razem)}</b> reguł z liftem &gt; 1${capped} · ${int(r.czas_ms)} ms`;
  const notes = [];
  if (r.uwaga) notes.push(r.uwaga);
  if (r.zrodlo === "plik" && state.f.q.trim()) notes.push("W pliku nie ma leadów ani treści, więc wyszukiwanie obejmuje tylko tytuły.");
  if (r.n && r.wsparcie_uzyte > state.f.min_support + 1e-9)
    notes.push(`W wybranym podzbiorze jest ${int(r.n)} newsów, więc wsparcie podniesiono do ${pct(r.wsparcie_uzyte)}: zbiór musi wystąpić w co najmniej 2 newsach.`);
  $("#note").hidden = !notes.length;
  $("#note").textContent = notes.join(" ");
}

async function refreshStatus(r) {
  const chip = $("#status-chip");
  try {
    const s = await api("/api/stan");
    const fromFile = r ? r.zrodlo === "plik" : !s.solr.dziala;
    chip.innerHTML = fromFile
      ? `<i class="led"></i>Plik · <b>${int(s.plik?.liczba ?? 0)}</b> newsów${s.solr.dziala ? "" : " · Solr nie działa"}`
      : `<i class="led ok"></i>Solr · <b>${int(s.solr.liczba)}</b> newsów`;
  } catch {
    chip.innerHTML = `<i class="led"></i>Brak połączenia z serwerem`;
  }
}

// --- zakładki --------------------------------------------------------------------------------

const tabButtons = TABS.map((t) => $("#t-" + t));
tabButtons.forEach((b, i) => {
  b.addEventListener("click", () => showTab(TABS[i]));
  b.addEventListener("keydown", (e) => {
    const j = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: TABS.length - 1 }[e.key];
    if (j === undefined) return;
    e.preventDefault();
    const t = TABS[(j + TABS.length) % TABS.length];
    showTab(t);
    $("#t-" + t).focus();
  });
});

function showTab(t) {
  state.tab = t;
  TABS.forEach((x) => {
    const on = x === t;
    $("#t-" + x).setAttribute("aria-selected", String(on));
    $("#t-" + x).tabIndex = on ? 0 : -1;
    $("#v-" + x).hidden = !on;
  });
  $("#tip").hidden = true;
  renderTab(t);
}

function renderTab(t) {
  if (t === "dane") return renderData($("#v-dane"), onHarvested);
  if (!stale.has(t)) {
    if (t === "graf") graph.shown();
    return;
  }
  stale.delete(t);
  const r = state.result;
  const key = state.selected?.type === "rule" ? state.selected.key : null;
  if (t === "graf") drawGraph();
  if (t === "wykres") scatter.render(r, key);
  if (t === "reguly") rules.render(r, key);
  if (t === "kroki") renderSteps($("#v-kroki"), r, state.f);
}

function drawGraph() {
  const r = state.result;
  if (!r) return;
  const list = state.hood ? r.reguly.filter((x) => x.lhs.includes(state.hood) || x.rhs.includes(state.hood)) : r.reguly;
  const shown = list.slice(0, state.topN); // reguły są już posortowane po lifcie
  graph.update(shown, r.elementy, r.n, state.hood);
  graph.select(state.selected?.type === "rule" ? state.selected.key : null);
  const empty = $("#graph-empty");
  empty.hidden = shown.length > 0;
  empty.textContent = r.n ? "Brak reguł przy tych progach. Obniż wsparcie albo ufność." : "Żaden news nie pasuje do filtrów.";
  const chip = $("#hood-chip");
  chip.hidden = !state.hood;
  if (state.hood) chip.innerHTML = `Sąsiedztwo: ${esc(state.hood)} · ${int(list.length)} reguł ${icon("close", 14)}`;
  $("#lift-hi").textContent = num(d3.max(r.reguly, (x) => x.lift) || 1, 1);
  document.querySelectorAll(".lift-hi").forEach((el) => (el.textContent = $("#lift-hi").textContent));
}

$("#topn").addEventListener("input", (e) => {
  state.topN = Number(e.target.value);
  $("#topn-out").textContent = state.topN;
  drawGraph();
});
$("#hood-chip").addEventListener("click", clearHood);
$("#fit-btn").addEventListener("click", () => graph.fit());
$("#zoom-in").addEventListener("click", () => graph.zoomBy(1.3));
$("#zoom-out").addEventListener("click", () => graph.zoomBy(1 / 1.3));

function clearHood() {
  state.hood = null;
  drawGraph();
  stale.delete("graf");
}

// --- wybór i prawy panel ---------------------------------------------------------------------

function openRule(r) {
  state.selected = { type: "rule", key: ruleKey(r), rule: r };
  syncSelection();
  showDetail();
}

function openWord(w) {
  state.selected = { type: "word", word: w };
  state.hood = w;
  syncSelection();
  showDetail(); // najpierw panel, żeby graf dopasował się do miejsca obok niego
  if (state.tab === "graf") drawGraph();
  else stale.add("graf");
}

function syncSelection() {
  const key = state.selected?.type === "rule" ? state.selected.key : null;
  graph.select(key);
  rules.select(key);
  if (state.tab === "wykres") scatter.render(state.result, key);
  else stale.add("wykres");
}

const quote = (words) => words.map((w) => `„${esc(w)}”`).join(" i ");

function showDetail() {
  const r = state.result;
  const s = state.selected;
  let items;
  if (s.type === "rule") {
    const x = r.reguly.find((y) => ruleKey(y) === s.key) || s.rule;
    items = [...x.lhs, ...x.rhs];
    $("#detail-title").innerHTML = ruleHTML(x);
    $("#detail-body").innerHTML = `
      <p class="explain">W <b>${pct(x.ufnosc, 0)}</b> newsów, w których jest ${quote(x.lhs)}, jest też ${quote(x.rhs)}.
        To <b>${num(x.lift, 1)}</b> razy częściej, niż gdyby te słowa występowały niezależnie.</p>
      <dl class="measures">
        <div><dt>Wsparcie</dt><dd>${pct(x.wsparcie)}</dd></div>
        <div><dt>Ufność</dt><dd>${pct(x.ufnosc)}</dd></div>
        <div><dt>Lift</dt><dd>${num(x.lift)}</dd></div>
        <div><dt>Conviction</dt><dd>${conviction(x.conviction)}</dd></div>
      </dl>
      <p class="hint">Wszystkie słowa reguły razem: ${int(x.liczba)} z ${int(r.n)} newsów.</p>
      <h3>Newsy z tymi słowami</h3><div id="news"><span class="spinner"></span></div>`;
  } else {
    items = [s.word];
    const count = r.elementy[s.word] || 0;
    const own = r.reguly.filter((y) => y.lhs.includes(s.word) || y.rhs.includes(s.word));
    $("#detail-title").textContent = s.word;
    $("#detail-body").innerHTML = `
      <p class="explain">Występuje w <b>${int(count)}</b> z ${int(r.n)} newsów (${pct(count / (r.n || 1))}).
        Graf pokazuje teraz tylko reguły z tym słowem.</p>
      <h3>Reguły z tym słowem · ${int(own.length)}</h3>
      <ul class="rule-list">${own
        .slice(0, 40)
        .map((y, i) => `<li><button data-i="${i}"><span class="rule-text">${ruleHTML(y)}</span><span class="lift">lift ${num(y.lift, 1)}</span></button></li>`)
        .join("")}</ul>
      ${own.length ? "" : `<p class="hint">Przy tych progach nie ma reguł z tym słowem.</p>`}
      <h3>Newsy z tym słowem</h3><div id="news"><span class="spinner"></span></div>`;
    $("#detail-body").querySelectorAll(".rule-list button").forEach((b) => b.addEventListener("click", () => openRule(own[Number(b.dataset.i)])));
  }
  detail.inert = false;
  detail.classList.add("open");
  loadNews(items);
}

async function loadNews(items) {
  const id = ++state.newsReq;
  try {
    const r = await api("/api/newsy", body({ elementy: items, limit: 30 }));
    if (id !== state.newsReq) return;
    const safe = (u) => (/^https:\/\//.test(u || "") ? esc(u) : "#");
    $("#news").innerHTML = `<p class="hint">${int(r.razem)} ${r.razem === 1 ? "news" : "newsów"}${r.razem > r.newsy.length ? `, pokazano ${r.newsy.length} najnowszych` : ""}.</p>
      <ul class="news">${r.newsy
        .map(
          (n) => `<li><a href="${safe(n.link)}" target="_blank" rel="noopener">${n.tytul_hl ?? esc(n.tytul)}</a>
            <div class="meta">${esc(date(n.data))} · ${esc(n.kategoria)}</div>
            ${n.lead_hl || n.lead ? `<p>${n.lead_hl ?? esc(n.lead)}</p>` : ""}
            ${(n.tresc_hl || []).map((f) => `<p class="frag">… ${f} …</p>`).join("")}</li>`,
        )
        .join("")}</ul>
      ${r.zrodlo === "plik" ? `<p class="hint">Plik nie zawiera leadów ani treści, więc są tylko tytuły.</p>` : ""}`;
  } catch (e) {
    if (id === state.newsReq) $("#news").innerHTML = `<p class="hint">${esc(e.message)}</p>`;
  }
}

function closeDetail() {
  detail.classList.remove("open");
  detail.inert = true;
  state.selected = null;
  syncSelection();
}

$("#detail-close").addEventListener("click", closeDetail);

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (detail.classList.contains("open")) closeDetail();
    else if (state.hood) clearHood();
    return;
  }
  if (state.tab !== "graf" || e.target.matches("input, select, textarea") || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === "+" || e.key === "=") graph.zoomBy(1.3);
  else if (e.key === "-") graph.zoomBy(1 / 1.3);
  else if (e.key === "0") graph.fit();
});

// --- reszta: motyw, rozmiar okna, pobieranie ------------------------------------------------

const themeBtn = $("#theme-btn");
function showThemeButton() {
  const m = themeMode();
  const label = { auto: "Motyw: jak w systemie", light: "Motyw: jasny", dark: "Motyw: ciemny" }[m];
  themeBtn.innerHTML = icon({ auto: "auto", light: "sun", dark: "moon" }[m]);
  themeBtn.setAttribute("aria-label", label);
  themeBtn.title = label;
}
themeBtn.addEventListener("click", () => {
  cycleTheme();
  showThemeButton();
});
onThemeChange(() => {
  setTimeout(() => {
    graph.themeChanged();
    if (state.tab === "wykres") scatter.rerender();
    else stale.add("wykres");
  }, 0);
});
showThemeButton();

new ResizeObserver(
  debounce(() => {
    if (state.tab === "wykres") scatter.rerender();
    if (state.tab === "graf") graph.shown();
  }, 150),
).observe($(".stage"));

$("#status-chip").addEventListener("click", () => showTab("dane"));

function onHarvested(nowe) {
  if (nowe) {
    loadFacets();
    run();
  }
}

setThresholds(DEFAULTS.lead);
loadFacets();
run();
