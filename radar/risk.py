"""Chequeo de riesgo con RugCheck (endpoint público /v1/tokens/{mint}/report)."""
import logging
from . import config

log = logging.getLogger("risk")


async def fetch_report(client, mint):
    r = await client.get(f"https://api.rugcheck.xyz/v1/tokens/{mint}/report", timeout=30)
    r.raise_for_status()
    return r.json()


def evaluate(rep):
    """Devuelve (semáforo, notas, holders, top10%) a partir del reporte, o sin datos si rep es None."""
    if rep is None:
        return "🟡", ["sin datos de RugCheck"], None, None
    notes, red, yellow = [], False, False

    # Top 10 sin contar pools/AMM (si no, el pool siempre infla el número)
    pools = {m.get("pubkey") for m in rep.get("markets") or []}
    pools |= {a for a, v in (rep.get("knownAccounts") or {}).items() if v.get("type") == "AMM"}
    holders = [h for h in rep.get("topHolders") or [] if h.get("owner") not in pools and h.get("address") not in pools]
    top10 = round(sum(h.get("pct", 0) for h in holders[:10]), 1)
    if top10 >= config.TOP10_RED:
        red = True; notes.append(f"top10 concentra {top10}%")
    elif top10 >= config.TOP10_YELLOW:
        yellow = True; notes.append(f"top10 {top10}%")

    if rep.get("mintAuthority"):
        red = True; notes.append("mint authority ACTIVA")
    if rep.get("freezeAuthority"):
        yellow = True; notes.append("freeze authority activa")

    # LP bloqueado del mercado más líquido
    mk = [m for m in rep.get("markets") or [] if m.get("lp")]
    if mk:
        best = max(mk, key=lambda m: (m["lp"].get("quoteUSD") or 0) + (m["lp"].get("baseUSD") or 0))
        locked = best["lp"].get("lpLockedPct")
        if locked is not None and locked < config.LP_LOCK_MIN:
            red = True; notes.append(f"liquidez desbloqueada (LP lock {locked:.0f}%)")

    for r in rep.get("risks") or []:
        if r.get("level") == "danger":
            red = True; notes.append(r.get("name", "riesgo"))
        elif r.get("level") == "warn":
            yellow = True; notes.append(r.get("name", "aviso"))
    if rep.get("rugged"):
        red = True; notes.append("RUGGED")

    color = "🔴" if red else "🟡" if yellow else "🟢"
    return color, notes, rep.get("totalHolders"), top10
