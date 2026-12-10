// Apriori krok po kroku: na każdym poziomie kandydaci, odrzuceni przy przycinaniu i przez wsparcie, zbiory częste.

import { esc, pct, int, num } from "./util.js";

const set = (items) => items.map(esc).join(", ");

export function renderSteps(el, result, params) {
  if (!result) {
    el.innerHTML = "";
    return;
  }
  const n = result.n;
  const levels = result.poziomy
    .map((l) => {
      const total = Math.max(l.kandydaci, 1);
      const w = (x) => `style="flex:${x / total}"`;
      const ex = (title, list, fmt) =>
        list.length ? `<div><h4>${title}</h4><ul>${list.map(fmt).join("")}</ul></div>` : "";
      const how = l.k === 1
        ? `Każde słowo to kandydat C<sub>1</sub>; zostają te z co najmniej ${int(Math.ceil(result.wsparcie_uzyte * n))} newsów.`
        : l.k === 2
          ? `Kandydaci C<sub>2</sub> to wszystkie pary słów z L<sub>1</sub>; przycinanie nie ma tu czego usunąć.`
          : `Kandydaci C<sub>${l.k}</sub> to złączenia dwóch zbiorów z L<sub>${l.k - 1}</sub>, które mają te same pierwsze ${l.k - 2} ${l.k === 3 ? "słowo" : "słowa"}. Przycinanie usuwa kandydata, gdy któryś jego podzbiór ${l.k - 1}-elementowy nie jest częsty.`;
      return `<article class="level">
        <div class="level-head"><h3>Poziom ${l.k}: C<sub>${l.k}</sub> → L<sub>${l.k}</sub></h3><span class="time">${num(l.czas_ms, 1)} ms</span></div>
        <p class="hint">${how}</p>
        <div class="funnel" aria-hidden="true"><i class="p" ${w(l.odrzucone_przycinanie)}></i><i class="r" ${w(l.odrzucone_wsparcie)}></i><i class="f" ${w(l.czeste)}></i></div>
        <dl class="counts">
          <div><dt>kandydaci</dt><dd>${int(l.kandydaci)}</dd></div>
          <div><i class="k" style="background:var(--text-2);opacity:.45"></i><dt>przycięte</dt><dd>${int(l.odrzucone_przycinanie)}</dd></div>
          <div><i class="k" style="background:var(--lift-lo)"></i><dt>za małe wsparcie</dt><dd>${int(l.odrzucone_wsparcie)}</dd></div>
          <div><i class="k" style="background:var(--accent)"></i><dt>częste</dt><dd>${int(l.czeste)}</dd></div>
        </dl>
        <div class="examples">
          ${ex("Najczęstsze z L" + l.k, l.przyklady.czeste, (x) => `<li><span>${set(x.zbior)}</span><span>${pct(x.wsparcie)}</span></li>`)}
          ${ex("Odrzucone przez wsparcie", l.przyklady.odrzucone, (x) => `<li><span>${set(x.zbior)}</span><span>${pct(x.wsparcie)}</span></li>`)}
          ${ex("Przycięte", l.przyklady.przyciete, (x) => `<li><span>${set(x)}</span><span></span></li>`)}
        </div>
      </article>`;
    })
    .join("");
  const frequent = Object.values(result.zbiory).reduce((a, b) => a + b, 0);
  el.innerHTML = `
    <p class="intro">Apriori szuka zbiorów słów, które występują razem w co najmniej ${pct(result.wsparcie_uzyte)} z ${int(n)} newsów,
      poziom po poziomie: z częstych zbiorów <i>k</i>−1 elementów buduje kandydatów <i>k</i>-elementowych.
      Każdy podzbiór zbioru częstego też jest częsty, więc kandydat z rzadkim podzbiorem odpada bez liczenia.</p>
    <div class="levels">${levels}
      <article class="level">
        <div class="level-head"><h3>Reguły z ${int(frequent)} zbiorów częstych</h3><span class="time">${num(result.czas_regul_ms, 1)} ms</span></div>
        <p class="hint">Każdy zbiór częsty o co najmniej dwóch słowach dzieli się na poprzednik i następnik na wszystkie sposoby.
          Zostają reguły z ufnością co najmniej ${pct(params.min_confidence, 0)}, a z nich te z liftem powyżej 1 (słowa występują razem częściej niż przypadkiem).</p>
        <dl class="counts">
          <div><dt>reguły z ufnością ≥ progu</dt><dd>${int(result.reguly_bez_filtra)}</dd></div>
          <div><dt>z liftem &gt; 1</dt><dd>${int(result.reguly_razem)}</dd></div>
          <div><dt>cały przebieg z pobraniem danych</dt><dd>${int(result.czas_ms)} ms</dd></div>
        </dl>
      </article>
    </div>`;
}
