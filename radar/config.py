"""Configuración: todo sale del archivo .env (nunca se escribe en el código)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env():
    """Lector mínimo de .env (KEY=VALUE) para no depender de librerías extra."""
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
FOOTBALL_DATA_KEY = os.getenv("FOOTBALL_DATA_KEY", "")
MAX_AGE_HOURS = float(os.getenv("MAX_AGE_HOURS", "48"))

# Feeds RSS públicos (sin clave). Podés agregar más.
# (url, veces mínimas que una palabra debe repetirse en esos titulares para ser keyword)
# Noticias generales exigen más repeticiones porque tienen mucho ruido.
RSS_FEEDS = [
    ("https://feeds.bbci.co.uk/sport/football/rss.xml", "sport", 2),
    ("https://www.espn.com/espn/rss/soccer/news", "sport", 2),
    ("https://feeds.bbci.co.uk/news/world/rss.xml", "world", 3),
]

# Umbrales de riesgo
TOP10_RED = 50.0      # % del top 10 (sin pools) → rojo
TOP10_YELLOW = 30.0   # → amarillo
LP_LOCK_MIN = 50.0    # % de LP bloqueado mínimo para no marcar "desbloqueada"
MIN_LIQUIDITY_USD = 1000  # por debajo de esto se ignora el token
