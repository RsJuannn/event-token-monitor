"""Telegram. El token solo se lee de .env y nunca se loguea (se oculta en errores)."""
import logging
import httpx
from . import config

log = logging.getLogger("notify")


async def send(text: str) -> bool:
    if not config.TELEGRAM_TOKEN or not config.TELEGRAM_CHAT_ID:
        log.warning("Telegram no configurado (falta TELEGRAM_TOKEN o TELEGRAM_CHAT_ID en .env)")
        return False
    url = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(url, json={"chat_id": config.TELEGRAM_CHAT_ID, "text": text,
                                        "disable_web_page_preview": True})
        if r.status_code != 200:
            # solo logueamos código y descripción, nunca la URL (contiene el token)
            log.error("Telegram respondió %s: %s", r.status_code, r.json().get("description"))
            return False
        return True
    except Exception as e:
        log.error("Telegram falló: %s", type(e).__name__)
        return False
