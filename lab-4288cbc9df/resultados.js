/* NBA LAB · Mis resultados: balance de los picks de la web (data/picks.js) */
(function () {
  "use strict";
  var D = window.__NBA_PICKS__;
  var caja = document.getElementById("resCaja");
  if (!caja) return;
  if (!D || !D.picks) { caja.innerHTML = "<p class='muted'>No encuentro data/picks.js</p>"; return; }

  var MER = { pts: "Puntos", reb: "Rebotes", ast: "Asistencias", fg3m: "Triples", stl: "Robos", blk: "Tapones", tov: "Pérdidas",
    pra: "Pts+reb+ast", pr: "Pts+reb", pa: "Pts+ast", ra: "Reb+ast", sb: "Robos+tapones", ml: "Ganador (ML)" };

  function gan(p) { return p.est === "win" ? p.s * (p.c - 1) : p.est === "loss" ? -p.s : 0; }
  function tramoCuota(c) { return c < 1.6 ? "1 · menos de 1.60" : c < 1.85 ? "2 · 1.60 – 1.84" : c < 2 ? "3 · 1.85 – 1.99" : "4 · 2.00 o más"; }
  function tramoNota(n) { return n == null ? null : n < 60 ? "1 · menos de 60" : n < 65 ? "2 · 60 – 64" : n < 75 ? "3 · 65 – 74" : "4 · 75 o más"; }
  function avisoDisc(p) { return p.av ? (p.av.indexOf("disc") >= 0 ? "Con aviso «discrepan»" : "Sin aviso «discrepan»") : null; }

  var GRUPOS = [
    ["Por mercado", function (p) { return MER[p.m] || p.m; }],
    ["Más / menos", function (p) { return p.lado === "o" ? "Más (over)" : "Menos (under)"; }],
    ["Por cuota", function (p) { return tramoCuota(p.c); }],
    ["Por stake", function (p) { return p.s + "u"; }],
    ["Por casa", function (p) { return p.casa || "—"; }],
    ["Por nota del bot", function (p) { return tramoNota(p.n); }],
    ["Aviso «discrepan»", avisoDisc],
    ["Por mes", function (p) { return p.f.slice(0, 7); }]
  ];

  function stats(l) {
    var w = 0, lo = 0, v = 0, u = 0, st = 0;
    l.forEach(function (p) {
      if (p.est === "win") w++; else if (p.est === "loss") lo++; else v++;
      u += gan(p); if (p.est !== "void") st += p.s;
    });
    return { n: l.length, w: w, l: lo, v: v, u: u, y: st ? u / st : 0, pct: w + lo ? w / (w + lo) : 0 };
  }
  function fu(x) { return (x > 0 ? "+" : "") + x.toFixed(2) + "u"; }
  function col(x) { return x > 0.005 ? "#3fb950" : x < -0.005 ? "#f85149" : "inherit"; }
  function fila(nom, s) {
    return "<tr><td>" + nom + "</td><td>" + s.n + "</td><td>" + s.w + "-" + s.l + (s.v ? " (" + s.v + " nulas)" : "") + "</td><td>" +
      (s.w + s.l ? Math.round(s.pct * 100) + "%" : "—") + "</td><td style='color:" + col(s.u) + ";font-weight:600'>" + fu(s.u) +
      "</td><td style='color:" + col(s.y) + "'>" + (s.y * 100).toFixed(1) + "%</td></tr>";
  }
  var CAB = "<tr><th></th><th>Picks</th><th>G-P</th><th>Acierto</th><th>Unidades</th><th>Yield</th></tr>";

  function pintar() {
    var per = document.getElementById("resPer").value, hoy = new Date();
    var desde = per === "bot" ? "2026-11-24" : per === "30" ? new Date(hoy - 30 * 864e5).toISOString().slice(0, 10)
      : per === "mes" ? hoy.toISOString().slice(0, 7) + "-01" : "";
    var l = D.picks.filter(function (p) { return (p.est === "win" || p.est === "loss" || p.est === "void") && p.f >= desde; });
    if (!l.length) { caja.innerHTML = "<p class='muted'>No hay picks corregidos en este periodo.</p>"; return; }
    var t = stats(l), h = "<table style='width:100%;margin-bottom:6px'>" + CAB + fila("<b>Total</b>", t) + "</table>";
    GRUPOS.forEach(function (g) {
      var m = {}, sinDato = 0;
      l.forEach(function (p) { var k = g[1](p); if (k == null) { sinDato++; return; } (m[k] = m[k] || []).push(p); });
      var ks = Object.keys(m);
      if (!ks.length) {
        h += "<details><summary>" + g[0] + "</summary><p class='muted'>Aún no hay datos: se guardan en los picks que subas desde ahora con el botón ⬆️.</p></details>";
        return;
      }
      if (g[0] === "Por mercado" || g[0] === "Por casa") ks.sort(function (a, b) { return stats(m[b]).u - stats(m[a]).u; });
      else if (g[0] === "Por stake") ks.sort(function (a, b) { return parseFloat(a) - parseFloat(b); }); else ks.sort();
      h += "<details><summary>" + g[0] + "</summary><table style='width:100%'>" + CAB +
        ks.map(function (k) { return fila(k.replace(/^\d · /, ""), stats(m[k])); }).join("") + "</table>" +
        (sinDato ? "<p class='muted'>" + sinDato + " picks sin este dato (subidos antes de guardarlo).</p>" : "") + "</details>";
    });
    caja.innerHTML = h;
  }
  document.getElementById("resPer").addEventListener("change", pintar);
  pintar();
})();
