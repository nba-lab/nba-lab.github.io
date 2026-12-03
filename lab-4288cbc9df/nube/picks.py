"""
NBA LAB — Recuento de picks.

Corrige los picks pendientes de data/picks.js con las estadísticas reales de NBA.com
(data/players/<id>.js) y el calendario (data/schedule.js), y guarda el resultado.

  python picks.py              # corrige y guarda (no sube nada)
  python picks.py --publicar   # a partir de las 17:00 sube data/picks.js si tiene cambios

Lo llama actualizar_datos.py en la actualización diaria (a partir de las 9:30).

Cada pick de data/picks.js:
  f     fecha de la jornada (la noche del partido, AAAA-MM-DD)
  gid   id del partido de NBA.com (si falta, se busca por fecha y equipo)
  pid   id del jugador · p nombre · t equipo
  m     mercado: pts reb ast fg3m stl blk tov pra pr pa ra sb
  l     línea (0.5, 14.5…) · lado "o" (más de) o "u" (menos de)
  c     cuota · casa · s stake (unidades)
  est   "pend" | "win" | "loss" | "void"  (lo rellena este script)
  r     valor real del jugador (lo rellena este script)
  legs  combinada: lista de patas {p, pid, t, gid, m, l, lado}; verde si salen todas
  manual: true  → no se toca (para picks que se corrigen a mano)

Reglas: verde si supera la línea, roja si no; nulo si el jugador no juega
o si la línea es entera y la iguala. Unidades: verde = stake × (cuota − 1), roja = −stake.
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import os
DATA = (Path(os.environ["NBALAB_WEB"]).resolve() if os.environ.get("NBALAB_WEB") else Path(__file__).resolve().parent.parent) / "data"
PICKS = DATA / "picks.js"
PREFIX = "window.__NBA_PICKS__="

SUMAS = {
    "pts": ["pts"], "reb": ["reb"], "ast": ["ast"], "fg3m": ["fg3m"], "stl": ["stl"], "blk": ["blk"],
    "tov": ["tov"], "pra": ["pts", "reb", "ast"], "pr": ["pts", "reb"], "pa": ["pts", "ast"],
    "ra": ["reb", "ast"], "sb": ["stl", "blk"],
}


def leer_js(path, prefix):
    txt = path.read_text(encoding="utf-8").strip()
    txt = txt[txt.index("=") + 1:].rstrip().rstrip(";")
    return json.loads(txt)


def leer_picks():
    if not PICKS.exists():
        return None
    return leer_js(PICKS, PREFIX)


def guardar_picks(data):
    data["picks"].sort(key=lambda p: (p.get("f", ""), p.get("id", "")))
    lineas = ",\n".join("  " + json.dumps(p, ensure_ascii=False, separators=(",", ":")) for p in data["picks"])
    cab = {k: v for k, v in data.items() if k != "picks"}
    cab_txt = json.dumps(cab, ensure_ascii=False, separators=(",", ":"))[:-1]
    out = PREFIX + cab_txt + (',' if cab else '') + '"picks":[\n' + lineas + "\n]};\n"
    PICKS.write_text(out, encoding="utf-8")


def partidos_calendario():
    f = DATA / "schedule.js"
    if not f.exists():
        return {}
    try:
        s = leer_js(f, "window.__NBA_SCHEDULE__=")
    except Exception:
        return {}
    return {g["id"]: g for g in s.get("games", [])}


_cache = {}


def partidos_jugador(pid):
    if pid in _cache:
        return _cache[pid]
    f = DATA / "players" / f"{pid}.js"
    games = []
    if f.exists():
        txt = f.read_text(encoding="utf-8")
        m = re.search(r"\]=(\{.*\});?\s*$", txt, re.S)
        if m:
            games = json.loads(m.group(1)).get("games", [])
    _cache[pid] = games
    return games


def unidades(p):
    e = p.get("est")
    if e == "win":
        return round(p["s"] * (p["c"] - 1), 2)
    if e == "loss":
        return -p["s"]
    return 0.0


def evaluar(q, f, cal, hoy):
    """Corrige una apuesta simple q (pid, t, gid, m, l, lado). Devuelve (estado, real) o (None, None) si aún no se sabe."""
    gid = q.get("gid")
    games = partidos_jugador(q.get("pid"))
    if gid:
        g = next((x for x in games if x.get("id") == gid), None)
    else:
        d = dt.date.fromisoformat(f)
        fechas = {(d + dt.timedelta(days=k)).isoformat() for k in (0,)}  # fecha del partido en EE. UU. = día del pick
        g = next((x for x in games if x.get("d") in fechas), None)  # un jugador solo juega un partido por día
        if not gid:  # buscar en el calendario el partido de su equipo ese día
            for c in cal.values():
                if c.get("d") in fechas and q.get("t") in ((c.get("h") or {}).get("t"), (c.get("a") or {}).get("t")):
                    gid = c.get("id")
                    break
    terminado = bool(gid and gid in cal and cal[gid].get("st") == 3)
    if g is None:
        # sin fila del jugador: si el partido ya acabó (o pasaron 3 días), no jugó → nulo
        if terminado or (hoy - dt.date.fromisoformat(f)).days >= 3:
            return "void", None
        return None, None
    if (g.get("min") or 0) <= 0:
        return "void", 0
    claves = SUMAS.get(q["m"])
    if not claves:
        return None, None
    real = sum(g.get(k) or 0 for k in claves)
    L = float(q["l"])
    if real == L:
        return "void", real
    if (real > L) == (q.get("lado", "o") == "o"):
        return "win", real
    return "loss", real


def corregir(log=print):
    data = leer_picks()
    if not data:
        return 0
    cal = partidos_calendario()
    hoy = dt.date.today()
    cambios = 0
    for p in data["picks"]:
        if p.get("manual") or p.get("est") in ("win", "loss", "void"):
            continue
        p.setdefault("est", "pend")
        if p.get("legs"):
            # combinada: todas las patas tienen que salir. Base: gid/pid/t del pick si la pata no los trae
            res = []
            for q in p["legs"]:
                q2 = dict(q)
                for k in ("gid", "pid", "t"):
                    q2.setdefault(k, p.get(k))
                e, r = evaluar(q2, p["f"], cal, hoy)
                q["r"] = r
                res.append(e)
            if "loss" in res:
                est = "loss"
            elif None in res:
                continue
            elif all(e == "win" for e in res):
                est = "win"
            else:
                est = "void"  # alguna pata nula: se revisa a mano si hace falta
            p["est"] = est
            p["r"] = " · ".join("—" if q.get("r") is None else str(q["r"]) for q in p["legs"])
        else:
            est, real = evaluar(p, p["f"], cal, hoy)
            if est is None:
                continue
            p["est"], p["r"] = est, real
        cambios += 1
        txt = {"win": "VERDE", "loss": "ROJA", "void": "NULO"}[p["est"]]
        log(f"   pick {p.get('id')}: {p.get('p')} → {p.get('r')} · {txt} ({unidades(p):+.2f}u)")

    if cambios:
        data["updated"] = dt.datetime.now().strftime("%Y-%m-%dT%H:%M")
        guardar_picks(data)
    tot = sum(unidades(p) for p in data["picks"]) + float(data.get("inicial", 0) or 0)
    log(f"Picks: {cambios} corregidos · balance total {tot:+.2f}u")
    return cambios


def bust_picks():
    """Cambia el ?v= de data/picks.js en los .html para que el navegador cargue los picks nuevos."""
    v = dt.datetime.now().strftime("%Y%m%d%H%M")
    pat = re.compile(r'(data/picks\.js)\?v=[^"\']*')
    cambiados = []
    for f in DATA.parent.glob("*.html"):
        txt = f.read_text(encoding="utf-8")
        new = pat.sub(lambda m: m.group(1) + "?v=" + v, txt)
        if new != txt:
            f.write_text(new, encoding="utf-8", newline="")
            cambiados.append(f.name)
    return cambiados


def publicar(log=print, desde=(17, 0)):
    """Sube data/picks.js a GitHub si tiene cambios y ya son las 17:00 (lo llama la tarea cada 30 min)."""
    import subprocess
    ahora = dt.datetime.now()
    if (6, 0) <= (ahora.hour, ahora.minute) < desde:
        return 0
    root = str(DATA.parent)

    def git(*a):
        return subprocess.run(["git", "-C", root] + list(a), capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
    try:
        if not git("status", "--porcelain", "data/picks.js").stdout.strip():
            return 0
        git("add", "data/picks.js", *bust_picks())
        r = git("commit", "-m", "Picks " + ahora.strftime("%Y-%m-%d %H:%M"))
        if r.returncode != 0:
            log("Picks: error al preparar la subida: " + (r.stderr or r.stdout).strip()[:300])
            return 1
        git("pull", "--rebase", "-X", "theirs", "--autostash")
        r = git("push")
        if r.returncode != 0:
            log("Picks: error al subir: " + (r.stderr or r.stdout).strip()[:300])
            return 1
        log(time_tag() + "Picks: picks nuevos publicados en la web.")
    except FileNotFoundError:
        log("Picks: no encuentro Git.")
        return 1
    return 0


def time_tag():
    return dt.datetime.now().strftime("[%H:%M:%S] ")


if __name__ == "__main__":
    if "--publicar" in sys.argv:
        sys.exit(publicar())
    corregir()
    bust_picks()
