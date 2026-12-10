// Zakładka Dane: stan Solr i pliku, automat co godzinę, import z Wayback, historia pobrań.

import { esc, int, dateTime, api, toast } from "./util.js";

export async function renderData(el, onHarvested) {
  let stan, hist;
  try {
    [stan, hist] = await Promise.all([api("/api/stan"), api("/api/historia?ile=300")]);
  } catch (e) {
    el.innerHTML = `<p class="err">Nie udało się wczytać stanu: ${esc(e.message)}</p>`;
    return;
  }
  const s = stan.solr;
  const last = stan.ostatnie_pobranie;
  const wb = stan.wayback;
  el.innerHTML = `
    <div class="cards">
      <section class="card">
        <h3>Apache Solr</h3>
        <div class="big">${s.dziala ? int(s.liczba) : "—"}</div>
        <p class="state ${s.dziala ? "ok" : "bad"}">${s.dziala ? "działa · newsów w kolekcji" : "nie odpowiada"}</p>
        <p>Kolekcja <code>${esc(s.kolekcja)}</code> pod <code>${esc(s.adres)}</code></p>
        ${s.dziala ? "" : `<p>Uruchom: <code>sudo systemctl start solr</code>. Do tego czasu aplikacja liczy na pliku.</p>`}
      </section>
      <section class="card">
        <h3>Automat co godzinę</h3>
        <div class="big">${last?.nowe != null ? int(last.nowe) : "—"}</div>
        <p>${last ? `nowych przy ostatnim pobraniu, ${esc(dateTime(last.czas))}` : "jeszcze nie było pobrania z RSS"}</p>
        ${last?.blad ? `<p class="state bad">${esc(last.blad)}</p>` : ""}
        <button class="btn primary" id="harvest-btn"${s.dziala ? "" : " disabled"}>Pobierz teraz</button>
      </section>
      <section class="card">
        <h3>Plik dla oceny 3.0</h3>
        <div class="big">${stan.plik ? int(stan.plik.liczba) : "—"}</div>
        <p>${stan.plik ? `newsów w <code>data/artykuly.json</code>, zapisany ${esc(dateTime(stan.plik.zmieniony))}` : "pliku jeszcze nie ma"}</p>
        <p>Tworzy go <code>python przelicz.py</code>: tytuły, metadane i zbiory słów, bez leadów i treści.</p>
      </section>
      <section class="card">
        <h3>Import z Wayback Machine</h3>
        <div class="big">${int(wb.kopie_gotowe)}</div>
        <p class="state ${wb.trwa ? "warn" : ""}">${wb.trwa ? "kopii gotowych, import trwa" : "kopii RSS zaimportowanych"}</p>
      </section>
    </div>
    <h2>Historia pobrań</h2>
    <table class="data">
      <thead><tr><th>Czas</th><th>Źródło</th><th class="num">Nowe</th><th class="num">Duplikaty</th><th class="num">Bez treści</th><th class="num">Do ponowienia</th><th class="num">W Solr</th><th>Błędy</th></tr></thead>
      <tbody>${hist
        .map(
          (h) => `<tr><td>${esc(dateTime(h.czas))}</td><td>${h.zrodlo === "wayback" ? `kopia ${esc(h.kopia || "")}` : esc(h.zrodlo)}</td>
          <td class="num">${h.nowe ?? ""}</td><td class="num">${h.duplikaty ?? ""}</td><td class="num">${h.bez_tresci ?? ""}</td>
          <td class="num">${h.do_ponowienia ?? ""}</td><td class="num">${h.w_solr ?? ""}</td>
          <td class="err" title="${esc(h.blad || (h.bledy || []).join("; "))}">${esc((h.blad || (h.bledy || []).join("; ")).split("\n")[0].replace(/ for url \S+/g, "").replace(/^\w+Error: (Server error )?|\[Errno \d+\] |'/g, ""))}</td></tr>`,
        )
        .join("")}</tbody>
    </table>`;

  const btn = el.querySelector("#harvest-btn");
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span> Pobieram…`;
    try {
      const r = await api("/api/pobierz", {});
      toast(r.nowe ? `Pobrano ${r.nowe} nowych newsów.` : "Brak nowych newsów w kanale.", "info");
      onHarvested(r.nowe);
    } catch (e) {
      toast(e.message);
    }
    renderData(el, onHarvested);
  });
}
