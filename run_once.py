"""Una pasada completa: eventos → tokens nuevos → riesgo → alertas Telegram → guarda estado → termina.

Pensado para GitHub Actions (cron cada 5 min). Solo lee datos públicos; no opera nada.
Prueba local sin enviar ni guardar nada:  DRY_RUN=1 python run_once.py
"""
import asyncio
import logging
import os
import sys
import time

import httpx

from radar import config, events, notify, risk, sources, state

logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                    format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
# httpx loguea URLs completas (la de Telegram lleva el token): silenciarlo
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("run_once")

DRY_RUN = os.getenv("DRY_RUN") == "1"
MAX_MINTS = 30            # tope de consultas de pares por pasada
MAX_SEARCH_KEYWORDS = 12  # búsquedas por keyword por pasada (rotan entre corridas)
FAIL_ALERT_AT = 3         # avisar tras N pasadas seguidas fallando


async def say(text):
    """Envía a Telegram (o imprime en DRY_RUN). Devuelve True si salió bien."""
    if DRY_RUN:
        print("\n--- [DRY_RUN] mensaje ---\n" + text + "\n")
        return True
    return await notify.send(text)


async def health(st, source, error):
    """Avisa por Telegram cuando una fuente falla varias pasadas seguidas y cuando se recupera."""
    n = st["fails"].get(source, 0)
    if error:
        st["fails"][source] = n + 1
        log.warning("fuente %s falló (%s) x%d", source, error, n + 1)
        if n + 1 == FAIL_ALERT_AT:
            await say(f"⚠️ Fuente caída: {source} ({error}). Sigo con las demás.")
    else:
        if n >= FAIL_ALERT_AT:
            await say(f"✅ Fuente recuperada: {source}")
        st["fails"][source] = 0


def fmt_age(ms):
    h = (time.time() * 1000 - ms) / 3.6e6
    return f"{h * 60:.0f} min" if h < 1 else f"{h:.1f} h"


def pair_ok(p):
    """Filtros básicos: tiene fecha, es reciente y tiene liquidez mínima."""
    if not p or not p.get("pairCreatedAt"):
        return False
    age_h = (time.time() * 1000 - p["pairCreatedAt"]) / 3.6e6
    return age_h <= config.MAX_AGE_HOURS and ((p.get("liquidity") or {}).get("usd") or 0) >= config.MIN_LIQUIDITY_USD


async def alert(client, st, pair, event):
    """Pide el riesgo, arma el mensaje y lo envía. Solo registra la alerta si el envío salió bien."""
    mint = pair["baseToken"]["address"]
    try:
        rep = await risk.fetch_report(client, mint)
        await health(st, "rugcheck", None)
    except Exception as e:
        rep = None
        await health(st, "rugcheck", type(e).__name__)
    color, notes, holders, top10 = risk.evaluate(rep)
    a = dict(mint=mint, ts=time.time(), name=pair["baseToken"].get("name"),
             symbol=pair["baseToken"].get("symbol"), event=event,
             created_at=pair["pairCreatedAt"], volume_24h=(pair.get("volume") or {}).get("h24", 0),
             liquidity=(pair.get("liquidity") or {}).get("usd", 0), holders=holders, top10=top10,
             risk=color, risk_notes="; ".join(notes), url=pair["url"])
    msg = (f"{color} {a['name']} (${a['symbol']})\n"
           f"Evento: {event}\n"
           f"Edad: {fmt_age(a['created_at'])} · Vol 24h: ${a['volume_24h']:,.0f} · Liq: ${a['liquidity']:,.0f}\n"
           f"Holders: {holders if holders is not None else '?'} · Top10: {top10 if top10 is not None else '?'}%\n"
           + (f"Riesgo: {', '.join(notes)}\n" if notes else "Riesgo: sin banderas\n")
           + a["url"])
    if await say(msg):
        st["alerts"].insert(0, a)
        st["alerted"][mint] = a["ts"]
        log.info("ALERTA %s %s (%s)", color, a["symbol"], event)
    else:
        log.error("no se pudo enviar la alerta de %s; se reintenta en la próxima pasada", a["symbol"])


async def run(client, st):
    kws, errs = await events.build_keywords(client)
    await health(st, "eventos(RSS/partidos)", "; ".join(errs) or None)
    if not kws:
        log.warning("sin keywords esta pasada")
        return
    log.info("%d keywords activas", len(kws))
    now = time.time()
    cands = []  # (pair, evento)

    # 1) tokens con perfil/boost nuevos en DexScreener
    mints, merrs = await sources.new_mints(client)
    for s in ("dex-profiles", "dex-boosts"):
        await health(st, s, merrs.get(s))
    todo = [m for m in mints if m not in st["alerted"] and m not in st["seen"]][:MAX_MINTS]
    for m in todo:
        try:
            p = await sources.pair_for_mint(client, m)
            await health(st, "dex-pairs", None)
        except Exception as e:
            await health(st, "dex-pairs", type(e).__name__)
            continue
        st["seen"][m] = now
        if pair_ok(p) and (ev := events.match(p["baseToken"].get("name"), p["baseToken"].get("symbol"), kws)):
            cands.append((p, ev))

    # 2) búsqueda directa por keyword (rota entre corridas para respetar el rate limit)
    klist = sorted(kws)
    n = min(MAX_SEARCH_KEYWORDS, len(klist))
    start = st.get("rot", 0) % len(klist)
    chunk = [klist[(start + i) % len(klist)] for i in range(n)]
    st["rot"] = (start + n) % len(klist)
    for kw in chunk:
        try:
            for p in await sources.search_pairs(client, kw):
                if pair_ok(p) and (ev := events.match(p["baseToken"].get("name"), p["baseToken"].get("symbol"), kws)):
                    cands.append((p, ev))
            await health(st, "dex-search", None)
        except Exception as e:
            await health(st, "dex-search", type(e).__name__)

    # 3) alertar (una sola vez por mint)
    done = set()
    for p, ev in cands:
        m = p["baseToken"]["address"]
        if m in done or m in st["alerted"]:
            continue
        done.add(m)
        await alert(client, st, p, ev)


async def main():
    if not DRY_RUN and not (config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID):
        log.error("Faltan TELEGRAM_TOKEN / TELEGRAM_CHAT_ID (Secrets de GitHub o .env local)")
        sys.exit(1)
    if os.getenv("TEST_TELEGRAM") == "true":   # botón "Run workflow" con test_telegram marcado
        ok = await notify.send("✅ MemeRadar: prueba de Telegram desde GitHub Actions")
        log.info("prueba de Telegram: %s", "OK" if ok else "FALLÓ (ver error arriba)")
        sys.exit(0 if ok else 1)
    st = state.load()
    async with httpx.AsyncClient(headers={"User-Agent": "meme-radar/1.0"}) as client:
        await run(client, st)
    if DRY_RUN:
        log.info("DRY_RUN: no se guarda el estado")
    else:
        state.save(st)
        log.info("estado guardado (%d alertas)", len(st["alerts"]))


if __name__ == "__main__":
    asyncio.run(main())
