# -*- coding: utf-8 -*-
"""
NBA LAB · Descarga de cuotas (bot de valor + web)

Descarga TODAS las cuotas de jugador NBA de Bet365 España y Winamax España
(OddsPapi, plan gratis) y crea:
  - `cuotas_casas.js`  -> lo lee valor.html (bot de valor, privado)
  - `nba-lab/data/cuotas.js` -> lo lee la web (cuotas en gráficos, escalera y escáner)
    y lo sube a GitHub.

Uso:
  python descargar_cuotas.py                 descarga ya todas las casas (manual: bot + web)
  python descargar_cuotas.py --casas bet365.es   solo esas casas (las demás se conservan)
  python descargar_cuotas.py --auto          lo usa la tarea de Windows cada 30 min (SOLO web, no toca el bot):
                                             solo descarga si toca un turno (13:00, 16:00, 21:00)
  python descargar_cuotas.py --sin-web       no publica en la web

Gasto: 1 petición por casa en cada descarga + 1 al día para mirar el contador.
Turnos: 13:00 solo Bet365 (Winamax aún no ha publicado) · 16:00 y 21:00 las dos.
= 5 + 1 peticiones al día ≈ 180 al mes (límite 250).
"""
import argparse
import configparser
import json
import re
import subprocess
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

NUBE = bool(os.environ.get("ODDSPAPI_KEY"))  # True cuando corre en GitHub Actions
AQUI = os.environ.get("NBALAB_AQUI") or os.path.dirname(os.path.abspath(__file__))
SALIDA = os.path.join(AQUI, "cuotas_casas.js")          # bot (solo se toca al descargar a mano)
SALIDA_AUTO = os.path.join(AQUI, "cuotas_auto.js")      # descargas automáticas (solo para la web)
CONFIG = os.path.join(AQUI, "config_valor.ini")
CACHE_MERCADOS = os.path.join(AQUI, "cache_mercados_v2.json")
CACHE_EQUIPOS = os.path.join(AQUI, "cache_equipos.json")
ESTADO = os.path.join(AQUI, "estado_cuotas.json")
WEB = os.environ.get("NBALAB_WEB") or os.path.normpath(os.path.join(AQUI, "..", "nba-lab"))
WEB_SALIDA = os.path.join(WEB, "data", "cuotas.js")
# Turnos automáticos (hora de España): (hora, casas o None = todas las de config)
TURNOS = [("13:00", ["bet365.es"]), ("16:00", None), ("21:00", None)]
BASE = "https://api.oddspapi.io/v4"
NBA_TORNEOS = "132,40401"  # NBA + NBA Cup
NOMBRE_CASA = {"paf.es": "PAF", "bet365.es": "Bet365", "winamax.es": "Winamax", "betfair.es": "Betfair", "betfair-ex": "Betfair Exchange"}

TIPOS = {  # marketType de OddsPapi -> mercado de la web
    "points": "pts", "rebounds": "reb", "assists": "ast", "3pointers": "fg3m", "3pointer": "fg3m",
    "ptsassreb": "pra", "ptsreb": "pr", "ptsass": "pa", "assreb": "ra",
    "steals": "stl", "blocks": "blk", "stlblo": "sb", "turnovers": "tov",
}

EQUIPOS = {
    "Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BKN", "Charlotte Hornets": "CHA",
    "Chicago Bulls": "CHI", "Cleveland Cavaliers": "CLE", "Dallas Mavericks": "DAL", "Denver Nuggets": "DEN",
    "Detroit Pistons": "DET", "Golden State Warriors": "GSW", "Houston Rockets": "HOU", "Indiana Pacers": "IND",
    "Los Angeles Clippers": "LAC", "LA Clippers": "LAC", "Los Angeles Lakers": "LAL", "Memphis Grizzlies": "MEM",
    "Miami Heat": "MIA", "Milwaukee Bucks": "MIL", "Minnesota Timberwolves": "MIN", "New Orleans Pelicans": "NOP",
    "New York Knicks": "NYK", "Oklahoma City Thunder": "OKC", "Orlando Magic": "ORL", "Philadelphia 76ers": "PHI",
    "Phoenix Suns": "PHX", "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC", "San Antonio Spurs": "SAS",
    "Toronto Raptors": "TOR", "Utah Jazz": "UTA", "Washington Wizards": "WAS",
}


def log(msg):
    print(msg, flush=True)


