"""Tokens nuevos en Solana vía DexScreener (API pública, 60 req/min por endpoint)."""
import asyncio
import logging
import time

BASE = "https://api.dexscreener.com"
log = logging.getLogger("sources")
_last = 0.0


async def _get(client, path, **params):
    """GET con pausa de ~1.1 s entre llamadas para respetar el límite de 60/min."""
    global _last
    wait = 1.1 - (time.monotonic() - _last)
    if wait > 0:
        await asyncio.sleep(wait)
    _last = time.monotonic()
    r = await client.get(BASE + path, params=params or None, timeout=20)
    r.raise_for_status()
    return r.json()


def _best_pair(pairs):
    """De todos los pares de un token, el de mayor liquidez en Solana."""
    sol = [p for p in pairs if p.get("chainId") == "solana"]
    return max(sol, key=lambda p: (p.get("liquidity") or {}).get("usd") or 0, default=None)


async def pair_for_mint(client, mint):
    return _best_pair(await _get(client, f"/token-pairs/v1/solana/{mint}"))


async def new_mints(client):
    """Mints de Solana con perfil nuevo o boost reciente. Devuelve (mints, errores por fuente)."""
    mints, errs = [], {}
    for name, path in (("dex-profiles", "/token-profiles/latest/v1"),
                       ("dex-boosts", "/token-boosts/latest/v1")):
        try:
            mints += [t["tokenAddress"] for t in await _get(client, path) if t.get("chainId") == "solana"]
        except Exception as e:
            errs[name] = type(e).__name__
    return list(dict.fromkeys(mints)), errs   # sin duplicados, conserva orden


async def search_pairs(client, keyword):
    """Búsqueda directa por keyword; devuelve pares de Solana."""
    data = await _get(client, "/latest/dex/search", q=f"{keyword} solana")
    return [p for p in data.get("pairs", []) if p.get("chainId") == "solana"]
