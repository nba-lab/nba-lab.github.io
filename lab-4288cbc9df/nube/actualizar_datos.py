#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ACTUALIZADOR DE DATOS — Props Lab NBA
=====================================
Descarga GRATIS las estadísticas partido a partido de todos los jugadores
desde NBA.com (a través de la librería nba_api) y genera los archivos que
lee la web:

    data/index.js              -> lista de jugadores + medias + últimos 20 partidos
    data/players/<ID>.js       -> historial completo partido a partido de cada jugador

Uso (Windows, en la carpeta tools):
    python actualizar_datos.py              # descarga temporada actual + 2 anteriores
    python actualizar_datos.py --subir      # y además sube /data a Hostinger por FTP
    python actualizar_datos.py --temporadas 2
    python actualizar_datos.py --solo-paginas   # rehace las páginas de jugador (Google) sin descargar

Requisitos:  python -m pip install -r requirements.txt
"""

import argparse
import configparser
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import os
ROOT = Path(os.environ["NBALAB_WEB"]).resolve() if os.environ.get("NBALAB_WEB") else Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PLAYERS_DIR = DATA / "players"
CONFIG = Path(__file__).resolve().parent / "config.ini"
MARCA = Path(__file__).resolve().parent / "ultima_actualizacion.txt"  # día de la última actualización completa

# Dirección pública de la web (para el mapa del sitio de Google)
SITE_URL = "https://nba-lab.github.io"

# Claves de cada partido (deben coincidir con main.js)
INDEX_SERIES = ["pts", "reb", "ast", "fg3m", "fg3a", "stl", "blk", "tov", "min"]


# --------------------------------------------------------------------------- utilidades
def log(msg):
    print(time.strftime("[%H:%M:%S] ") + msg, flush=True)


def season_str(start_year):
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def current_season_start(today=None):
    today = today or dt.date.today()
    return today.year if today.month >= 10 else today.year - 1


def num(x, nd=None):
    try:
        if x is None:
            return None
        f = float(x)
        if f != f:  # NaN
            return None
        return round(f, nd) if nd is not None else (int(f) if f.is_integer() else f)
    except Exception:
        return None


def parse_min(x):
    if x is None:
        return 0.0
    if isinstance(x, str) and ":" in x:
        m, s = x.split(":")[:2]
        return round(int(m) + int(s) / 60, 1)
    v = num(x, 1)
    return v or 0.0


def pct100(x):
    v = num(x)
    if v is None:
        return None
    return round(v * 100, 1) if v <= 1.5 else round(v, 1)


# --------------------------------------------------------------------------- descarga
def fetch_logs(season, season_type, measure, tries=4):
    from nba_api.stats.endpoints import playergamelogs  # import diferido

    kw = dict(season_nullable=season, season_type_nullable=season_type, timeout=90)
    if measure != "Base":
        kw["measure_type_player_game_logs_nullable"] = measure
    for i in range(tries):
        try:
            df = playergamelogs.PlayerGameLogs(**kw).get_data_frames()[0]
            return df.to_dict("records")
        except Exception as e:  # NBA.com a veces corta: reintentar con espera
            wait = 8 * (i + 1)
            log(f"   ! fallo {season} {season_type} {measure}: {e.__class__.__name__}. Reintento en {wait}s")
            time.sleep(wait)
    log(f"   x no se pudo descargar {season} {season_type} {measure}")
    return []


def fetch_player_index(season):
    try:
        from nba_api.stats.endpoints import playerindex

        df = playerindex.PlayerIndex(season=season, timeout=90).get_data_frames()[0]
        out = {}
        for r in df.to_dict("records"):
            out[int(r["PERSON_ID"])] = {
                "pos": r.get("POSITION") or "",
                "jersey": str(r.get("JERSEY_NUMBER") or "").strip(),
                "team": r.get("TEAM_ABBREVIATION") or "",
            }
        return out
    except Exception as e:
        log(f"   ! no se pudo obtener posiciones/dorsales ({e.__class__.__name__}); se continúa sin ellas")
        return {}


def build_games(base_rows, adv_rows, season, playoffs):
    adv = {}
    for r in adv_rows:
        adv[(int(r["PLAYER_ID"]), str(r["GAME_ID"]))] = r

    players = {}
    for r in base_rows:
        pid = int(r["PLAYER_ID"])
        gid = str(r["GAME_ID"])
        matchup = str(r.get("MATCHUP") or "")
        home = 0 if "@" in matchup else 1
        opp = re.split(r"\s+(?:vs\.|@)\s+", matchup)[-1].strip() if matchup else ""
        a = adv.get((pid, gid), {})
        g = {
            "id": gid,
            "d": str(r.get("GAME_DATE"))[:10],
            "s": season,
            "t": r.get("TEAM_ABBREVIATION") or "",
            "o": opp,
            "h": home,
            "r": r.get("WL") or "",
            "po": 1 if playoffs else 0,
            "min": parse_min(r.get("MIN")),
            "pts": num(r.get("PTS")) or 0,
            "reb": num(r.get("REB")) or 0,
            "oreb": num(r.get("OREB")) or 0,
            "dreb": num(r.get("DREB")) or 0,
            "ast": num(r.get("AST")) or 0,
            "stl": num(r.get("STL")) or 0,
            "blk": num(r.get("BLK")) or 0,
            "tov": num(r.get("TOV")) or 0,
            "pf": num(r.get("PF")) or 0,
            "fgm": num(r.get("FGM")) or 0,
            "fga": num(r.get("FGA")) or 0,
            "fg3m": num(r.get("FG3M")) or 0,
            "fg3a": num(r.get("FG3A")) or 0,
            "ftm": num(r.get("FTM")) or 0,
            "fta": num(r.get("FTA")) or 0,
            "pm": num(r.get("PLUS_MINUS")) or 0,
            "usg": pct100(a.get("USG_PCT")),
            "ts": pct100(a.get("TS_PCT")),
            "efg": pct100(a.get("EFG_PCT")),
            "ortg": num(a.get("OFF_RATING"), 1),
            "drtg": num(a.get("DEF_RATING"), 1),
            "pace": num(a.get("PACE"), 1),
        }
        p = players.setdefault(pid, {"name": r.get("PLAYER_NAME") or str(pid), "games": []})
        p["games"].append(g)
    return players


# --------------------------------------------------------------------------- escritura
def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 1) if xs else 0


def write_outputs(players, meta, info=None, out_dir=DATA):
    """players: {pid: {"name", "games":[...]}}  -> escribe data/index.js y data/players/*.js"""
    info = info or {}
    pdir = out_dir / "players"
    pdir.mkdir(parents=True, exist_ok=True)
    season = meta["season"]

    # compañeros que jugaron cada partido (mismo equipo, mismo partido)
    by_game = {}
    for pid, p in players.items():
        for g in p["games"]:
            by_game.setdefault((g["id"], g["t"]), []).append(pid)
    for pid, p in players.items():
        for g in p["games"]:
            g["tm"] = [x for x in by_game.get((g["id"], g["t"]), []) if x != pid]

    index_rows = []
    written = set()
    last_games = {}
    for pid, p in players.items():
        games = sorted({g["id"]: g for g in p["games"]}.values(), key=lambda g: (g["d"], g["id"]))
        if not games:
            continue
        cur = [g for g in games if g["s"] == season and not g["po"]] or games[-82:]
        last = games[-1]
        inf = info.get(pid, {})
        player = {
            "id": pid,
            "n": p["name"],
            "t": inf.get("team") or last["t"],
            "p": inf.get("pos", p.get("pos", "")),
            "j": inf.get("jersey", p.get("jersey", "")),
        }
        avg = {k: mean([g[k] for g in cur]) for k in INDEX_SERIES}
        fga = sum(g["fga"] for g in cur)
        fg3a = sum(g["fg3a"] for g in cur)
        fta = sum(g["fta"] for g in cur)
        avg["fgp"] = round(sum(g["fgm"] for g in cur) / fga * 100, 1) if fga else 0
        avg["fg3p"] = round(sum(g["fg3m"] for g in cur) / fg3a * 100, 1) if fg3a else 0
        avg["ftp"] = round(sum(g["ftm"] for g in cur) / fta * 100, 1) if fta else 0
        l20 = games[-20:]
        known = [g for g in cur if g.get("st") is not None]
        avg["min5"] = mean([g["min"] for g in games[-5:]])
        index_rows.append({
            "gs": sum(1 for g in known if g["st"] == 1),
            "gsn": len(known),
            **player,
            "gp": len(cur),
            "tot": len(games),
            "last": last["d"],
            "avg": avg,
            "l20": {k: [g[k] for g in l20] for k in INDEX_SERIES},
            "l20o": [g["o"] for g in l20],
            "l20h": [g["h"] for g in l20],
        })
        last_games[pid] = games[-10:]
        payload = {**player, "games": games}
        js = ("window.__NBA_PLAYERS__=window.__NBA_PLAYERS__||{};"
              f"window.__NBA_PLAYERS__[{pid}]=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n")
        (pdir / f"{pid}.js").write_text(js, encoding="utf-8")
        written.add(f"{pid}.js")

    # limpiar fichas antiguas de jugadores que ya no están
    for f in pdir.glob("*.js"):
        if f.name not in written:
            f.unlink()

    index_rows.sort(key=lambda r: -r["avg"]["pts"])
    asignar_slugs(index_rows)
    idx = {**meta, "players": index_rows}
    (out_dir / "index.js").write_text(
        "window.__NBA_INDEX__=" + json.dumps(idx, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8")
    try:
        write_player_pages(index_rows, last_games, meta, out_dir.parent)
    except Exception as e:  # nunca debe romper la actualización de datos
        log(f"   ! no se pudieron generar las páginas de jugador ({e.__class__.__name__}: {e})")
    write_sitemap(index_rows, meta.get("updated", "")[:10], out_dir.parent)
    return len(index_rows)


def write_sitemap(rows, day, root):
    """Mapa del sitio para Google: portada + página propia de cada jugador."""
    day = day or dt.date.today().isoformat()
    urls = [(SITE_URL + "/", "1.0")]
    for r in rows:
        u = f"{SITE_URL}/jugador-{r['sl']}.html" if r.get("sl") else f"{SITE_URL}/jugador.html?id={r['id']}"
        urls.append((u, "0.7"))
    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, pr in urls:
        xml.append(f"  <url><loc>{u}</loc><lastmod>{day}</lastmod><changefreq>daily</changefreq><priority>{pr}</priority></url>")
    xml.append("</urlset>")
    (root / "sitemap.xml").write_text("\n".join(xml) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- páginas por jugador (SEO)
def slugify(texto):
    import unicodedata
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "jugador"


def asignar_slugs(rows):
    """Añade 'sl' (santi-aldama) a cada jugador del índice; si se repite, le suma el ID."""
    vistos = set()
    for r in rows:
        sl = slugify(r["n"])
        if sl in vistos:
            sl = f"{sl}-{r['id']}"
        vistos.add(sl)
        r["sl"] = sl


def _esc(x):
    import html
    return html.escape(str(x), quote=True)


def _f1(x):
    try:
        return f"{float(x):.1f}".replace(".", ",")
    except (TypeError, ValueError):
        return "—"


def write_player_pages(rows, last_games, meta, root):
    """Crea jugador-<nombre>.html para cada jugador a partir de jugador.html (la plantilla).
    Cada página lleva su propio título, descripción y un resumen en HTML que Google puede leer
    sin ejecutar JavaScript. El resto de la ficha la sigue dibujando main.js como siempre."""
    plantilla = (root / "jugador.html").read_text(encoding="utf-8")
    season = meta.get("season", "")
    escritas = set()
    for r in rows:
        sl = r.get("sl")
        if not sl:
            continue
        a = r.get("avg", {})
        n, t, pos = r["n"], r.get("t", ""), r.get("p", "")
        url = f"{SITE_URL}/jugador-{sl}.html"
        titulo = f"{n} ({t}): estadísticas y props NBA {season} | NBA LAB"
        desc = (f"{n} en la temporada {season}: {_f1(a.get('pts'))} puntos, {_f1(a.get('reb'))} rebotes, "
                f"{_f1(a.get('ast'))} asistencias y {_f1(a.get('fg3m'))} triples por partido. "
                f"% de aciertos por línea, defensa del rival por posición y sus números sin cada compañero. Gratis y en español.")
        cabecera = (
            f'<title>{_esc(titulo)}</title>\n'
            f'  <meta name="description" content="{_esc(desc)}" />\n'
            f'  <link rel="canonical" href="{url}" />\n'
            f'  <meta property="og:type" content="profile" />\n'
            f'  <meta property="og:site_name" content="NBA LAB" />\n'
            f'  <meta property="og:title" content="{_esc(titulo)}" />\n'
            f'  <meta property="og:description" content="{_esc(desc)}" />\n'
            f'  <meta property="og:url" content="{url}" />\n'
            f'  <meta name="twitter:card" content="summary" />\n'
            f'  <script>window.__NBA_PID__={int(r["id"])};</script>')

        filas = ""
        for g in reversed(last_games.get(r["id"], [])):
            lugar = "vs" if g.get("h") else "@"
            filas += (f"<tr><td>{_esc(g.get('d', ''))}</td><td>{lugar} {_esc(g.get('o', ''))}</td>"
                      f"<td>{_f1(g.get('min'))}</td><td>{g.get('pts', 0)}</td><td>{g.get('reb', 0)}</td>"
                      f"<td>{g.get('ast', 0)}</td><td>{g.get('fg3m', 0)}</td>"
                      f"<td>{g.get('pts', 0) + g.get('reb', 0) + g.get('ast', 0)}</td></tr>")
        resumen = f"""
    <section class="section" id="resumen">
      <div class="section-head"><p class="eyebrow mono">Resumen</p><h2>Estadísticas de {_esc(n)} · temporada {_esc(season)}</h2>
        <p class="section-lead">{_esc(n)} ({_esc(t)}{', ' + _esc(pos) if pos else ''}) promedia {_f1(a.get('pts'))} puntos, {_f1(a.get('reb'))} rebotes, {_f1(a.get('ast'))} asistencias, {_f1(a.get('fg3m'))} triples, {_f1(a.get('stl'))} robos y {_f1(a.get('blk'))} tapones en {_f1(a.get('min'))} minutos por partido ({r.get('gp', 0)} partidos esta temporada). Último partido: {_esc(r.get('last', ''))}.</p></div>
      <div class="table-wrap"><table class="table">
        <thead><tr><th>Fecha</th><th>Rival</th><th>MIN</th><th>PTS</th><th>REB</th><th>AST</th><th>3PM</th><th>PRA</th></tr></thead>
        <tbody>{filas}</tbody>
      </table></div>
      <p class="note">Últimos 10 partidos de {_esc(n)}. Datos de NBA.com, actualizados cada mañana.</p>
    </section>
  </main>"""

        html_ = plantilla
        html_ = re.sub(r"<title>.*?</title>", lambda m: cabecera, html_, count=1, flags=re.S)
        html_ = html_.replace('<h1 class="p-name" data-p-name>Cargando jugador…</h1>',
                              f'<h1 class="p-name" data-p-name>{_esc(n)}</h1>', 1)
        html_ = html_.replace('<p class="eyebrow mono" data-p-meta>—</p>',
                              f'<p class="eyebrow mono" data-p-meta>{_esc(t)}{" · " + _esc(pos) if pos else ""}</p>', 1)
        html_ = html_.replace("</main>", resumen, 1)
        nombre = f"jugador-{sl}.html"
        (root / nombre).write_text(html_, encoding="utf-8")
        escritas.add(nombre)

    # borrar páginas de jugadores que ya no están en el índice
    for f in root.glob("jugador-*.html"):
        if f.name not in escritas:
            f.unlink()
    log(f"   {len(escritas)} páginas de jugador generadas para Google")


def solo_paginas():
    """Regenera index.js (con los nombres de las páginas), las páginas de jugador y el sitemap
    con los datos que ya hay en la carpeta, sin descargar nada de NBA.com."""
    txt = (DATA / "index.js").read_text(encoding="utf-8")
    idx = json.loads(txt[txt.index("=") + 1:].rstrip().rstrip(";"))
    rows = idx["players"]
    asignar_slugs(rows)
    (DATA / "index.js").write_text(
        "window.__NBA_INDEX__=" + json.dumps(idx, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8")
    last_games = {}
    for r in rows:
        f = PLAYERS_DIR / f"{r['id']}.js"
        if f.exists():
            t = f.read_text(encoding="utf-8")
            pos = t.index("]=", t.index("window.__NBA_PLAYERS__[")) + 2
            pj = json.loads(t[pos:].rstrip().rstrip(";"))
            games = sorted(pj.get("games", []), key=lambda g: (g["d"], g["id"]))
            last_games[r["id"]] = games[-10:]
    write_player_pages(rows, last_games, idx, ROOT)
    write_sitemap(rows, idx.get("updated", "")[:10], ROOT)
    bust_cache(idx.get("updated", ""))
    log(f"OK: {len(rows)} jugadores con página propia · sitemap actualizado")


# --------------------------------------------------------------------------- titulares
STARTERS_CACHE = Path(__file__).resolve().parent / "cache_titulares.json"
BOX_URL = "https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{}.json"


def fetch_starters(game_ids):
    """Devuelve {game_id: {player_id: 1 titular / 0 suplente}}. Guarda caché para no repetir descargas."""
    import requests
    from concurrent.futures import ThreadPoolExecutor

    try:
        cache = json.loads(STARTERS_CACHE.read_text(encoding="utf-8")) if STARTERS_CACHE.exists() else {}
    except Exception:
        cache = {}
    todo = sorted(g for g in set(game_ids) if g not in cache)
    if not todo:
        return cache
    log(f"Descargando titulares de {len(todo)} partidos" + (" (la primera vez tarda unos minutos)…" if len(todo) > 100 else "…"))
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Referer": "https://www.nba.com/"}

    def one(gid):
        for i in range(3):
            try:
                r = requests.get(BOX_URL.format(gid), timeout=25, headers=headers)
                if r.status_code in (403, 404):
                    return gid, None
                r.raise_for_status()
                game = r.json().get("game", {})
                out = {}
                for side in ("homeTeam", "awayTeam"):
                    for pl in (game.get(side) or {}).get("players", []):
                        out[str(pl.get("personId"))] = 1 if str(pl.get("starter", "0")) == "1" else 0
                return gid, (out or None)
            except Exception:
                time.sleep(1 + i)
        return gid, None

    done = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        for gid, res in ex.map(one, todo):
            done += 1
            if res:
                cache[gid] = res
            if done % 250 == 0:
                log(f"   {done}/{len(todo)} partidos")
                STARTERS_CACHE.write_text(json.dumps(cache, separators=(",", ":")), encoding="utf-8")
    STARTERS_CACHE.write_text(json.dumps(cache, separators=(",", ":")), encoding="utf-8")
    miss = sum(1 for g in todo if g not in cache)
    log(f"   titulares OK" + (f" ({miss} partidos sin dato)" if miss else ""))
    return cache


# --------------------------------------------------------------------------- calendario
SCHEDULE_URL = "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"


def parse_schedule(raw):
    """Convierte el JSON oficial de calendario de NBA.com al formato compacto de la web."""
    out = []
    ls = raw.get("leagueSchedule", raw)
    for day in ls.get("gameDates", []):
        for g in day.get("games", []):
            gid = str(g.get("gameId", ""))
            if gid[:3] in ("001", "003"):  # pretemporada y All-Star fuera
                continue
            h, a = g.get("homeTeam") or {}, g.get("awayTeam") or {}
            if not h.get("teamTricode") or not a.get("teamTricode"):
                continue
            est = str(g.get("gameDateEst") or day.get("gameDate") or "")
            if "/" in est[:10]:  # formato 10/21/2025
                mm, dd, yy = est[:10].split("/")
                est = f"{yy}-{mm}-{dd}"
            out.append({
                "id": gid,
                "d": est[:10],
                "utc": str(g.get("gameDateTimeUTC") or "")[:19] + "Z" if g.get("gameDateTimeUTC") else "",
                "st": int(g.get("gameStatus") or 1),
                "stt": str(g.get("gameStatusText") or "").strip(),
                "lab": str(g.get("gameLabel") or g.get("gameSubLabel") or "").strip(),
                "h": {"t": h["teamTricode"], "c": h.get("teamCity", ""), "n": h.get("teamName", ""),
                      "s": h.get("score"), "w": h.get("wins"), "l": h.get("losses")},
                "a": {"t": a["teamTricode"], "c": a.get("teamCity", ""), "n": a.get("teamName", ""),
                      "s": a.get("score"), "w": a.get("wins"), "l": a.get("losses")},
            })
    out.sort(key=lambda x: (x["d"], x["utc"], x["id"]))
    return out


def fetch_schedule():
    import requests

    for i in range(3):
        try:
            r = requests.get(SCHEDULE_URL, timeout=60, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Referer": "https://www.nba.com/"})
            r.raise_for_status()
            games = parse_schedule(r.json())
            if games:
                return games
        except Exception as e:
            log(f"   ! calendario: {e.__class__.__name__}. Reintento…")
            time.sleep(5 * (i + 1))
    return []


def write_schedule(games, updated, out_dir=DATA):
    payload = {"updated": updated, "games": games}
    (out_dir / "schedule.js").write_text(
        "window.__NBA_SCHEDULE__=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8")


def bust_cache(updated):
    """Cambia el ?v= de data/*.js en los .html para que el navegador no use datos viejos."""
    v = re.sub(r"\D", "", updated)[:12]
    pat = re.compile(r'(data/(?:schedule|index|picks)\.js)\?v=[^"\']*')
    for f in ROOT.glob("*.html"):
        txt = f.read_text(encoding="utf-8")
        new = pat.sub(lambda m: f"{m.group(1)}?v={v}", txt)
        if new != txt:
            f.write_text(new, encoding="utf-8")


# --------------------------------------------------------------------------- GitHub Pages
def publish_github():
    """Si la carpeta de la web es un repositorio git (GitHub Pages), sube los datos nuevos."""
    import subprocess

    def git(*args):
        return subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True,
                              encoding="utf-8", errors="replace")

    try:
        git("add", "-A")
        if git("diff", "--cached", "--quiet").returncode != 0:
            msg = "Datos " + dt.datetime.now().strftime("%Y-%m-%d %H:%M")
            r = git("commit", "-m", msg)
            if r.returncode != 0:
                log("GitHub: error al preparar los cambios: " + (r.stderr or r.stdout).strip()[:300])
                return False
        else:
            log("GitHub: no hay cambios nuevos; compruebo si queda algo pendiente de subir…")
        log("Publicando en GitHub Pages …")
        git("pull", "--rebase", "-X", "theirs", "--autostash")
        r = git("push")
        if r.returncode != 0:
            log("GitHub: error al subir: " + (r.stderr or r.stdout).strip()[:400])
            return False
        log("GitHub: web actualizada. Los cambios se ven en 1-2 minutos.")
        return True
    except FileNotFoundError:
        log("GitHub: no encuentro Git. Instala Git para Windows (https://git-scm.com/download/win).")
        return False


# --------------------------------------------------------------------------- FTP
def upload_ftp():
    if not CONFIG.exists():
        log("No existe tools/config.ini — copia config.ejemplo.ini, rellénalo y vuelve a probar.")
        return False
    import ftplib

    cfg = configparser.ConfigParser()
    cfg.read(CONFIG, encoding="utf-8")
    c = cfg["ftp"]
    host, user, pwd = c.get("host"), c.get("usuario"), c.get("password")
    remote = c.get("carpeta_remota", "public_html").rstrip("/")
    tls = c.get("tls", "no").lower() in ("si", "sí", "yes", "true", "1")
    log(f"Subiendo datos a {host}:{remote}/data …")
    ftp = ftplib.FTP_TLS(host, timeout=60) if tls else ftplib.FTP(host, timeout=60)
    ftp.login(user, pwd)
    if tls:
        ftp.prot_p()

    def cd_make(path):
        for part in [p for p in path.split("/") if p]:
            try:
                ftp.cwd(part)
            except ftplib.error_perm:
                ftp.mkd(part)
                ftp.cwd(part)

    ftp.cwd("/")
    cd_make(remote + "/data")
    for name in ("index.js", "schedule.js"):
        if (DATA / name).exists():
            with open(DATA / name, "rb") as fh:
                ftp.storbinary(f"STOR {name}", fh)
    cd_make("players")
    files = sorted(PLAYERS_DIR.glob("*.js"))
    for i, f in enumerate(files, 1):
        with open(f, "rb") as fh:
            ftp.storbinary(f"STOR {f.name}", fh)
        if i % 50 == 0:
            log(f"   {i}/{len(files)} archivos subidos")
    ftp.quit()
    log(f"Subida completa: {len(files) + 1} archivos.")
    return True


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Actualiza estadísticas NBA para la web")
    ap.add_argument("--temporadas", type=int, default=3, help="nº de temporadas a descargar (actual incluida)")
    ap.add_argument("--sin-playoffs", action="store_true", help="no descargar partidos de playoffs")
    ap.add_argument("--subir", action="store_true", help="subir la carpeta data a Hostinger por FTP")
    ap.add_argument("--solo-subir", action="store_true", help="no descargar, solo subir lo que ya hay")
    ap.add_argument("--solo-paginas", action="store_true",
                    help="no descargar: regenerar páginas de jugador y sitemap con los datos actuales (y publicar)")
    ap.add_argument("--auto", action="store_true",
                    help="modo tarea programada: solo actúa a partir de las 9:30 y una vez al día")
    args = ap.parse_args()

    hoy = dt.date.today().isoformat()
    if args.auto:
        ahora = dt.datetime.now()
        if (ahora.hour, ahora.minute) < (9, 30):
            return 0
        if MARCA.exists() and MARCA.read_text(encoding="utf-8").strip() == hoy:
            return 0
        log(f"==== Actualización automática {hoy} ====")

    if args.solo_paginas:
        solo_paginas()
        if (ROOT / ".git").exists():
            return 0 if publish_github() else 1
        return 0

    if args.solo_subir:
        if (ROOT / ".git").exists():
            return 0 if publish_github() else 1
        return 0 if upload_ftp() else 1

    try:
        import nba_api  # noqa: F401
    except ImportError:
        log("Falta la librería nba_api. Ejecuta primero: instalar_dependencias.bat")
        return 1

    start = current_season_start()
    seasons = [season_str(start - i) for i in range(args.temporadas)]
    current = seasons[0]
    types = [("Regular Season", 0)] + ([] if args.sin_playoffs else [("Playoffs", 1)])

    log(f"Temporadas: {', '.join(seasons)}")
    players = {}
    for season in seasons:
        for stype, po in types:
            log(f"Descargando {season} · {stype} …")
            base = fetch_logs(season, stype, "Base")
            time.sleep(1.5)
            adv = fetch_logs(season, stype, "Advanced") if base else []
            time.sleep(1.5)
            log(f"   {len(base)} registros jugador-partido")
            for pid, p in build_games(base, adv, season, po).items():
                tgt = players.setdefault(pid, {"name": p["name"], "games": []})
                tgt["games"].extend(p["games"])

    if not players:
        log("No se descargó nada. ¿Hay conexión? NBA.com puede estar bloqueando temporalmente: prueba en 1 hora.")
        return 1

    # jugadores activos: los que han jugado en la temporada actual (o la anterior si aún no empezó)
    active_season = current
    if not any(g["s"] == current for p in players.values() for g in p["games"]):
        active_season = seasons[1] if len(seasons) > 1 else current
    active = {pid: p for pid, p in players.items() if any(g["s"] == active_season for g in p["games"])}

    # titular / suplente (temporada actual y anterior)
    recent = set(seasons[:2])
    gids = [g["id"] for p in active.values() for g in p["games"] if g["s"] in recent]
    try:
        starters = fetch_starters(gids)
    except Exception as e:
        log(f"   ! no se pudieron obtener titulares ({e.__class__.__name__}); se continúa sin ellos")
        starters = {}
    for pid, p in active.items():
        for g in p["games"]:
            c = starters.get(g["id"])
            g["st"] = c.get(str(pid)) if c else None

    info = fetch_player_index(active_season)
    meta = {
        "updated": dt.datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "season": active_season,
        "seasons": seasons,
        "sample": False,
        "source": "NBA.com Stats (nba_api)",
    }
    n = write_outputs(active, meta, info)
    total = sum(len(p["games"]) for p in active.values())
    log(f"OK: {n} jugadores · {total} partidos guardados en {DATA}")

    log("Descargando calendario de partidos …")
    sched = fetch_schedule()
    if sched:
        write_schedule(sched, meta["updated"])
        log(f"OK: calendario con {len(sched)} partidos")
    else:
        log("   ! no se pudo descargar el calendario (la web seguirá funcionando sin él)")

    # recuento de picks: corrige los pendientes con los resultados reales
    try:
        import picks as _picks
        log("Corrigiendo picks …")
        _picks.corregir(log)
    except Exception as e:  # nunca debe romper la actualización
        log(f"   ! no se pudieron corregir los picks ({e.__class__.__name__}: {e})")

    bust_cache(meta["updated"])

    if (ROOT / ".git").exists():
        if not publish_github():
            return 1  # sin marca: la tarea lo reintenta en 30 minutos

    if args.subir:
        try:
            upload_ftp()
        except Exception as e:
            log(f"Error subiendo por FTP: {e}")
            return 1
    MARCA.write_text(hoy, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
