"""Estado persistente en un JSON dentro del repo (reemplaza a SQLite).

El workflow lo commitea cuando cambia, así la siguiente corrida sabe qué tokens
ya se alertaron. También se publica docs/alerts.json para la página de GitHub Pages.
"""
import json
import time
from pathlib import Path

from . import config

STATE_FILE = config.ROOT / "data" / "state.json"
ALERTS_FILE = config.ROOT / "docs" / "alerts.json"
MAX_ALERTS = 200            # alertas que se muestran en el panel
SEEN_TTL = 6 * 3600         # un token "visto sin match" se reintenta tras 6 h
ALERTED_TTL = 7 * 86400     # recordar alertas 7 días (los tokens se filtran por edad igual)


def load() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass  # archivo roto: se empieza de cero antes que fallar
    return {"alerts": [], "alerted": {}, "seen": {}, "fails": {}, "rot": 0}


def prune(st: dict) -> None:
    """Borra entradas viejas para que el archivo no crezca sin límite."""
    now = time.time()
    st["seen"] = {m: t for m, t in st["seen"].items() if now - t < SEEN_TTL}
    st["alerted"] = {m: t for m, t in st["alerted"].items() if now - t < ALERTED_TTL}
    st["alerts"] = st["alerts"][:MAX_ALERTS]


def save(st: dict) -> None:
    prune(st)
    STATE_FILE.parent.mkdir(exist_ok=True)
    ALERTS_FILE.parent.mkdir(exist_ok=True)
    # sort_keys + indent fijo: si no hay cambios reales, el archivo queda idéntico y no se commitea
    STATE_FILE.write_text(json.dumps(st, indent=1, sort_keys=True), encoding="utf-8")
    ALERTS_FILE.write_text(json.dumps(st["alerts"], indent=1), encoding="utf-8")
