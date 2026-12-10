// Formatowanie liczb po polsku, zapytania do API i drobne pomocniki DOM.

export const $ = (sel, root = document) => root.querySelector(sel);
export const REDUCED_MOTION = matchMedia("(prefers-reduced-motion: reduce)").matches;

export function num(x, digits = 2) {
  return x.toLocaleString("pl-PL", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function pct(x, digits = 1) {
  return x.toLocaleString("pl-PL", { style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function int(x) {
  return x.toLocaleString("pl-PL");
}

export function conviction(x) {
  return x == null ? "∞" : num(x);
}

export function date(iso) {
  return iso ? new Date(iso).toLocaleDateString("pl-PL", { day: "numeric", month: "short", year: "numeric" }) : "";
}

export function dateTime(iso) {
  return iso ? new Date(iso).toLocaleString("pl-PL", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
}

export function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

export function ruleKey(r) {
  return r.lhs.join(" + ") + " → " + r.rhs.join(" + ");
}

// Reguła jako HTML: słowa poprzednika, strzałka, słowa następnika.
export function ruleHTML(r) {
  return `${r.lhs.map(esc).join(" + ")}<span class="to" aria-label="to">→</span>${r.rhs.map(esc).join(" + ")}`;
}

export function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return data;
}

let toastTimer;
export function toast(message, kind = "error", ms = 6000) {
  const el = $("#toast");
  el.className = "toast glass" + (kind === "info" ? " info" : "");
  el.hidden = false;
  el.textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), ms);
}

export function debounce(fn, ms) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

// Kolor liftu: od jasnego (lift ≈ 1) do ciemnego akcentu, w skali logarytmicznej (lift rośnie szybko).
export function liftScale(maxLift) {
  const t = d3.scaleLog().domain([1, Math.max(maxLift, 1.01)]).range([0, 1]).clamp(true);
  const interp = d3.interpolateLab(cssVar("--lift-lo"), cssVar("--lift-hi"));
  return (lift) => interp(t(Math.max(lift, 1)));
}