def leer_config():
    if NUBE:
        return {"key": os.environ["ODDSPAPI_KEY"].strip(), "casas": ["bet365.es", "winamax.es", "paf.es"],
                "horas": 30, "reserva": 10, "web": True}
    if not os.path.exists(CONFIG):
        log("No existe config_valor.ini (copia config_valor.ejemplo.ini y pon tu API key).")
        sys.exit(1)
    cp = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
    cp.read(CONFIG, encoding="utf-8")
    s = cp["oddspapi"]
    key = s.get("api_key", "").strip()
    if not key or key.startswith("PEGA"):
        log("Falta la api_key en config_valor.ini")
        sys.exit(1)
    return {
        "key": key,
        "casas": [c.strip() for c in s.get("casas", "bet365.es,winamax.es,paf.es").split(",") if c.strip()],
        "horas": s.getint("horas", 30),
        "reserva": s.getint("peticiones_reserva", 10),
        "web": cp.get("web", "publicar", fallback="si").strip().lower() not in ("no", "0", "false"),
    }


_ultima = [0.0]


def get(path, params):
    # La API pide ~1 s entre peticiones
    espera = 1.2 - (time.time() - _ultima[0])
    if espera > 0:
        time.sleep(espera)
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "nba-lab-valor/2.0", "Accept": "application/json"})
    for intento in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                _ultima[0] = time.time()
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            _ultima[0] = time.time()
            cuerpo = e.read().decode("utf-8", "ignore")
            try:
                err = json.loads(cuerpo).get("error", {})
            except ValueError:
                err = {}
            if e.code == 429 and intento < 3:
                ms = err.get("retryMs") or 1500
                time.sleep(ms / 1000.0 + 0.3)
                continue
            if e.code in (401, 403):
                log("La API rechaza la clave (%s). Revisa api_key en config_valor.ini." % e.code)
                sys.exit(1)
            return {"_error": err.get("code") or ("HTTP %s" % e.code), "_msg": err.get("message") or cuerpo[:200]}
        except urllib.error.URLError as e:
            if intento < 3:
                time.sleep(3)
                continue
            log("Sin conexión con la API: %s" % e)
            sys.exit(1)


def cache(path, dias, cargar):
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < dias * 86400:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    datos = cargar()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False)
    return datos


def cargar_mercados(key):
    log("Descargando la lista de mercados (la primera vez y cada 15 días)...")
    data = get("/markets", {"sportId": 11, "apiKey": key})
    if isinstance(data, dict) and data.get("_error"):
        log("No pude leer los mercados: %s" % data.get("_msg"))
        sys.exit(1)
    out = {}
    for m in data:
        # Solo partido completo (period "result"); fuera 1er cuarto ("p1"), mitades, etc.
        if not m.get("playerProp") or m.get("period") != "result":
            continue
        out[str(m["marketId"])] = {
            "t": m.get("marketType", ""), "h": m.get("handicap"),
            "o": {str(o["outcomeId"]): o["outcomeName"] for o in m.get("outcomes", [])},
        }
    return out


def cargar_equipos(key):
    log("Descargando la lista de equipos (la primera vez y cada 30 días)...")
    data = get("/participants", {"sportId": 11, "apiKey": key})
    if isinstance(data, dict) and data.get("_error"):
        return {}
    if isinstance(data, list):
        return {str(p.get("participantId")): p.get("participantName") or p.get("name") for p in data}
    return {str(k): v for k, v in data.items()}


def nombre_normal(n):
    # "Oubre Jr., Kelly" -> "Kelly Oubre Jr."
    if n and "," in n:
        ap, nom = n.split(",", 1)
        return (nom.strip() + " " + ap.strip()).strip()
    return n or ""


def mercado_de(tipo):
    # playertotals-points = Más/Menos X.5  |  players-points = escalera "25+"
    if tipo.startswith("playertotals-"):
        return "ou", TIPOS.get(tipo.split("-", 1)[1])
    if tipo.startswith("players-"):
        return "plus", TIPOS.get(tipo.split("-", 1)[1])
    return None, None


