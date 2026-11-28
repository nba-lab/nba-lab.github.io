/* NBA LAB · Analizador de valor (USO PRIVADO, no se publica en la web)
   Modelo: compara la cuota de la casa con la probabilidad que sale de los
   datos de la web (aciertos L5/L10/L20/temporada/rival + distribución). */
(function (G) {
  "use strict";

  var MERCADOS = {
    pts:  { n: "Puntos",              f: function (g) { return g.pts; } },
    reb:  { n: "Rebotes",             f: function (g) { return g.reb; } },
    ast:  { n: "Asistencias",         f: function (g) { return g.ast; } },
    fg3m: { n: "Triples",             f: function (g) { return g.fg3m; } },
    pra:  { n: "Pts+Reb+Ast",         f: function (g) { return g.pts + g.reb + g.ast; } },
    pr:   { n: "Pts+Reb",             f: function (g) { return g.pts + g.reb; } },
    pa:   { n: "Pts+Ast",             f: function (g) { return g.pts + g.ast; } },
    ra:   { n: "Reb+Ast",             f: function (g) { return g.reb + g.ast; } },
    stl:  { n: "Robos",               f: function (g) { return g.stl; } },
    blk:  { n: "Tapones",             f: function (g) { return g.blk; } },
    sb:   { n: "Robos+Tapones",       f: function (g) { return g.stl + g.blk; } },
    tov:  { n: "Pérdidas",            f: function (g) { return g.tov; } }
  };

  // Alias para escribir rápido en el modo lista
  var ALIAS = {
    puntos: "pts", p: "pts", points: "pts", pts: "pts",
    rebotes: "reb", r: "reb", reb: "reb", rebounds: "reb",
    asistencias: "ast", a: "ast", ast: "ast", assists: "ast",
    triples: "fg3m", "3pt": "fg3m", "3": "fg3m", fg3m: "fg3m", threes: "fg3m",
    pra: "pra", "p+r+a": "pra", pr: "pr", "p+r": "pr", pa: "pa", "p+a": "pa", ra: "ra", "r+a": "ra",
    robos: "stl", stl: "stl", tapones: "blk", blk: "blk", sb: "sb", "r+t": "sb", perdidas: "tov", tov: "tov"
  };

  function norm(s) {
    return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "")
      .toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\b(jr|sr|ii|iii|iv)\b/g, "")
      .replace(/\s+/g, " ").trim();
  }

  function median(a) {
    if (!a.length) return 0;
    var s = a.slice().sort(function (x, y) { return x - y; }), m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }

  // ---------- Distribuciones ----------
  function lgamma(x) { // Lanczos
    var c = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    var y = x, t = x + 5.5; t -= (x + 0.5) * Math.log(t);
    var s = 1.000000000190015;
    for (var j = 0; j < 6; j++) s += c[j] / ++y;
    return -t + Math.log(2.5066282746310005 * s / x);
  }
  // P(X <= k) con binomial negativa (media mu, varianza v). Si v<=mu, Poisson.
  function cdfConteo(k, mu, v) {
    if (k < 0) return 0;
    mu = Math.max(mu, 0.05);
    var p = 0, i;
    if (v <= mu * 1.02) {
      var term = Math.exp(-mu); p = term;
      for (i = 1; i <= k; i++) { term *= mu / i; p += term; }
      return Math.min(1, p);
    }
    var r = mu * mu / (v - mu), q = r / (r + mu);
    var lbase = r * Math.log(q);
    for (i = 0; i <= k; i++) {
      p += Math.exp(lgamma(i + r) - lgamma(r) - lgamma(i + 1) + lbase + i * Math.log(1 - q));
    }
    return Math.min(1, p);
  }

  // ---------- Partidos válidos ----------
  // Quita partidos con muy pocos minutos (lesión durante el partido, basura)
  function partidosValidos(games) {
    var ult = games.slice(-20).map(function (g) { return g.min || 0; });
    var corte = Math.max(8, 0.45 * median(ult));
    return games.filter(function (g) { return (g.min || 0) >= corte; });
  }

  function tasa(vals, linea, lado) {
    var n = vals.length, h = 0;
    for (var i = 0; i < n; i++) if (lado === "over" ? vals[i] > linea : vals[i] < linea) h++;
    return { h: h, n: n, p: n ? h / n : null };
  }

  /**
   * Analiza un pick.
   * jugador: objeto del archivo players/ID.js  (games[])
   * opts: {mercado, linea, lado:'over'|'under', cuota, rival, local(1/0/null), pMercado (prob. sin margen del mercado para ESTE lado, opcional), temporada}
   */
  function analizar(jugador, opts) {
    var M = MERCADOS[opts.mercado];
    if (!M) throw new Error("Mercado desconocido: " + opts.mercado);
    var linea = +opts.linea, lado = opts.lado === "under" ? "under" : "over";
    var todos = (jugador.games || []).slice().sort(function (a, b) { return a.d < b.d ? -1 : 1; });
    var gs = partidosValidos(todos);
    var vals = gs.map(M.f);
    var temp = opts.temporada || (gs.length ? gs[gs.length - 1].s : "");
    var valsT = gs.filter(function (g) { return g.s === temp; }).map(M.f);

    var r = {
      jugador: jugador.n, equipo: jugador.t, mercado: opts.mercado, mercadoN: M.n,
      linea: linea, lado: lado, cuota: opts.cuota ? +opts.cuota : null, casa: opts.casa || "",
      rival: opts.rival || "", local: opts.local,
      L5: tasa(vals.slice(-5), linea, lado),
      L10: tasa(vals.slice(-10), linea, lado),
      L20: tasa(vals.slice(-20), linea, lado),
      T: tasa(valsT, linea, lado),
      avisos: []
    };

    // vs rival (todas las temporadas guardadas)
    if (opts.rival) {
      var vr = gs.filter(function (g) { return g.o === opts.rival; }).map(M.f);
      r.H2H = tasa(vr, linea, lado);
    }
    // local / visitante (últimos 40 partidos)
    if (opts.local === 0 || opts.local === 1) {
      var vl = gs.slice(-40).filter(function (g) { return g.h === opts.local; }).map(M.f);
      r.LV = tasa(vl, linea, lado);
    }

    var l10 = vals.slice(-10);
    r.media10 = l10.length ? l10.reduce(function (a, b) { return a + b; }, 0) / l10.length : null;
    r.mediana10 = median(l10);
    r.ultimos = vals.slice(-10);

    // --- Modelo de distribución con pesos (los partidos recientes pesan más) ---
    var ult = gs.slice(-40), W = 0, S = 0, S2 = 0, Wh = 0;
    var hl = 10; // vida media en partidos
    for (var i = 0; i < ult.length; i++) {
      var edad = ult.length - 1 - i;
      var w = Math.pow(0.5, edad / hl) * (ult[i].s === temp ? 1.0 : 0.6);
      var x = M.f(ult[i]);
      W += w; S += w * x; S2 += w * x * x;
      if (lado === "over" ? x > linea : x < linea) Wh += w;
    }
    if (W === 0) { r.error = "Sin partidos suficientes"; return r; }
    var mu = S / W, v = Math.max(S2 / W - mu * mu, 0.01);
    // Corrección por minutos: si en los últimos 5 juega claramente más/menos minutos
    var minT = mean(gs.filter(function (g) { return g.s === temp; }).map(function (g) { return g.min; }));
    var min5 = mean(gs.slice(-5).map(function (g) { return g.min; }));
    if (minT && min5) {
      var fm = Math.max(0.8, Math.min(1.2, min5 / minT));
      if (Math.abs(fm - 1) > 0.08) {
        r.avisos.push("Minutos " + (fm > 1 ? "subiendo" : "bajando") + ": " + min5.toFixed(1) + " (L5) vs " + minT.toFixed(1) + " (temp.)");
      }
      var fmSuave = 1 + (fm - 1) * 0.5;
      mu *= fmSuave; v *= fmSuave;
    }
    r.mu = mu;
    var k = Math.floor(linea); // líneas x.5 → over = X >= k+1
    var pOverModelo;
    if (linea % 1 === 0) { // línea entera: la casa devuelve el empate (push)
      var pLE = cdfConteo(linea, mu, v), pLT = cdfConteo(linea - 1, mu, v);
      var pPush = pLE - pLT, pOv = 1 - pLE;
      pOverModelo = pOv / Math.max(1e-6, 1 - pPush);
      r.push = pPush;
    } else {
      pOverModelo = 1 - cdfConteo(k, mu, v);
    }
    var pModelo = lado === "over" ? pOverModelo : 1 - pOverModelo;

    // Frecuencia ponderada con suavizado (evita que 5/5 = 100%)
    var kS = 4;
    var pFrec = (Wh + 0.5 * kS) / (W + kS);

    var pStats = 0.55 * pModelo + 0.45 * pFrec;
    // Ajuste suave por el rival si hay muestra
    if (r.H2H && r.H2H.n >= 4) pStats = 0.85 * pStats + 0.15 * ((r.H2H.h + 1) / (r.H2H.n + 2));
    pStats = Math.min(0.97, Math.max(0.03, pStats));
    r.pModelo = pModelo; r.pFrec = pFrec; r.pStats = pStats;

    // Mezcla con el mercado (probabilidad sin margen de casas americanas), si la hay
    if (opts.pMercado != null && isFinite(opts.pMercado)) {
      r.pMercado = +opts.pMercado;
      var pw = opts.pesoMercado != null ? opts.pesoMercado : 0.5;
      r.pFinal = (1 - pw) * pStats + pw * r.pMercado;
    } else {
      r.pFinal = pStats;
    }
    r.cuotaJusta = 1 / r.pFinal;

    if (r.cuota) {
      r.ev = r.pFinal * r.cuota - 1;
      var kel = (r.pFinal * r.cuota - 1) / (r.cuota - 1);
      r.kelly = Math.max(0, kel) / 4; // cuarto de Kelly
      r.stake = Math.min(3, Math.round(r.kelly * 100 / 0.5) * 0.5 || 0); // unidades sobre 100, tope 3u
    }

    // Avisos de fiabilidad
    if (r.T.n < 5) r.avisos.push("Pocos partidos esta temporada (" + r.T.n + ")");
    if (r.L20.n < 10) r.avisos.push("Muestra corta (" + r.L20.n + " partidos válidos)");
    var ultimo = todos.length ? todos[todos.length - 1].d : null;
    if (ultimo) {
      var dias = (Date.now() - new Date(ultimo + "T12:00:00Z").getTime()) / 864e5;
      if (dias > 6) r.avisos.push("No juega desde " + ultimo + " (¿lesión?)");
    }
    if (r.pMercado != null && Math.abs(r.pStats - r.pMercado) > 0.12) {
      r.avisos.push("Los datos y el mercado discrepan mucho: revisa noticias (lesiones, rotación)");
    }

    // Veredicto
    if (r.ev == null) r.veredicto = "—";
    else if (r.ev >= 0.05 && r.L20.n >= 10 && r.avisos.length <= 1) r.veredicto = "VALOR";
    else if (r.ev >= 0.05) r.veredicto = "VALOR?";
    else if (r.ev >= 0) r.veredicto = "Justo";
    else r.veredicto = "Sin valor";
    return r;
  }

  function mean(a) {
    a = a.filter(function (x) { return x != null && isFinite(x); });
    return a.length ? a.reduce(function (s, x) { return s + x; }, 0) / a.length : 0;
  }

  // Quita el margen de un par over/under (método proporcional)
  function sinMargen(cOver, cUnder) {
    if (!cOver || !cUnder) return null;
    var a = 1 / cOver, b = 1 / cUnder;
    return a / (a + b);
  }

  G.NBAValor = { MERCADOS: MERCADOS, ALIAS: ALIAS, norm: norm, analizar: analizar, sinMargen: sinMargen, cdfConteo: cdfConteo };
  if (typeof module !== "undefined") module.exports = G.NBAValor;
})(typeof window !== "undefined" ? window : globalThis);
