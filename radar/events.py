"""Eventos → palabras clave. Fuentes: RSS de noticias, football-data.org y un archivo manual."""
import logging
import re
from collections import Counter
from datetime import date, timedelta

import feedparser
import httpx

from . import config

log = logging.getLogger("events")

# Palabras genéricas que no sirven como keyword (ruido de titulares)
STOP = set("""the and for with from that this have will after about their over into more than
what when where which while would could should against between before during under again
league cup match game season team club news live says said win wins won lose beats
manager coach player players football soccer world first last next week year time today
premier england united city five four three two one six seven eight nine ten inside bronze
silver gold best worst latest report reports analysis review preview live updates watch
how why who your our they them there here just still back down more most very much many
also been being both each other some such only same than then these those once
republic russian chinese china kingdom states state people government minister president
police court report million billion percent monday tuesday wednesday thursday friday
saturday sunday january february march april june july august september october
november december warren""".split()) - {"final"}


def _headline_keywords(feeds):
    """feeds: lista de (titulares, grupo, mínimo). Una palabra capitalizada es keyword si se
    repite en ≥ mínimo titulares del mismo grupo (tendencia real, no ruido)."""
    out, groups = set(), {}
    for titles, group, minimum in feeds:
        groups.setdefault(group, [minimum, []])[1].extend(titles)
    for minimum, titles in groups.values():
        cnt = Counter()
        for t in titles:
            words = set()
            for w in re.findall(r"\b[A-ZÁÉÍÓÚÑ][\wáéíóúñ'’-]{3,}\b", t):
                w = re.sub(r"['’]s$", "", w.lower())   # City's -> city
                if "'" not in w and "’" not in w and w not in STOP:
                    words.add(w)
            cnt.update(words)
        out |= {w for w, n in cnt.items() if n >= minimum}
    return out


async def fetch_rss(client):
    """Devuelve (lista de (titulares, grupo, mínimo), todos_titulares, error o None)."""
    feeds, errors = [], 0
    for url, group, minimum in config.RSS_FEEDS:
        try:
            r = await client.get(url, timeout=15, follow_redirects=True)
            r.raise_for_status()
            feeds.append(([e.title for e in feedparser.parse(r.content).entries], group, minimum))
        except Exception as e:
            errors += 1
            log.warning("RSS falló %s: %s", url, type(e).__name__)
    return feeds, ("todos los RSS fallaron" if errors == len(config.RSS_FEEDS) else None)


async def fetch_matches(client):
    """Partidos de los próximos 3 días (equipos → keywords). Devuelve (dict kw→evento, error)."""
    if not config.FOOTBALL_DATA_KEY:
        return {}, None  # opcional
    d1, d2 = date.today(), date.today() + timedelta(days=3)
    try:
        r = await client.get("https://api.football-data.org/v4/matches",
                             params={"dateFrom": d1.isoformat(), "dateTo": d2.isoformat()},
                             headers={"X-Auth-Token": config.FOOTBALL_DATA_KEY}, timeout=15)
        r.raise_for_status()
    except Exception as e:
        return {}, f"football-data: {type(e).__name__}"
    out = {}
    for m in r.json().get("matches", []):
        h, a = m["homeTeam"], m["awayTeam"]
        label = f'{h.get("shortName") or h.get("name")} vs {a.get("shortName") or a.get("name")} ({m["competition"]["name"]})'
        for t in (h, a):
            for key in (t.get("shortName"), t.get("tla")):
                if key and len(key) >= 3:
                    out[key.lower()] = label
    return out, None


def load_extra():
    f = config.ROOT / "keywords_extra.txt"
    if not f.exists():
        return {}
    return {l.strip().lower(): "Palabra clave manual"
            for l in f.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")}


async def build_keywords(client):
    """Devuelve ({keyword: descripción del evento}, [errores])."""
    kws, errs = {}, []
    feeds, e = await fetch_rss(client)
    if e:
        errs.append(e)
    titles = [t for f in feeds for t in f[0]]
    for w in _headline_keywords(feeds):
        # el evento es el primer titular donde aparece
        kws[w] = next((t for t in titles if w in t.lower()), "Noticia")
    matches, e = await fetch_matches(client)
    if e:
        errs.append(e)
    kws.update(matches)
    kws.update(load_extra())
    return kws, errs


def match(name: str, symbol: str, kws: dict):
    """Compara nombre/símbolo del token con las keywords. Devuelve el evento o None."""
    n_words = set(re.findall(r"[a-z0-9áéíóúñ]+", (name or "").lower()))
    sym = re.sub(r"[^a-z0-9áéíóúñ]", "", (symbol or "").lower())
    for kw, ev in kws.items():
        k = re.sub(r"[^a-z0-9áéíóúñ]", "", kw)
        if len(k) < 3:
            continue
        if k in n_words or sym == k or (len(k) >= 6 and k in sym):
            return f"{kw} → {ev}"
    return None