def procesar(fixtures, casa, mercados, equipos, lineas, partidos, limite_inicio):
    n = 0
    ahora = datetime.now(timezone.utc)
    for fx in fixtures:
        if fx.get("statusId", 0) != 0:
            continue
        try:
            inicio = datetime.fromisoformat(fx["startTime"].replace("Z", "+00:00"))
        except Exception:
            continue
        if inicio < ahora - timedelta(minutes=5) or inicio > limite_inicio:
            continue
        local = equipos.get(str(fx.get("participant1Id")), "")
        visit = equipos.get(str(fx.get("participant2Id")), "")
        fid = fx["fixtureId"]
        if fid not in partidos:
            partidos[fid] = {"id": fid, "h": EQUIPOS.get(local, local), "a": EQUIPOS.get(visit, visit),
                             "inicio": fx["startTime"]}
        bo = (fx.get("bookmakerOdds") or {}).get(casa) or {}
        if bo.get("suspended"):
            continue
        for mid, mm in (bo.get("markets") or {}).items():
            d = mercados.get(str(mid))
            if not d or mm.get("marketActive") is False:
                continue
            clase, mer = mercado_de(d["t"])
            if not mer:
                continue
            for oid, oc in (mm.get("outcomes") or {}).items():
                nombre_out = d["o"].get(str(oid), "")
                if clase == "ou":
                    if d["h"] is None:
                        continue
                    linea = float(d["h"])
                    low = nombre_out.lower()
                    lado = "over" if low.startswith("over") else "under" if low.startswith("under") else None
                else:  # "25+" = Más de 24.5
                    if not nombre_out.endswith("+"):
                        continue
                    try:
                        linea = float(nombre_out[:-1]) - 0.5
                    except ValueError:
                        continue
                    lado = "over"
                if lado is None:
                    continue
                for pid, p in (oc.get("players") or {}).items():
                    if pid == "0" or not p.get("active") or not p.get("price"):
                        continue
                    precio = float(p["price"])
                    if precio <= 1.01:
                        continue
                    k = (fid, pid, mer, linea, casa)
                    L = lineas.get(k)
                    if L is None:
                        L = lineas[k] = {"f": fid, "pid": pid, "j": nombre_normal(p.get("playerName")), "m": mer,
                                         "l": linea, "c": NOMBRE_CASA.get(casa, casa), "o": None, "u": None, "p": 0}
                    campo = "o" if lado == "over" else "u"
                    if L[campo] is None or precio > L[campo]:
                        L[campo] = precio
                    if p.get("mainLine"):
                        L["p"] = 1
                    n += 1
    return n


