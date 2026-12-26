/* NBA LAB · Analizador de valor — interfaz */
(function () {
  "use strict";
  var V = window.NBAValor;
  var IDX = window.__NBA_INDEX__, SCH = window.__NBA_SCHEDULE__;
  var $ = function (id) { return document.getElementById(id); };
  var porNombre = {}, porApellido = {}, cache = {};
  var CLAVE = "nbalab_valor_picks_v1";
  var picks = cargar();

  if (!IDX) {
    $("estadoDatos").textContent = "No encuentro los datos de la web";
    $("errUno").textContent = "No se pudo leer ../nba-lab/data/index.js. La carpeta 'valor' tiene que estar al lado de la carpeta 'nba-lab' (por ejemplo C:\\NBA-LAB\\valor y C:\\NBA-LAB\\nba-lab).";
    return;
  }
  // Ranking de defensa por posición (mismo cálculo que la web: ../nba-lab/lib/dvp.js)
  var DV = window.NBALAB_DVP, DVD = DV ? DV.calcular(IDX) : null;
  function ponDefensa(r, jp) { r.dvp = DV && DVD ? DV.info(DVD, r.rival, jp.p, r.mercado, r.lado) : null; return r; }
  function dvpCelda(r) {
    var d = r.dvp;
    if (!d) return '<span class="muted">—</span>';
    var cls = d.nivel === 2 ? "dv2" : d.nivel === 1 ? "dv1" : d.nivel === -1 ? "dvm1" : d.nivel === -2 ? "dvm2" : "dv0";
    return '<span class="pill ' + cls + '" title="' + DV.texto(d).replace(/"/g, "") + '">' + d.rank + "º/" + d.n + (d.dif != null ? " · " + (d.dif > 0 ? "+" : "") + Math.round(d.dif) + "%" : "") + "</span><br><span class='muted'>vs " + d.posN + " · " + d.etiqueta + "</span>";
  }
  $("estadoDatos").textContent = "Datos de la web: " + IDX.updated.replace("T", " ") + " · " + IDX.players.length + " jugadores";

  // Índice de nombres
  var dl = $("listaJug");
  IDX.players.forEach(function (p) {
    var k = V.norm(p.n);
    porNombre[k] = p;
    var partes = k.split(" "), ap = partes.slice(1).join(" ");
    (porApellido[ap] = porApellido[ap] || []).push(p);
    var o = document.createElement("option"); o.value = p.n; o.label = p.t; dl.appendChild(o);
  });
  Object.keys(V.MERCADOS).forEach(function (m) {
    [$("fMer")].forEach(function (s) {
      var o = document.createElement("option"); o.value = m; o.textContent = V.MERCADOS[m].n; s.appendChild(o);
    });
  });

  function buscarJugador(nombre) {
    var k = V.norm(nombre);
    if (porNombre[k]) return porNombre[k];
    var partes = k.split(" "), ap = partes.slice(1).join(" ");
    var c = porApellido[ap];
    if (c && c.length === 1) return c[0];
    if (c) { var ini = partes[0][0]; var f = c.filter(function (p) { return V.norm(p.n)[0] === ini; }); if (f.length === 1) return f[0]; }
    // coincidencia parcial
    var lista = IDX.players.filter(function (p) { return V.norm(p.n).indexOf(k) >= 0; });
    return lista.length === 1 ? lista[0] : null;
  }

  function cargarJugador(id) {
    if (cache[id]) return cache[id];
    cache[id] = new Promise(function (ok, ko) {
      var s = document.createElement("script");
      s.src = "../data/players/" + id + ".js?v=" + encodeURIComponent(IDX.updated);
      s.onload = function () { var p = (window.__NBA_PLAYERS__ || {})[id]; p ? ok(p) : ko(new Error("Archivo vacío")); };
      s.onerror = function () { delete cache[id]; ko(new Error("No encuentro el archivo del jugador " + id)); };
      document.head.appendChild(s);
    });
    return cache[id];
  }

  // Próximo partido del equipo según el calendario de la web
  function proximo(equipo) {
    if (!SCH) return null;
    var ahora = Date.now() - 3 * 3600e3;
    for (var i = 0; i < SCH.games.length; i++) {
      var g = SCH.games[i];
      if (g.st === 3 || new Date(g.utc).getTime() < ahora) continue;
      if (g.h.t === equipo) return { rival: g.a.t, local: 1, fecha: g.d };
      if (g.a.t === equipo) return { rival: g.h.t, local: 0, fecha: g.d };
    }
    return null;
  }

  function analizarPick(e) {
    var jp = buscarJugador(e.jugador);
    if (!jp) return Promise.reject(new Error("No encuentro al jugador «" + e.jugador + "»"));
    var mer = V.ALIAS[V.norm(e.mercado).replace(/ /g, "")] || e.mercado;
    if (!V.MERCADOS[mer]) return Promise.reject(new Error("Mercado desconocido «" + e.mercado + "»"));
    return cargarJugador(jp.id).then(function (pj) {
      var px = proximo(jp.t) || {};
      var rival = e.rival || px.rival || "";
      var local = e.local === 0 || e.local === 1 ? e.local : (px.local != null ? px.local : null);
      var pM = e.pMercado != null ? e.pMercado : null;
      if (pM == null && e.cuota && e.cuota2) {
        var pOv = V.sinMargen(e.cuota, e.cuota2); pM = pOv; // ya es la del lado elegido
      }
      var r = V.analizar(pj, {
        mercado: mer, linea: e.linea, lado: e.lado, cuota: e.cuota, casa: e.casa,
        rival: rival, local: local, pMercado: pM, pesoMercado: e.pesoMercado, temporada: IDX.season
      });
      r.id = jp.id; r.fechaPartido = px.fecha || ""; r.creado = new Date().toISOString().slice(0, 16);
      return ponDefensa(r, jp);
    });
  }

  // ---------- 1 · un pick ----------
  $("fJug").addEventListener("change", function () {
    var jp = buscarJugador(this.value); if (!jp) return;
    var px = proximo(jp.t);
    $("fRiv").placeholder = px ? px.rival : "—";
  });
  $("bAnal").addEventListener("click", function () {
    $("errUno").textContent = "";
    var loc = $("fLoc").value;
    var e = {
      jugador: $("fJug").value, mercado: $("fMer").value, linea: parseFloat($("fLin").value),
      lado: $("fLado").value, cuota: parseFloat($("fCuo").value) || null, cuota2: parseFloat($("fCuo2").value) || null,
      casa: $("fCasa").value, rival: $("fRiv").value.trim().toUpperCase(), local: loc === "" ? null : +loc
    };
    if (!e.jugador || isNaN(e.linea)) { $("errUno").textContent = "Pon al menos jugador y línea."; return; }
    analizarPick(e).then(function (r) { picks.unshift(r); guardar(); pintar(); })
      .catch(function (er) { $("errUno").textContent = er.message; });
  });

  // ---------- 2 · lista ----------
  $("bLista").addEventListener("click", function () {
    $("errLista").textContent = "";
    var lineas = $("fLista").value.split(/\r?\n/).map(function (l) { return l.trim(); }).filter(Boolean);
    var errores = [], tareas = lineas.map(function (l, i) {
      var c = l.split(/\t|;/).map(function (x) { return x.trim(); });
      if (c.length < 3 || /^jugador$/i.test(c[0])) return Promise.resolve(null);
      var lado = /^(u|under|menos|-)/i.test(c[3] || "") ? "under" : "over";
      var e = { jugador: c[0], mercado: c[1], linea: parseFloat(String(c[2]).replace(",", ".")), lado: lado,
        cuota: parseFloat(String(c[4] || "").replace(",", ".")) || null, casa: c[5] || "" };
      return analizarPick(e).catch(function (er) { errores.push("Línea " + (i + 1) + ": " + er.message); return null; });
    });
    Promise.all(tareas).then(function (rs) {
      rs.filter(Boolean).reverse().forEach(function (r) { picks.unshift(r); });
      guardar(); pintar();
      $("errLista").textContent = errores.join("\n");
    });
  });

  // ---------- Tabla de picks ----------
  function hr(t) {
    if (!t || !t.n) return '<span class="muted">—</span>';
    var cls = t.p >= 0.7 ? "hi" : t.p <= 0.4 ? "lo" : "";
    return '<span class="hr ' + cls + '">' + t.h + "/" + t.n + "</span>";
  }
  function pct(x) { return x == null ? "—" : (x * 100).toFixed(0) + "%"; }
  function barras(r) {
    var mx = Math.max.apply(null, r.ultimos.concat([r.linea])) || 1;
    return '<span class="bars" title="' + r.ultimos.join(", ") + '">' + r.ultimos.map(function (v) {
      var ok = r.lado === "over" ? v > r.linea : v < r.linea;
      return '<i style="height:' + Math.max(2, 22 * v / mx) + "px;background:" + (ok ? "#2ea043" : "#da3633") + '"></i>';
    }).join("") + "</span>";
  }
  function claseV(v) { return v === "VALOR" ? "v-VALOR" : v === "VALOR?" ? "v-VALORq" : v === "Justo" ? "v-Justo" : v === "Sin valor" ? "v-Sin" : ""; }
  function ladoTxt(r) { return (r.lado === "over" ? "+" : "−") + r.linea; }

  function pintar() {
    var f = $("fFiltro").value;
    var lista = picks.filter(function (r) { return !f || (r.ev != null && r.ev >= 0.05); });
    $("nPicks").textContent = "— " + picks.length + " guardados";
    var h = "<tr><th>Jugador</th><th>Mercado</th><th>Línea</th><th>Cuota</th><th>Casa</th><th>Rival</th><th>L5</th><th>L10</th><th>L20</th><th>Temp.</th><th>vs rival</th><th>Defensa rival</th><th>Loc/Vis</th><th>Últimos 10</th><th>Media L10</th><th>Prob.</th><th>Mercado</th><th>Cuota justa</th><th>EV</th><th>Stake</th><th>Veredicto</th><th>Avisos</th><th></th></tr>";
    lista.forEach(function (r) {
      var i = picks.indexOf(r);
      h += "<tr><td><b>" + r.jugador + "</b> <span class='muted'>" + r.equipo + "</span></td><td>" + r.mercadoN + "</td><td>" + ladoTxt(r) + "</td><td>" + (r.cuota ? r.cuota.toFixed(2) : "—") + "</td><td>" + (r.casa || "") + "</td><td>" + (r.rival ? (r.local === 1 ? "vs " : r.local === 0 ? "@ " : "") + r.rival : "—") + "</td>" +
        "<td>" + hr(r.L5) + "</td><td>" + hr(r.L10) + "</td><td>" + hr(r.L20) + "</td><td>" + hr(r.T) + "</td><td>" + hr(r.H2H) + "</td><td>" + dvpCelda(r) + "</td><td>" + hr(r.LV) + "</td>" +
        "<td>" + barras(r) + "</td><td>" + (r.media10 != null ? r.media10.toFixed(1) : "—") + "</td><td><b>" + pct(r.pFinal) + "</b><br><span class='muted' title='solo datos'>" + pct(r.pStats) + " datos</span></td><td>" + pct(r.pMercado) + "</td>" +
        "<td>" + r.cuotaJusta.toFixed(2) + "</td><td>" + (r.ev != null ? (r.ev >= 0 ? "+" : "") + (r.ev * 100).toFixed(1) + "%" : "—") + "</td><td>" + (r.stake ? r.stake + "u" : "—") + "</td>" +
        "<td><span class='pill " + claseV(r.veredicto) + "'>" + r.veredicto + "</span></td><td class='av'>" + (r.avisos || []).join("<br>") + "</td>" +
        "<td><button class='mini sec' data-tg='" + i + "'>Telegram</button> <button class='mini sec' data-del='" + i + "'>✕</button></td></tr>";
    });
    $("tPicks").innerHTML = lista.length ? h : "<tr><td class='muted'>Aún no hay picks. Analiza uno arriba.</td></tr>";
  }
  $("fFiltro").addEventListener("change", pintar);
  $("tPicks").addEventListener("click", function (ev) {
    var t = ev.target;
    if (t.dataset.del != null) { picks.splice(+t.dataset.del, 1); guardar(); pintar(); }
    if (t.dataset.tg != null) copiar(textoTelegram(picks[+t.dataset.tg]));
  });

  function textoTelegram(r) {
    var lado = r.lado === "over" ? "Más de" : "Menos de";
    var l = ["🏀 " + r.jugador + " — " + lado + " " + r.linea + " " + r.mercadoN.toLowerCase() + (r.cuota ? " @" + r.cuota.toFixed(2) : "") + (r.casa ? " (" + r.casa + ")" : "")];
    if (r.partido) l.push("🆚 " + r.partido);
    else if (r.rival) l.push("🆚 " + (r.local === 0 ? "@ " : "vs ") + r.rival);
    var s = "📊 L5 " + r.L5.h + "/" + r.L5.n + " · L10 " + r.L10.h + "/" + r.L10.n + " · L20 " + r.L20.h + "/" + r.L20.n;
    if (r.H2H && r.H2H.n) s += " · vs " + r.rival + " " + r.H2H.h + "/" + r.H2H.n;
    l.push(s);
    if (r.dvp && DV) l.push("🛡️ " + DV.texto(r.dvp));
    l.push("📈 Media últimos 10: " + (r.media10 != null ? r.media10.toFixed(1) : "—"));
    if (r.ev != null) l.push("🎯 Prob. " + pct(r.pFinal) + " · Cuota justa " + r.cuotaJusta.toFixed(2) + " · EV " + (r.ev >= 0 ? "+" : "") + (r.ev * 100).toFixed(1) + "%");
    if (r.stake) l.push("💰 Stake " + r.stake + "u");
    l.push("#NBALAB +18 juega con responsabilidad");
    return l.join("\n");
  }
  function copiar(txt) {
    var ok = function () { var t = $("toast"); t.style.display = "block"; setTimeout(function () { t.style.display = "none"; }, 1400); };
    if (navigator.clipboard) navigator.clipboard.writeText(txt).then(ok, function () { prompt("Copia el texto:", txt); });
    else prompt("Copia el texto:", txt);
  }

  $("bCsv").addEventListener("click", function () {
    var cab = ["creado", "fecha_partido", "jugador", "equipo", "rival", "local", "mercado", "lado", "linea", "cuota", "casa", "L5", "L10", "L20", "temp", "vs_rival", "prob_final", "prob_datos", "prob_mercado", "cuota_justa", "ev", "stake", "veredicto", "defensa_rival"];
    var f = function (t) { return t && t.n ? t.h + "/" + t.n : ""; };
    var filas = picks.map(function (r) {
      return [r.creado, r.fechaPartido, r.jugador, r.equipo, r.rival, r.local, r.mercado, r.lado, r.linea, r.cuota, r.casa, f(r.L5), f(r.L10), f(r.L20), f(r.T), f(r.H2H),
        r.pFinal && r.pFinal.toFixed(3), r.pStats && r.pStats.toFixed(3), r.pMercado != null ? r.pMercado.toFixed(3) : "", r.cuotaJusta.toFixed(2), r.ev != null ? r.ev.toFixed(3) : "", r.stake || "", r.veredicto, r.dvp ? r.dvp.rank + "/" + r.dvp.n + " vs " + r.dvp.posN : ""]
        .map(function (x) { return x == null ? "" : String(x).replace(/;/g, ","); }).join(";");
    });
    var blob = new Blob(["\ufeff" + cab.join(";") + "\n" + filas.join("\n")], { type: "text/csv;charset=utf-8" });
    var a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "picks_valor.csv"; a.click();
  });
  $("bBorrar").addEventListener("click", function () { if (confirm("¿Borrar todos los picks guardados?")) { picks = []; guardar(); pintar(); } });

  function guardar() { try { localStorage.setItem(CLAVE, JSON.stringify(picks.slice(0, 500))); } catch (e) {} }
  function cargar() { try { return JSON.parse(localStorage.getItem(CLAVE)) || []; } catch (e) { return []; } }

  // ---------- 🔥 Top de picks con valor (cuotas de Bet365 / Winamax) ----------
  var CAS = window.__CUOTAS_CASAS__, filasTop = [], visibles = [];
  var PESO_MERCADO = 0.35, MARGEN_ESC = 1.07;
  function iniciarTop() {
    if (!CAS || !CAS.lineas || !CAS.lineas.length) {
      $("tTop").innerHTML = "<tr><td class='muted'>Sin cuotas. Haz doble clic en <b>descargar_cuotas.bat</b> (mejor por la tarde, cuando las casas ya han sacado los props).</td></tr>";
      return;
    }
    var pet = CAS.peticiones || {};
    $("estadoCuotas").textContent = "Cuotas: " + CAS.updated + (pet.limite ? " · API " + pet.usadas + "/" + pet.limite + " este mes" : "");
    $("topInfo").textContent = "— " + Object.keys(CAS.casas).map(function (c) { return c + " " + CAS.casas[c]; }).join(" · ") + " cuotas · " + CAS.partidos.length + " partidos · actualizado " + CAS.updated;
    var P = {};
    CAS.partidos.forEach(function (p) {
      P[p.id] = p;
      var o = document.createElement("option"); o.value = p.id; o.textContent = p.a + " @ " + p.h; $("tPar").appendChild(o);
    });
    Object.keys(CAS.casas).forEach(function (c) { var o = document.createElement("option"); o.value = c; o.textContent = c; $("tCasa").appendChild(o); });
    Object.keys(V.MERCADOS).forEach(function (m) { var o = document.createElement("option"); o.value = m; o.textContent = V.MERCADOS[m].n; $("tMer").appendChild(o); });

    $("tTop").innerHTML = "<tr><td class='muted'>Analizando " + CAS.lineas.length + " cuotas con los datos de la web…</td></tr>";
    // Agrupa por jugador para cargar cada archivo una sola vez
    var porJug = {}, sinDatos = {};
    CAS.lineas.forEach(function (L) {
      var jp = buscarJugador(L[2]);
      if (!jp) { sinDatos[L[2]] = 1; return; }
      (porJug[jp.id] = porJug[jp.id] || { jp: jp, l: [] }).l.push(L);
    });
    var tareas = Object.keys(porJug).map(function (id) {
      var g = porJug[id];
      return cargarJugador(g.jp.id).then(function (pj) {
        g.l.forEach(function (L) {
          var pa = P[L[0]] || {};
          var equipoOk = !pa.h || g.jp.t === pa.h || g.jp.t === pa.a;
          var rival = g.jp.t === pa.h ? pa.a : g.jp.t === pa.a ? pa.h : "";
          var local = g.jp.t === pa.h ? 1 : g.jp.t === pa.a ? 0 : null;
          if (L[6] && L[7]) { var sm = 1 / L[6] + 1 / L[7]; if (sm < 1 || sm > 1.25) return; } // dato incoherente
          if (L[5] === "Winamax" && L[3] === "blk") return;
          var pOver = L[6] && L[7] ? V.sinMargen(L[6], L[7]) : null;
          [["over", L[6]], ["under", L[7]]].forEach(function (s) {
            if (!s[1]) return;
            var r = V.analizar(pj, {
              mercado: L[3], linea: L[4], lado: s[0], cuota: s[1], casa: L[5], rival: rival, local: local,
              // Sin el lado contrario: probabilidad de la casa estimada quitando un margen típico del 7 %
              pMercado: pOver == null ? Math.min(0.97, 1 / (s[1] * MARGEN_ESC)) : (s[0] === "over" ? pOver : 1 - pOver),
              pesoMercado: PESO_MERCADO, temporada: IDX.season
            });
            if (r.error) return;
            if (!equipoOk) r.avisos.push("La casa lo pone en " + pa.a + " @ " + pa.h + " y la web en " + g.jp.t + " (¿traspaso?)");
            r.id = g.jp.id; r.partido = pa.a ? pa.a + " @ " + pa.h : ""; r.inicio = pa.inicio || ""; r.partidoId = L[0]; r.principal = L[8];
            r.fechaPartido = pa.inicio ? pa.inicio.slice(0, 10) : "";
            r.escalera = !L[7] && s[0] === "over";
            filasTop.push(ponDefensa(r, g.jp));
          });
        });
      }).catch(function () {});
    });
    Promise.all(tareas).then(function () {
      var nSin = Object.keys(sinDatos).length;
      if (nSin) $("topInfo").textContent += " · " + nSin + " jugadores sin datos en la web";
      pintarTop();
    });
  }

  // Modo "Equilibrio": nota 0-100 que mezcla acierto (60), EV (20) y defensa rival (20), con castigo por avisos graves.
  function notaEq(r) {
    var rate = function (t) { return t && t.n ? t.h / t.n : 0; };
    var acierto = 0.25 * rate(r.L5) + 0.45 * rate(r.L10) + 0.30 * rate(r.L20);
    var n = acierto * 60 + Math.min(Math.max(r.ev, 0), 0.25) / 0.25 * 20 + ((r.dvp ? r.dvp.nivel : 0) + 2) / 4 * 20;
    r.avisos.forEach(function (a) { if (/discrepan|bajando|lesión/.test(a)) n -= 10; });
    return Math.round(Math.max(0, Math.min(100, n)));
  }

  function pintarTop() {
    var f = {
      casa: $("tCasa").value, mer: $("tMer").value, par: $("tPar").value, lado: $("tLado").value,
      cmin: +$("tCmin").value || 1, cmax: +$("tCmax").value || 99, ev: (+$("tEv").value || 0) / 100,
      prob: (+$("tProb").value || 0) / 100, ming: +$("tMinG").value || 0, una: $("tUna").value === "1", stat: $("tUna").value === "2", sinAv: $("tAv").value === "1", def: $("tDef").value
    };
    var eq = $("tModo").value === "eq";
    var l = filasTop.filter(function (r) {
      if (eq && !(r.ev > 0 && r.L5.n >= 5 && r.L5.h >= 4 && r.L10.n >= 10 && r.L10.h >= 8)) return false;
      return (!f.casa || r.casa === f.casa) && (!f.mer || r.mercado === f.mer) && (!f.par || r.partidoId === f.par) &&
        (!f.lado || r.lado === f.lado) && r.cuota >= f.cmin && r.cuota <= f.cmax && (eq || (r.ev >= f.ev && r.pFinal >= f.prob)) &&
        r.L20.n >= f.ming && (!f.sinAv || !r.avisos.length) &&
        (!f.def || (f.def === "fav" ? (r.dvp && r.dvp.nivel >= 1) : !(r.dvp && r.dvp.nivel < 0)));
    });
    if (eq) l = l.map(function (r) { var n = notaEq(r); return Object.assign({}, r, { nota: n, stake: n >= 75 ? 1 : n >= 65 ? 0.75 : 0.5 }); });
    l.sort(eq ? function (a, b) { return b.nota - a.nota || b.ev - a.ev; } : function (a, b) { return b.ev - a.ev; });
    if (f.una) { // la mejor línea por jugador + mercado + lado
      var vistos = {};
      l = l.filter(function (r) { var k = r.id + "|" + r.mercado + "|" + r.lado; if (vistos[k]) return false; vistos[k] = 1; return true; });
    }
    if (f.stat) { // una sola apuesta por jugador y estadística: si comparten stat (pts y pts+ast), solo la de más nota
      var COMP = { pts: "p", reb: "r", ast: "a", pra: "pra", pr: "pr", pa: "pa", ra: "ra", stl: "s", blk: "b", sb: "sb", fg3m: "3", tov: "t" };
      var usadas = {};
      l = l.filter(function (r) {
        var c = (COMP[r.mercado] || r.mercado).split(""), u = usadas[r.id] || (usadas[r.id] = {});
        if (c.some(function (x) { return u[x]; })) return false;
        c.forEach(function (x) { u[x] = 1; }); return true;
      });
    }
    visibles = l.slice(0, 150);
    var h = "<tr><th title='Marca los picks que quieres subir a la web'>✔</th><th>#</th><th>Jugador</th><th>Partido</th><th>Pick</th><th>Casa</th><th>Cuota</th><th>L5</th><th>L10</th><th>L20</th><th>Temp.</th><th>vs rival</th><th>Defensa rival</th><th>Últimos 10</th><th>Media L10</th><th>Prob.</th><th>Cuota justa</th><th>EV</th>" + (eq ? "<th>Nota</th>" : "") + "<th>Stake</th><th>Avisos</th><th></th></tr>";
    visibles.forEach(function (r, i) {
      var mk = marcados && marcados[kSel(r)];
      h += "<tr" + (mk ? " style='background:rgba(46,160,67,.12)'" : "") + "><td><input type='checkbox' data-tsel='" + i + "'" + (mk ? " checked" : "") + "></td><td class='muted'>" + (i + 1) + "</td><td><b>" + r.jugador + "</b> <span class='muted'>" + r.equipo + "</span></td><td class='muted'>" + r.partido + "</td>" +
        "<td>" + (r.lado === "over" ? "Más de " : "Menos de ") + (mk ? "<input type='number' step='0.5' data-tlin='" + i + "' value='" + mk.r.linea + "' style='width:62px'>" : r.linea) + " " + r.mercadoN.toLowerCase() + (r.principal ? " <span class='muted'>(principal)</span>" : "") + "</td>" +
        "<td>" + r.casa + "</td><td>" + (mk ? "<input type='number' step='0.01' min='1.01' data-tcuo='" + i + "' value='" + (+mk.r.cuota).toFixed(2) + "' style='width:66px'>" : "<b>" + r.cuota.toFixed(2) + "</b>") + "</td>" +
        "<td>" + hr(r.L5) + "</td><td>" + hr(r.L10) + "</td><td>" + hr(r.L20) + "</td><td>" + hr(r.T) + "</td><td>" + hr(r.H2H) + "</td><td>" + dvpCelda(r) + "</td><td>" + barras(r) + "</td>" +
        "<td>" + (r.media10 != null ? r.media10.toFixed(1) : "—") + "</td><td><b>" + pct(r.pFinal) + "</b>" + (r.pMercado != null ? "<br><span class='muted'>casa " + pct(r.pMercado) + (r.escalera ? "*" : "") + "</span>" : "") + "</td>" +
        "<td>" + r.cuotaJusta.toFixed(2) + "</td><td><span class='pill " + (r.ev >= 0.1 ? "v-VALOR" : r.ev >= 0.05 ? "v-VALORq" : "v-Justo") + "'>" + (r.ev >= 0 ? "+" : "") + (r.ev * 100).toFixed(1) + "%</span></td>" +
        (eq ? "<td><span class='pill " + (r.nota >= 75 ? "v-VALOR" : r.nota >= 65 ? "v-VALORq" : "v-Justo") + "'>" + r.nota + "</span></td>" : "") +
        "<td>" + (mk ? "<input type='number' step='0.25' min='0.25' data-tstk='" + i + "' value='" + mk.s + "' style='width:58px'>u" : (r.stake ? r.stake + "u" : "—")) + "</td><td class='av'>" + r.avisos.join("<br>") + "</td>" +
        "<td><button class='mini sec' data-ttg='" + i + "'>Telegram</button> <button class='mini sec' data-tadd='" + i + "'>Guardar</button></td></tr>";
    });
    $("tTop").innerHTML = visibles.length ? h : "<tr><td class='muted'>Ningún pick cumple los filtros. Baja el EV mínimo o amplía las cuotas.</td></tr>";
  }
  ["tModo", "tCasa", "tMer", "tPar", "tLado", "tCmin", "tCmax", "tEv", "tProb", "tMinG", "tUna", "tAv", "tDef"].forEach(function (id) { $(id).addEventListener("change", pintarTop); });
  $("tTop").addEventListener("click", function (ev) {
    var t = ev.target;
    if (t.dataset.ttg != null) copiar(textoTelegram(visibles[+t.dataset.ttg]));
    if (t.dataset.tadd != null) {
      var c = JSON.parse(JSON.stringify(visibles[+t.dataset.tadd])); c.creado = new Date().toISOString().slice(0, 16);
      c.veredicto = c.ev >= 0.05 ? "VALOR" : c.ev >= 0 ? "Justo" : "Sin valor";
      picks.unshift(c); guardar(); pintar();
      var to = $("toast"); to.textContent = "Guardado en Mis picks"; to.style.display = "block"; setTimeout(function () { to.style.display = "none"; to.textContent = "Copiado"; }, 1400);
    }
  });
  // Texto corto para Telegram: pick, partido, L5, L10, cuota y stake
  function textoCorto(r, n) {
    var lado = r.lado === "over" ? "Más de" : "Menos de";
    return n + ". " + r.jugador + " " + lado + " " + r.linea + " " + r.mercadoN.toLowerCase() + " · L10 " + r.L10.h + "/" + r.L10.n + (stakeDe(r) ? " · " + stakeDe(r) + "u" : "");
  }
  $("tCopiar").addEventListener("click", function () {
    if (!visibles.length) return;
    var d = Math.max(1, Math.round(+$("tDesde").value || 1));
    var h = Math.min(visibles.length, Math.max(d, Math.round(+$("tHasta").value || 5)));
    var hoy = new Date(), fecha = ("0" + hoy.getDate()).slice(-2) + "/" + ("0" + (hoy.getMonth() + 1)).slice(-2);
    var sel = visibles.slice(d - 1, h);
    copiar((d === 1 ? "🔥 NBA Lab picks · " + fecha + "\n\n" : "") + sel.map(function (r, i) { return textoCorto(conCambios(r), d + i); }).join("\n") + "\n\n+18 · Juega con responsabilidad");
    var to = $("toast"); to.textContent = "Copiados picks " + d + " a " + h; to.style.display = "block"; setTimeout(function () { to.style.display = "none"; to.textContent = "Copiado"; }, 1600);
  });

  // Copiar para Twitter: bloques de 5 picks (uno por tweet), solo pick y stake
  var ABR = { pts: "pts", reb: "reb", ast: "ast", fg3m: "triples", stl: "robos", blk: "tapones", tov: "pérdidas", pra: "pts+reb+ast", pr: "pts+reb", pa: "pts+ast", ra: "reb+ast", sb: "robos+tapones" };
  $("tTwitter").addEventListener("click", function () {
    // Si hay picks marcados con ✔ se copian esos; si no, el rango desde/hasta
    var claves = Object.keys(marcados), conTicks = claves.length > 0, d, h, sel;
    if (conTicks) { d = 1; sel = claves.map(function (k) { return marcados[k].r; }); }
    else {
      if (!visibles.length) return;
      d = Math.max(1, Math.round(+$("tDesde").value || 1));
      h = Math.min(visibles.length, Math.max(d, Math.round(+$("tHasta").value || 5)));
      sel = visibles.slice(d - 1, h).map(conCambios);
    }
    var grupos = {}, orden = [];
    sel.forEach(function (r) {
      var k = r.partido || "Otros";
      if (!grupos[k]) { grupos[k] = { ini: r.inicio || "", l: [] }; orden.push(k); }
      grupos[k].l.push(r.jugador + " " + (r.lado === "over" ? "+" : "−") + r.linea + " " + (ABR[r.mercado] || r.mercadoN.toLowerCase()) + (r.cuota ? " · @" + (+r.cuota).toFixed(2) : "") + (stakeDe(r) ? " · " + stakeDe(r) + "u" : ""));
    });
    orden.sort(function (a, b) { return grupos[a].ini < grupos[b].ini ? -1 : grupos[a].ini > grupos[b].ini ? 1 : 0; });
    var hoy = new Date(), fecha = ("0" + hoy.getDate()).slice(-2) + "/" + ("0" + (hoy.getMonth() + 1)).slice(-2);
    var tweets = [], cur = d === 1 ? "🔥 NBA Lab picks · " + fecha : "";
    orden.forEach(function (k) {
      var b = "🏀 " + k + "\n" + grupos[k].l.join("\n");
      if (cur && cur.length + 2 + b.length > 270) { tweets.push(cur); cur = b; }
      else cur = cur ? cur + "\n\n" + b : b;
    });
    if (cur) tweets.push(cur);
    copiar(tweets.join("\n\n———\n\n"));
    var to = $("toast"); to.textContent = tweets.length + " tweet" + (tweets.length > 1 ? "s" : "") + " copiados" + (conTicks ? " (" + sel.length + " marcados)" : ""); to.style.display = "block"; setTimeout(function () { to.style.display = "none"; to.textContent = "Copiado"; }, 1600);
  });

  // ===== Botones del PC: ejecutar cuotas, corregir picks y subir picks marcados =====
  var marcados = {};
  function kSel(r) { if (r.__k) return r.__k; return r.id + "|" + r.mercado + "|" + r.lado + "|" + r.linea + "|" + r.casa; }
  function conCambios(r) { var m = marcados && marcados[kSel(r)]; return m ? m.r : r; }
  function stakeDe(r) { var m = marcados && marcados[kSel(r)]; return m ? m.s : r.stake; }
  // Casa al subir: unders y overs de líneas que Bet365 no ofrece como escalón exacto (5+, 10+…) → Winamax
  var ESCALONES = { pts: [5], pa: [5], pr: [5], pra: [5], ra: [5], ast: [3, 5, 7, 10, 13, 15], reb: [3, 5, 7, 10, 13, 15] };
  function casaSubida(r) {
    if (["Winamax", "Codere", "DAZN Bet", "Betfair Sportsbook"].indexOf(r.casa) !== -1) return r.casa;
    if (r.casa === "PAF") return r.casa;
    if (r.lado === "under") return "Winamax";
    var esc = ESCALONES[r.mercado];
    if (!esc) return r.casa;
    var n = r.linea + 0.5, exacta = esc.length === 1 ? (n % esc[0] === 0) : esc.indexOf(n) >= 0;
    return exacta ? r.casa : "Winamax";
  }
  function contarSel() { var n = Object.keys(marcados).length; if ($("nSel")) $("nSel").textContent = n; }

  // ---------- Pick a mano: nota del bot para una apuesta escrita a mano ----------
  (function () {
    if (!$("bMan")) return;
    Object.keys(V.MERCADOS).forEach(function (m) { var o = document.createElement("option"); o.value = m; o.textContent = V.MERCADOS[m].n; $("mMer").appendChild(o); });
    var ultimo = null;
    function stakePorNota(n) { return n >= 75 ? 1 : n >= 65 ? 0.75 : 0.5; }
    function pintarMan() {
      var r = ultimo; if (!r) return;
      var k = kSel(r), mk = marcados[k];
      var col = r.nota >= 75 ? "v-VALOR" : r.nota >= 65 ? "v-VALORq" : "v-Justo";
      $("mRes").innerHTML = "<div style='margin-top:10px;line-height:1.7'>" +
        "<span class='pill " + col + "' style='font-size:20px;padding:4px 12px'>Nota " + r.nota + "</span> " +
        (r.nota < 50 ? "<span class='muted'>(por debajo de 50: no entra)</span>" : r.nota < 60 ? "<span class='muted'>(50–59: opcional a 0.5u)</span>" : "") +
        "<br><b>" + r.jugador + "</b> " + (r.partido ? "· " + r.partido : "") + " · " + (r.lado === "over" ? "Más de " : "Menos de ") + r.linea + " " + r.mercadoN.toLowerCase() + " @" + r.cuota.toFixed(2) + " (" + r.casa + ")" +
        "<br>L5 " + hr(r.L5) + " · L10 " + hr(r.L10) + " · L20 " + hr(r.L20) + " · media L10 " + (r.media10 != null ? r.media10.toFixed(1) : "—") +
        " · prob. " + pct(r.pFinal) + " · cuota justa " + r.cuotaJusta.toFixed(2) + " · EV " + (r.ev != null ? (r.ev >= 0 ? "+" : "") + (r.ev * 100).toFixed(1) + "%" : "—") +
        "<br>Defensa rival: " + dvpCelda(r) + ((r.avisos || []).length ? "<br><span class='av'>⚠️ " + r.avisos.join(" · ") + "</span>" : "") +
        "<br><label style='display:inline-flex;gap:6px;align-items:center;margin-top:6px'><input type='checkbox' id='mTick'" + (mk ? " checked" : "") + "> ✔ Marcar para subir a la web</label>" +
        " &nbsp; Stake <select id='mStk'>" + [0.5, 0.75, 1].map(function (s) { return "<option" + ((mk ? mk.s : stakePorNota(r.nota)) === s ? " selected" : "") + ">" + s + "</option>"; }).join("") + "</select>u</div>";
    }
    $("bMan").addEventListener("click", function () {
      $("errMan").textContent = "";
      var e = { jugador: $("mJug").value, mercado: $("mMer").value, linea: parseFloat($("mLin").value), lado: $("mLado").value,
        cuota: parseFloat(String($("mCuo").value).replace(",", ".")), casa: $("mCasa").value, pesoMercado: PESO_MERCADO };
      if (!e.jugador || isNaN(e.linea) || !(e.cuota > 1)) { $("errMan").textContent = "Pon jugador, línea y cuota."; return; }
      var jp = buscarJugador(e.jugador);
      if (!jp) { $("errMan").textContent = "No encuentro al jugador «" + e.jugador + "»"; return; }
      var pa = CAS && CAS.partidos ? CAS.partidos.filter(function (p) { return p.a === jp.t || p.h === jp.t; })[0] : null;
      if (pa) { e.rival = pa.h === jp.t ? pa.a : pa.h; e.local = pa.h === jp.t ? 1 : 0; }
      // probabilidad del mercado: con las dos cuotas de la misma línea si las tenemos descargadas
      var L = CAS && CAS.lineas ? CAS.lineas.filter(function (x) { return x[3] === e.mercado && x[4] === e.linea && x[6] && x[7] && buscarJugador(x[2]) && buscarJugador(x[2]).id === jp.id; })[0] : null;
      if (L) { var po = V.sinMargen(L[6], L[7]); e.pMercado = e.lado === "over" ? po : 1 - po; }
      else e.pMercado = Math.min(0.97, 1 / (e.cuota * MARGEN_ESC));
      analizarPick(e).then(function (r) {
        if (r.error) throw new Error(r.error);
        r.casa = e.casa; r.cuota = e.cuota;
        if (pa) { r.partido = pa.a + " @ " + pa.h; r.inicio = pa.inicio || ""; r.fechaPartido = pa.inicio ? pa.inicio.slice(0, 10) : ""; }
        r.nota = notaEq(r); r.stake = stakePorNota(r.nota);
        ultimo = r; pintarMan();
      }).catch(function (er) { $("errMan").textContent = er.message; });
    });
    $("mRes").addEventListener("change", function (ev) {
      if (!ultimo) return;
      var k = kSel(ultimo), s = +$("mStk").value;
      if (ev.target.id === "mTick") {
        if (ev.target.checked) marcados[k] = { r: Object.assign(JSON.parse(JSON.stringify(ultimo)), { __k: k, stake: s }), s: s };
        else delete marcados[k];
        contarSel();
      }
      if (ev.target.id === "mStk" && marcados[k]) { marcados[k].s = s; marcados[k].r.stake = s; }
    });
  })();
  $("tTop").addEventListener("change", function (ev) {
    var t = ev.target;
    if (t.dataset.tsel != null) {
      var r = visibles[+t.dataset.tsel], k = kSel(r);
      if (t.checked) marcados[k] = { r: Object.assign(JSON.parse(JSON.stringify(r)), { __k: k }), s: r.stake || 0.5 }; else delete marcados[k];
      contarSel(); pintarTop();
    }
    if (t.dataset.tlin != null) { // línea cambiada a mano (solo para copiar y subir)
      var ml = marcados[kSel(visibles[+t.dataset.tlin])];
      if (ml && t.value !== "" && !isNaN(+t.value)) ml.r.linea = +t.value;
    }
    if (t.dataset.tcuo != null) { // cuota cambiada a mano
      var mc = marcados[kSel(visibles[+t.dataset.tcuo])];
      if (mc && +t.value > 1) mc.r.cuota = Math.round(+t.value * 100) / 100;
    }
    if (t.dataset.tstk != null) {
      var m = marcados[kSel(visibles[+t.dataset.tstk])];
      if (m) m.s = Math.max(0.25, Math.round((+t.value || m.s) * 100) / 100);
    }
  });
  var LOCAL = /^(127\.0\.0\.1|localhost)$/.test(location.hostname) && location.port === "8765";
  function estado(txt) { if ($("bEstado")) $("bEstado").innerHTML = txt; }
  function api(ruta, cuerpo) {
    return fetch(ruta, { method: "POST", headers: { "X-NBALAB": "1", "Content-Type": "application/json" }, body: JSON.stringify(cuerpo || {}) })
      .then(function (r) { return r.json(); });
  }
  function seguir(recargar) {
    var log = $("bLog"); if (log) log.style.display = "block";
    var t = setInterval(function () {
      fetch("/api/estado").then(function (r) { return r.json(); }).then(function (e) {
        if (log) { log.textContent = (e.log || []).join("\n"); log.scrollTop = log.scrollHeight; }
        if (e.activo) { estado("⏳ " + e.nombre + "…"); return; }
        clearInterval(t);
        var ok = e.codigo === 0;
        estado((ok ? "✅ " : "❌ ") + e.nombre + (ok ? " · terminado a las " + e.fin : " · ha fallado, mira el registro"));
        if (ok && recargar) { estado("✅ " + e.nombre + " · recargando el bot…"); setTimeout(function () { location.reload(); }, 1500); }
      }).catch(function () { clearInterval(t); estado("❌ Se ha cerrado el servidor del bot. Ábrelo otra vez con abrir_bot.bat"); });
    }, 1500);
  }
  function fueraPC(accion) {
    if (location.protocol === "file:") estado("⚠️ Para usar los botones abre el bot con <b>abrir_bot.bat</b> (no con doble clic en valor.html).");
    else if (accion === "cuotas") window.open("https://github.com/nba-lab/nba-lab.github.io/actions/workflows/cuotas.yml", "_blank");
    else estado("⚠️ Esto solo se puede hacer desde el bot del ordenador.");
  }
  function lanzarTarea(ruta, recargar) {
    api(ruta).then(function (j) { if (j.error) { estado("⚠️ " + j.error); return; } seguir(recargar); })
      .catch(function () { estado("❌ No encuentro el servidor del bot. Ábrelo con abrir_bot.bat"); });
  }
  function fechaPicks() { var d = new Date(); if (d.getHours() < 8) d.setDate(d.getDate() - 1); return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); }
  if ($("bCuotas")) $("bCuotas").addEventListener("click", function () {
    if (!LOCAL) return fueraPC("cuotas");
    estado("⏳ Descargando cuotas…"); lanzarTarea("/api/cuotas", true);
  });
  if ($("bCorregir")) $("bCorregir").addEventListener("click", function () {
    if (!LOCAL) return fueraPC("corregir");
    estado("⏳ Descargando stats y corrigiendo picks…"); lanzarTarea("/api/corregir", true);
  });
  if ($("bTodos")) $("bTodos").addEventListener("click", function () {
    if (!visibles.length) return;
    var todos = visibles.every(function (r) { return marcados[kSel(r)]; });
    visibles.forEach(function (r) { var k = kSel(r);
      if (todos) delete marcados[k]; else if (!marcados[k]) marcados[k] = { r: Object.assign(JSON.parse(JSON.stringify(r)), { __k: k }), s: r.stake || 0.5 }; });
    $("bTodos").textContent = todos ? "☑️ Marcar todos" : "✖️ Desmarcar todos";
    contarSel(); pintarTop();
  });
  function codAv(a) { var c = []; (a || []).forEach(function (x) { if (/discrepan/.test(x)) c.push("disc"); else if (/subiendo/.test(x)) c.push("min+"); else if (/bajando/.test(x)) c.push("min-"); else if (/lesi/.test(x)) c.push("les"); else if (/[Mm]uestra|Pocos/.test(x)) c.push("muestra"); else c.push("otro"); }); return c; }
  if ($("bSubir")) $("bSubir").addEventListener("click", function () {
    if (!LOCAL) return fueraPC("subir");
    var lista = Object.keys(marcados).map(function (k) { var m = marcados[k], r = m.r;
      return { f: fechaPicks(), partido: r.partido, p: r.jugador, pid: r.id, t: r.equipo, m: r.mercado, l: r.linea, lado: r.lado, c: r.cuota, casa: casaSubida(r), s: m.s, n: r.nota, av: codAv(r.avisos) }; });
    if (!lista.length) { estado("⚠️ Marca primero los picks con la casilla ✔ de la izquierda."); return; }
    if (!confirm("¿Subir " + lista.length + " picks a la web (" + fechaPicks() + ")?")) return;
    estado("⏳ Guardando picks…");
    api("/api/picks", { picks: lista }).then(function (j) {
      if (j.error) { estado("⚠️ " + j.error); return; }
      if (!j.nuevos) { estado("ℹ️ Esos picks ya estaban en la web" + (j.repetidos ? " (" + j.repetidos + " repetidos)" : "") + "."); return; }
      estado("⏳ Subiendo " + j.nuevos + " picks…" + (j.repetidos ? " (" + j.repetidos + " ya estaban)" : "")); seguir(false);
    }).catch(function () { estado("❌ No encuentro el servidor del bot. Ábrelo con abrir_bot.bat"); });
  });

  // Valores por defecto de los filtros (evita que el navegador recuerde los de antes al recargar)
  var DEF = { tCmin: "1.20", tCmax: "5.00", tEv: "5", tProb: "35", tMinG: "10" };
  Object.keys(DEF).forEach(function (id) { $(id).value = DEF[id]; });

  $("tGuia").addEventListener("click", function (ev) {
    var v = ev.target.dataset.pre; if (!v) return;
    v = v.split(",");
    $("tCmin").value = v[0]; $("tCmax").value = v[1]; $("tEv").value = v[2]; $("tProb").value = v[3];
    pintarTop();
  });

  pintar();
  iniciarTop();
})();