# --------------------------------------------------------------------------- estado / turnos
def leer_estado():
    try:
        with open(ESTADO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def guardar_estado(e):
    with open(ESTADO, "w", encoding="utf-8") as f:
        json.dump(e, f, ensure_ascii=False, indent=1)


def jornada(ahora):
    """Las madrugadas (hasta las 06:00) cuentan como el día anterior: son los partidos de esa noche."""
    return (ahora - timedelta(hours=6)).strftime("%Y-%m-%d")


def turno_pendiente(ahora, estado):
    """Devuelve (índice, casas) del turno que toca ahora, o None."""
    m = ((ahora.hour - 6) % 24) * 60 + ahora.minute  # minutos desde las 06:00
    hechos = estado.get("turnos", {}).get(jornada(ahora), [])
    toca = None
    for i, (hora, casas) in enumerate(TURNOS):
        hh, mm = map(int, hora.split(":"))
        if m >= ((hh - 6) % 24) * 60 + mm:
            toca = i
    if toca is None or toca in hechos:
        return None
    return toca, TURNOS[toca][1]


def marcar_turno(ahora, estado, i):
    t = estado.setdefault("turnos", {})
    dia = jornada(ahora)
    t[dia] = sorted(set(t.get(dia, []) + list(range(i + 1))))  # este y los anteriores ya no hacen falta
    for d in sorted(t)[:-3]:
        del t[d]


def hay_partidos(horas):
    """Mira el calendario de la web: ¿hay partidos NBA en las próximas horas? (no gasta peticiones)"""
    try:
        with open(os.path.join(WEB, "data", "schedule.js"), encoding="utf-8") as f:
            txt = f.read()
        sch = json.loads(txt[txt.index("{"):txt.rstrip().rstrip(";").rfind("}") + 1])
    except (OSError, ValueError):
        return True  # si no puedo saberlo, descargo
    ahora = datetime.now(timezone.utc)
    for g in sch.get("games", []):
        try:
            t = datetime.fromisoformat(g["utc"].replace("Z", "+00:00"))
        except Exception:
            continue
        if g.get("st") != 3 and ahora - timedelta(minutes=5) < t < ahora + timedelta(hours=horas):
            return True
    return False


def contador(cfg, estado, ahora):
    """Peticiones usadas. Se pregunta a la API una vez al día; el resto del día se suma lo que gastamos."""
    c = estado.get("contador") or {}
    if c.get("dia") == jornada(ahora) and c.get("usadas") is not None:
        return c["usadas"], c.get("limite")
    cuenta = get("/account", {"apiKey": cfg["key"]})
    try:
        sub = cuenta["subscriptions"][0]
        usadas, limite = sub.get("request_count"), sub.get("request_limit")
    except (KeyError, IndexError, TypeError):
        return None, None
    if usadas is not None:
        usadas += 1  # esta consulta también puede contar
    estado["contador"] = {"dia": jornada(ahora), "usadas": usadas, "limite": limite}
    return usadas, limite


def leer_anterior(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            txt = f.read()
        return json.loads(txt[txt.index("{"):txt.rstrip().rstrip(";").rfind("}") + 1])
    except (OSError, ValueError):
        return None


# --------------------------------------------------------------------------- web
def norm(s):
    import unicodedata
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return re.sub(r"\s+", " ", s).strip()


MOVIL = os.path.join(WEB, "lab-4288cbc9df")   # copia oculta del bot para verlo desde el móvil


def copiar_movil(origen):
    """Copia el bot (cuotas + app.js + modelo.js) a la carpeta oculta de la web."""
    try:
        import shutil
        os.makedirs(MOVIL, exist_ok=True)
        shutil.copyfile(origen, os.path.join(MOVIL, "cuotas_casas.js"))
        shutil.copyfile(os.path.join(AQUI, "modelo.js"), os.path.join(MOVIL, "modelo.js"))
        with open(os.path.join(AQUI, "app.js"), encoding="utf-8") as f:
            app = f.read().replace('"../nba-lab/data/players/"', '"../data/players/"')
        with open(os.path.join(MOVIL, "app.js"), "w", encoding="utf-8") as f:
            f.write(app)
    except Exception as e:
        log("Móvil: no se pudo copiar el bot (%s)" % e)


def publicar_web(salida):
    """Crea nba-lab/data/cuotas.js (cuotas por jugador de la web) y lo sube a GitHub."""
    idx_path = os.path.join(WEB, "data", "index.js")
    if not os.path.exists(idx_path):
        log("Web: no encuentro %s; no publico las cuotas." % idx_path)
        return
    with open(idx_path, encoding="utf-8") as f:
        txt = f.read()
    idx = json.loads(txt[txt.index("{"):txt.rstrip().rstrip(";").rfind("}") + 1])
    por_nombre, por_apellido = {}, {}
    for p in idx.get("players", []):
        k = norm(p["n"])
        por_nombre.setdefault(k, []).append(p)
        por_apellido.setdefault(" ".join(k.split(" ")[1:]), []).append(p)
    partidos = {p["id"]: p for p in salida["partidos"]}

    def buscar(nombre, equipos):
        k = norm(nombre)
        c = por_nombre.get(k) or []
        if not c:
            partes = k.split(" ")
            c = por_apellido.get(" ".join(partes[1:])) or []
            if len(c) > 1 and partes and partes[0]:
                c = [p for p in c if norm(p["n"]).startswith(partes[0][0])]
        if len(c) > 1 and equipos:
            c = [p for p in c if p.get("t") in equipos] or c
        if len(c) == 1 and (not equipos or c[0].get("t") in equipos or not all(equipos)):
            return c[0]
        return None

    casas = sorted({L[5] for L in salida["lineas"]})
    out_j, sin = {}, set()
    for L in salida["lineas"]:
        pa = partidos.get(L[0]) or {}
        jp = buscar(L[2], [pa.get("h"), pa.get("a")])
        if not jp:
            sin.add(L[2])
            continue
        out_j.setdefault(str(jp["id"]), []).append([L[3], L[4], casas.index(L[5]), L[6], L[7], L[8], L[0]])
    web = {
        "updated": salida["updated"],
        "casas": casas,
        "g": {p["id"]: [p["h"], p["a"], p["inicio"]] for p in salida["partidos"]},
        "j": out_j,
    }
    tmp = WEB_SALIDA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("window.__NBA_CUOTAS__=" + json.dumps(web, ensure_ascii=False, separators=(",", ":")) + ";\n")
    os.replace(tmp, WEB_SALIDA)
    log("Web: cuotas de %d jugadores guardadas en data/cuotas.js%s" % (
        len(out_j), (" (sin emparejar: %d nombres)" % len(sin)) if sin else ""))
    if NUBE:
        return  # en GitHub Actions el commit lo hace el workflow
    if not os.path.isdir(os.path.join(WEB, ".git")):
        log("Web: la carpeta no es un repositorio de GitHub; no subo nada.")
        return

    def git(*args):
        return subprocess.run(["git", "-C", WEB] + list(args), capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
    try:
        git("add", "data/cuotas.js", "lab-4288cbc9df")
        if git("diff", "--cached", "--quiet").returncode != 0:
            r = git("commit", "-m", "Cuotas " + salida["updated"])
            if r.returncode != 0:
                log("Web: error al preparar la subida: " + (r.stderr or r.stdout).strip()[:300])
                return
        git("pull", "--rebase", "-X", "theirs", "--autostash")
        r = git("push")
        if r.returncode != 0:
            log("Web: error al subir a GitHub: " + (r.stderr or r.stdout).strip()[:300])
        else:
            log("Web: cuotas publicadas en GitHub (se ven en 1-2 minutos).")
    except FileNotFoundError:
        log("Web: no encuentro Git; las cuotas se han guardado pero no se han subido.")


# --------------------------------------------------------------------------- principal
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--casas", default="")
    ap.add_argument("--sin-web", action="store_true")
    args = ap.parse_args()
    cfg = leer_config()
    ahora = datetime.now()
    estado = leer_estado()
    turno = None
    if args.auto and not NUBE and os.path.exists(os.path.join(AQUI, "NUBE_ACTIVA")):
        return  # las descargas automáticas las hace GitHub Actions
    if args.auto:
        turno = turno_pendiente(ahora, estado)
        if turno is None:
            return  # no toca descargar ahora (la tarea mira cada 30 min)
        if not hay_partidos(cfg["horas"]):
            log("== %s · turno %s: no hay partidos NBA en las próximas %d h; no gasto peticiones ==" % (
                ahora.strftime("%Y-%m-%d %H:%M"), TURNOS[turno[0]][0], cfg["horas"]))
            marcar_turno(ahora, estado, turno[0]); guardar_estado(estado)
            return
        if turno[1]:
            cfg["casas"] = [c for c in cfg["casas"] if c in turno[1]] or turno[1]
    if args.casas:
        cfg["casas"] = [c.strip() for c in args.casas.split(",") if c.strip()]
    log("== NBA LAB · cuotas · %s%s · casas: %s ==" % (ahora.strftime("%Y-%m-%d %H:%M"),
        (" · turno " + TURNOS[turno[0]][0]) if turno else "", ", ".join(cfg["casas"])))
    usadas, limite = contador(cfg, estado, ahora)
    if usadas is not None:
        log("Peticiones usadas este mes: unas %s de %s" % (usadas, limite))
        if limite and limite - usadas < len(cfg["casas"]) + cfg["reserva"]:
            log("Quedan muy pocas peticiones; no descargo para no agotarlas. (Se renuevan cada mes.)")
            guardar_estado(estado)
            return

    mercados = cache(CACHE_MERCADOS, 15, lambda: cargar_mercados(cfg["key"]))
    equipos = cache(CACHE_EQUIPOS, 30, lambda: cargar_equipos(cfg["key"]))

    limite_inicio = datetime.now(timezone.utc) + timedelta(hours=cfg["horas"])
    lineas, partidos, resumen = {}, {}, {}
    gastadas = 0
    for casa in cfg["casas"]:
        nombre = NOMBRE_CASA.get(casa, casa)
        data = get("/odds-by-tournaments", {"bookmaker": casa, "tournamentIds": NBA_TORNEOS,
                                            "oddsFormat": "decimal", "apiKey": cfg["key"]})
        gastadas += 1
        if isinstance(data, dict) and data.get("_error"):
            log("  %s: sin cuotas NBA ahora mismo (%s)" % (nombre, data.get("_msg")))
            resumen[nombre] = 0
            continue
        n = procesar(data, casa, mercados, equipos, lineas, partidos, limite_inicio)
        resumen[nombre] = n
        log("  %s: %d cuotas de jugador" % (nombre, n))

    if any(not p["h"] or not p["a"] for p in partidos.values()) and os.path.exists(CACHE_EQUIPOS):
        os.remove(CACHE_EQUIPOS)  # falta algún equipo: se vuelve a pedir la próxima vez

    # Control de calidad: si el Más y el Menos de una línea no cuadran (suma de probabilidades
    # fuera de 100 %-125 %), el dato viene mal de la API y se descarta la línea entera.
    malas = 0
    for k in list(lineas):
        L = lineas[k]
        if L["c"] == "Winamax" and L["m"] == "blk":  # tapones de Winamax: datos incoherentes en la API
            del lineas[k]; malas += 1; continue
        if L["o"] and L["u"]:
            s = 1 / L["o"] + 1 / L["u"]
            if s < 1.0 or s > 1.25:
                del lineas[k]; malas += 1
    if malas:
        log("  Descartadas %d líneas con datos incoherentes" % malas)

    # Las casas que no se han descargado ahora se conservan de la descarga anterior
    # (solo partidos que aún no han empezado). Así el turno de las 13:00 no borra Winamax.
    descargadas = {NOMBRE_CASA.get(c, c) for c in cfg["casas"]}
    # el turno automático continúa desde la última descarga (automática o manual), la más reciente
    cands = [r for r in ([SALIDA_AUTO, SALIDA] if args.auto else [SALIDA, SALIDA_AUTO]) if os.path.exists(r)]
    ant = leer_anterior(max(cands, key=os.path.getmtime)) if cands else None
    if ant:
        ahora_utc = datetime.now(timezone.utc)
        futuros = {}
        for p in ant.get("partidos", []):
            try:
                if datetime.fromisoformat(p["inicio"].replace("Z", "+00:00")) > ahora_utc:
                    futuros[p["id"]] = p
            except Exception:
                pass
        conservadas = 0
        for l in ant.get("lineas", []):
            if l[5] in descargadas or l[0] not in futuros:
                continue
            k = (l[0], l[1], l[3], l[4], l[5])
            if k not in lineas:
                lineas[k] = {"f": l[0], "pid": l[1], "j": l[2], "m": l[3], "l": l[4], "c": l[5], "o": l[6], "u": l[7], "p": l[8]}
                conservadas += 1
                if l[0] not in partidos:
                    partidos[l[0]] = futuros[l[0]]
                resumen[l[5]] = resumen.get(l[5], 0) + 1
        if conservadas:
            log("  Conservadas %d cuotas de la descarga anterior (%s)" % (
                conservadas, ", ".join(sorted({l[5] for l in ant.get('lineas', []) if l[5] not in descargadas}))))

    con_lineas = {L["f"] for L in lineas.values()}
    lista_partidos = sorted([p for p in partidos.values() if p["id"] in con_lineas], key=lambda p: p["inicio"])
    salida = {
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "fuente": "OddsPapi",
        "peticiones": {"usadas": (usadas or 0) + gastadas, "limite": limite},
        "casas": resumen,
        "partidos": lista_partidos,
        # [partido, id_jugador, nombre, mercado, línea, casa, cuota_más, cuota_menos, línea_principal]
        "lineas": [[L["f"], L["pid"], L["j"], L["m"], L["l"], L["c"], L["o"], L["u"], L["p"]] for L in lineas.values()],
    }
    # Las descargas automáticas son solo para la web: el bot (cuotas_casas.js) no se toca.
    destino = SALIDA_AUTO if args.auto else SALIDA
    tmp = destino + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("window.__CUOTAS_CASAS__=" + json.dumps(salida, ensure_ascii=False, separators=(",", ":")) + ";\n")
    os.replace(tmp, destino)
    log("Listo: %d líneas de %d partidos guardadas en %s" % (len(lineas), len(lista_partidos), os.path.basename(destino)))
    if not lineas:
        log("Ojo: 0 líneas. Las casas publican los props unas horas antes de los partidos; prueba más tarde.")
    if usadas is not None:
        estado["contador"]["usadas"] = usadas + gastadas
    if turno:
        marcar_turno(ahora, estado, turno[0])
    guardar_estado(estado)
    if not NUBE:
        copiar_movil(destino)
    if cfg["web"] and not args.sin_web:
        try:
            publicar_web(salida)
        except Exception as e:  # la web nunca debe romper el bot
            log("Web: no se pudieron publicar las cuotas (%s)" % e)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
