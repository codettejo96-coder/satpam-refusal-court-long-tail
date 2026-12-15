#!/usr/bin/env python3
"""Live run for the Refusal Court: one consistent set of numbers.

Pipeline (read-only everywhere; nothing signed, sent, or traded):
  1. CoinGecko via the registered connector helper (ping first, then
     markets --per-page 250). The key never touches this script.
  2. Universe screen: stablecoins / tokenized equities / RWA / wrapped /
     LST receipts become OUT_OF_SCOPE before scoring (see universe.py).
  3. Mint resolution: Jupiter verified-token list (one bulk call), matched
     by exact symbol + name + market-cap proximity. Mints that will be
     displayed (door list, hero refusals, exhibit) are cross-checked with
     CoinGecko /coins/solana/contract/{mint} through the helper; a mint
     whose contract resolves to a different coin id is dropped, not shown.
  4. Gate + top-10 ALLOW door list -> hash-chained paper ledger.
  5. One-mint on-chain exhibit (default FIGHT): Solana RPC parsed mint
     account (authorities/supply), holder concentration and exit
     indication from labelled public sources. Indication, not accusation.
     Cached to output-live/exhibit-onchain.json; `--replay` re-reads the
     cache offline and prints the same exhibit without any network call.

Outputs: data/mint_map.json, output-live/{LIVE-RUN.json, report.json,
paper-ledger.json, dashboard.html, exhibit-onchain.json, raw-markets.json}.
LIVE-RUN.json is the single source for every headline number.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from longtail_guard.app import dashboard_html, snapshot_from_market_row
from longtail_guard.engine import (MCAP_MAX, MCAP_MIN, PaperLedger, door_list,
                                   rank_tokens, verdicts_to_json)
from longtail_guard.solana import (SolanaRpc, concentration, exit_indication,
                                   explorer_url, is_valid_mint,
                                   parse_mint_account)
from longtail_guard.universe import LONG_TAIL, classify_universe

HELPER = os.path.expanduser(
    "~/workspace/custom-connectors/custom.coingecko/bin/coingecko.py")
JUPITER_VERIFIED = "https://lite-api.jup.ag/tokens/v2/tag?query=verified"
OUT = os.path.join(ROOT, "output-live")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def helper(*args):
    """Call the registered CoinGecko connector helper; parse its JSON."""
    out = subprocess.run([sys.executable, HELPER, *args],
                         capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(f"helper {args} failed: {out.stderr.strip()[:300]}")
    return json.loads(out.stdout)


def http_json(url, timeout=30):
    req = urllib.request.Request(
        url, headers={"User-Agent": "longtail-guard/0.2",
                      "accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _norm_name(text):
    return "".join(c for c in (text or "").lower() if c.isalnum())


def match_mints(rows, jupiter_tokens):
    """coin_id -> mint entry, matched on exact symbol + name/mcap evidence."""
    by_symbol = {}
    for tok in jupiter_tokens:
        by_symbol.setdefault(
            (tok.get("symbol") or "").upper().lstrip("$"), []).append(tok)
    mints, unmatched = {}, []
    for r in rows:
        cands = by_symbol.get((r.get("symbol") or "").upper().lstrip("$"), [])
        best, best_key = None, None
        for tok in cands:
            if not is_valid_mint(tok.get("id", "")):
                continue
            name_match = _norm_name(tok.get("name")) == _norm_name(r.get("name"))
            jm, cm = tok.get("mcap") or 0, r.get("market_cap") or 0
            log_diff = abs(math.log10(jm / cm)) if jm and cm else 9.9
            key = (0 if name_match else 1, log_diff)
            if best_key is None or key < best_key:
                best, best_key = tok, key
        if best is None:
            unmatched.append(r["id"])
            continue
        name_match = best_key[0] == 0
        ratio_ok = best_key[1] <= math.log10(5)  # within 5x mcap
        if not (name_match or ratio_ok):
            unmatched.append(r["id"])
            continue
        mints[r["id"]] = {
            "mint": best["id"],
            "mint_source": "jupiter-verified-list match "
                           f"({'exact name' if name_match else 'symbol+mcap'}"
                           f", mcap log10 diff {best_key[1]:.2f})",
            "jupiter": {"name": best.get("name"), "symbol": best.get("symbol"),
                        "mcap_usd": best.get("mcap"),
                        "liquidity_usd": best.get("liquidity"),
                        "holder_count": best.get("holderCount"),
                        "mint_authority": best.get("mintAuthority")},
        }
    return mints, unmatched


def verify_displayed_mints(coin_ids, mints):
    """Cross-check displayed mints via CoinGecko contract endpoint.

    Returns (verified, dropped): a mint resolving to another coin id is
    removed from the map so it is never displayed as fact.
    """
    verified, dropped = [], []
    for cid in coin_ids:
        entry = mints.get(cid)
        if not entry:
            continue
        try:
            data = helper("contract", entry["mint"])
        except Exception as exc:  # keep mint, label unverified, do not hide
            entry["verified_via"] = f"contract check failed: {exc}"[:160]
            continue
        if data.get("id") == cid:
            entry["verified_via"] = "coingecko /coins/solana/contract/{mint}"
            entry["mint_source"] += "; verified by CoinGecko contract lookup"
            verified.append(cid)
        else:
            dropped.append({"coin_id": cid, "mint": entry["mint"],
                            "contract_resolved_to": data.get("id")})
            del mints[cid]
    return verified, dropped


def dex_fallback_mints(rows, mints):
    """Resolve remaining in-scope mints via DexScreener search, proven by
    CoinGecko contract lookup. A candidate is accepted ONLY if
    /coins/solana/contract/{mint} resolves back to the same coin id."""
    import urllib.parse
    resolved = []
    for r in rows:
        if r["id"] in mints:
            continue
        category, _ = classify_universe(r["id"], r.get("symbol", ""),
                                        r.get("name", ""))
        if category != LONG_TAIL:
            continue
        try:
            data = http_json("https://api.dexscreener.com/latest/dex/search?q="
                             + urllib.parse.quote(r.get("name") or r["id"]))
        except Exception:
            continue
        pairs = [p for p in (data.get("pairs") or [])
                 if p.get("chainId") == "solana"
                 and (p.get("baseToken") or {}).get("symbol", "")
                 .upper().lstrip("$") == (r.get("symbol") or "").upper()]
        pairs.sort(key=lambda p: -((p.get("liquidity") or {}).get("usd") or 0))
        for pair in pairs[:2]:
            mint = pair["baseToken"]["address"]
            if not is_valid_mint(mint):
                continue
            try:
                contract = helper("contract", mint)
            except Exception:
                continue
            if contract.get("id") == r["id"]:
                mints[r["id"]] = {
                    "mint": mint,
                    "mint_source": "DexScreener search candidate; verified "
                                   "by CoinGecko contract lookup",
                    "verified_via": "coingecko /coins/solana/contract/{mint}",
                    "jupiter": {}}
                resolved.append(r["id"])
                break
    return resolved


def build_exhibit(token, verdict, mint_entry):
    """One-mint on-chain exhibit. Read-only; every figure source-labelled."""
    mint = mint_entry["mint"]
    fetched = now_iso()
    rpc = SolanaRpc()
    exhibit = {
        "label": "INDICATION ONLY — structure, not accusation; not a "
                 "scam/rug/bandar verdict and not financial advice",
        "coin_id": token.coin_id, "symbol": verdict.symbol, "name": token.name,
        "mint": mint, "solscan": explorer_url(mint),
        "gate_decision": verdict.decision, "temptation_score": verdict.score,
        "gate_reasons": verdict.reasons,
        "coingecko": {"price_usd": token.price_usd,
                      "market_cap_usd": token.market_cap_usd,
                      "fdv_usd": token.fdv_usd,
                      "volume_24h_usd": token.volume_24h_usd,
                      "change_7d_pct": token.change_7d_pct,
                      "ath_change_pct": token.ath_change_pct},
        "fetched_at": fetched,
        "sources": {},
    }
    # Authority + supply straight from Solana RPC (parsed mint account).
    try:
        acct = rpc.mint_account(mint)
        exhibit["authority"] = parse_mint_account(acct)
        exhibit["authority"]["source"] = (
            "Solana RPC getAccountInfo jsonParsed "
            "(api.mainnet-beta.solana.com)")
        exhibit["sources"]["rpc_slot"] = (acct.get("context") or {}).get("slot")
    except Exception as exc:
        exhibit["authority"] = {"error": str(exc)[:200]}
    try:
        supply = rpc.token_supply(mint)
        exhibit["supply"] = supply.get("value")
        exhibit["sources"]["supply"] = "Solana RPC getTokenSupply"
    except Exception as exc:
        exhibit["supply"] = {"error": str(exc)[:200]}
    # Largest accounts: public RPC rate-limits this; record, don't invent.
    try:
        largest = rpc.largest_accounts(mint)
        exhibit["largest_accounts_rpc"] = largest.get("value")
    except Exception as exc:
        exhibit["largest_accounts_rpc"] = {
            "error": str(exc)[:200],
            "note": "public RPC refused/rate-limited getTokenLargestAccounts; "
                    "concentration below uses a labelled public source"}
    # Holder concentration + liquidity from RugCheck public report.
    try:
        rc = http_json(f"https://api.rugcheck.xyz/v1/tokens/{mint}/report")
        holders = rc.get("topHolders") or []
        exhibit["holder_concentration"] = concentration(holders)
        exhibit["holder_concentration"]["source"] = (
            "RugCheck public report topHolders (token accounts)")
        exhibit["holder_concentration"]["total_holders_reported"] = \
            rc.get("totalHolders")
        exhibit["top_holders"] = [
            {"owner": h.get("owner"), "pct": h.get("pct"),
             "ui_amount": h.get("uiAmount")} for h in holders[:20]]
        exhibit["liquidity"] = {
            "total_market_liquidity_usd": rc.get("totalMarketLiquidity"),
            "source": "RugCheck public report totalMarketLiquidity"}
        exhibit["creator"] = rc.get("creator")
        exhibit["creator_balance_raw"] = rc.get("creatorBalance")
    except Exception as exc:
        exhibit["holder_concentration"] = {"error": str(exc)[:200]}
        exhibit["liquidity"] = {}
    # DEX pairs as a second exit reading.
    try:
        dex = http_json(f"https://api.dexscreener.com/latest/dex/tokens/{mint}")
        pairs = sorted(dex.get("pairs") or [],
                       key=lambda p: -((p.get("liquidity") or {})
                                       .get("usd") or 0))
        exhibit["dex_pairs_top"] = [
            {"dex": p.get("dexId"),
             "liquidity_usd": (p.get("liquidity") or {}).get("usd"),
             "volume_24h_usd": (p.get("volume") or {}).get("h24"),
             "price_usd": p.get("priceUsd")} for p in pairs[:5]]
        exhibit["dex_pairs_count"] = len(pairs)
    except Exception as exc:
        exhibit["dex_pairs_top"] = [{"error": str(exc)[:200]}]
    liq = (exhibit.get("liquidity") or {}).get("total_market_liquidity_usd")
    exhibit["exit"] = exit_indication(token.market_cap_usd, liq,
                                      token.volume_24h_usd)
    exhibit["jupiter"] = mint_entry.get("jupiter", {})
    return exhibit


def replay():
    with open(os.path.join(OUT, "exhibit-onchain.json")) as f:
        ex = json.load(f)
    with open(os.path.join(OUT, "LIVE-RUN.json")) as f:
        run = json.load(f)
    print(f"REPLAY (offline cache, fetched {ex['fetched_at']})")
    print(f"run fetched_at={run['fetched_at']} band={run['band_tokens']} "
          f"decisions={run['decisions']}")
    print(f"exhibit {ex['symbol']} mint={ex['mint']} "
          f"decision={ex['gate_decision']} score={ex['temptation_score']}")
    print(f"authority={ex.get('authority')}")
    print(f"concentration={ex.get('holder_concentration')}")
    print(f"exit={ex.get('exit')}")
    print(ex["label"])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Refusal Court live run")
    ap.add_argument("--exhibit-symbol", default="FIGHT")
    ap.add_argument("--replay", action="store_true",
                    help="offline: re-read cached exhibit + LIVE-RUN")
    args = ap.parse_args(argv)
    if args.replay:
        return replay()

    ping = helper("ping")
    print(f"ping: {ping}")
    rows = helper("markets", "--per-page", "250")
    fetched_at = now_iso()
    band = [r for r in rows
            if r.get("market_cap") and MCAP_MIN <= r["market_cap"] <= MCAP_MAX]
    above = [r for r in rows if (r.get("market_cap") or 0) > MCAP_MAX]
    print(f"markets rows={len(rows)} band={len(band)} above_band={len(above)}")

    jupiter = http_json(JUPITER_VERIFIED, timeout=60)
    print(f"jupiter verified tokens={len(jupiter)}")
    mints, unmatched = match_mints(band, jupiter)
    print(f"mint matched={len(mints)}/{len(band)} unmatched={len(unmatched)}")
    dex_resolved = dex_fallback_mints(band, mints)
    unmatched = [c for c in unmatched if c not in mints]
    print(f"dex fallback resolved={dex_resolved} "
          f"mint now={len(mints)}/{len(band)}")

    tokens = [snapshot_from_market_row(r, fetched_at, mints,
                                       source="coingecko-demo-live")
              for r in band]
    verdicts = rank_tokens(tokens)
    door = door_list(verdicts)
    hero_refused = sorted([v for v in verdicts if v.decision == "BLOCK"],
                          key=lambda v: -v.score)[:3]
    exhibit_v = next((v for v in verdicts
                      if v.symbol == args.exhibit_symbol.upper()), None)
    if exhibit_v is None or exhibit_v.coin_id not in mints:
        raise SystemExit(f"exhibit {args.exhibit_symbol} not in band/mints")

    display_ids = list(dict.fromkeys(
        [v.coin_id for v in door] + [v.coin_id for v in hero_refused]
        + [exhibit_v.coin_id]))
    verified, dropped = verify_displayed_mints(display_ids, mints)
    print(f"contract-verified displayed mints={verified} dropped={dropped}")

    # Rebuild snapshots/verdicts after any mint drops: one consistent set.
    tokens = [snapshot_from_market_row(r, fetched_at, mints,
                                       source="coingecko-demo-live")
              for r in band]
    verdicts = rank_tokens(tokens)
    door = door_list(verdicts)
    hero_refused = sorted([v for v in verdicts if v.decision == "BLOCK"],
                          key=lambda v: -v.score)[:3]
    by_id = {t.coin_id: t for t in tokens}
    exhibit_v = next(v for v in verdicts
                     if v.symbol == args.exhibit_symbol.upper())
    exhibit = build_exhibit(by_id[exhibit_v.coin_id], exhibit_v,
                            mints[exhibit_v.coin_id])

    # CoinGecko token-price cross-check for the door list (one batch call).
    door_mints = [mints[v.coin_id]["mint"] for v in door
                  if v.coin_id in mints]
    token_price = {}
    if door_mints:
        try:
            token_price = helper("token-price", *door_mints)
        except Exception as exc:
            token_price = {"error": str(exc)[:200]}

    ledger = PaperLedger()
    for v in door:
        ledger.record(v, "PAPER_BUY",
                      10_000 * v.max_paper_allocation_pct / 100.0,
                      by_id[v.coin_id].price_usd, fetched_at)
    assert ledger.verify(), "ledger hash chain broken"

    decisions = Counter(v.decision for v in verdicts)
    categories = Counter(t.category for t in tokens)
    in_scope = [t for t in tokens if t.category == LONG_TAIL]
    mint_cov = {
        "band_with_mint": sum(1 for t in tokens if t.mint),
        "band_total": len(tokens),
        "in_scope_with_mint": sum(1 for t in in_scope if t.mint),
        "in_scope_total": len(in_scope),
        "door_with_mint": sum(1 for v in door if v.provenance.get("mint")),
        "door_total": len(door),
        "contract_verified_displayed": verified,
        "contract_dropped": dropped,
        "unmatched_coin_ids": unmatched,
    }
    banner = (f"Live CoinGecko Demo data fetched {fetched_at}. "
              f"{len(band)} tokens in the $1M-$500M band stood trial; "
              f"{decisions.get('BLOCK', 0)} refused, "
              f"{decisions.get('OUT_OF_SCOPE', 0)} out of scope "
              f"(stablecoin/tokenized/RWA/wrapped/LST), "
              f"{decisions.get('ALLOW_PAPER', 0)} allowed on paper. "
              "Market data: CoinGecko.")
    live_run = {
        "fetched_at": fetched_at,
        "source": "CoinGecko Demo API /coins/markets "
                  "category=solana-ecosystem per_page=250 via registered "
                  "connector helper (ping first)",
        "attribution": "Market data: CoinGecko (https://www.coingecko.com)",
        "markets_rows": len(rows),
        "above_band_excluded": len(above),
        "band_tokens": len(band),
        "band_usd": [MCAP_MIN, MCAP_MAX],
        "categories": dict(categories),
        "in_scope_long_tail": len(in_scope),
        "decisions": {k: decisions.get(k, 0) for k in
                      ("ALLOW_PAPER", "WATCH", "BLOCK", "OUT_OF_SCOPE")},
        "door_list_top10": [
            {"symbol": v.symbol, "coin_id": v.coin_id, "score": v.score,
             "grade": v.grade, "alloc_pct": v.max_paper_allocation_pct,
             "mint": v.provenance.get("mint", ""),
             "mint_source": v.provenance.get("mint_source", "")}
            for v in door],
        "hero_refused_top3": [
            {"symbol": v.symbol, "coin_id": v.coin_id, "score": v.score,
             "reasons": v.reasons, "mint": v.provenance.get("mint", "")}
            for v in hero_refused],
        "paper_buys": len(ledger.entries),
        "mint_coverage": mint_cov,
        "door_token_price_crosscheck": token_price,
        "exhibit": {"symbol": exhibit["symbol"], "mint": exhibit["mint"],
                    "file": "exhibit-onchain.json",
                    "label": exhibit["label"]},
    }
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(ROOT, "data", "mint_map.json"), "w") as f:
        json.dump({"generated_at": fetched_at,
                   "source": "Jupiter verified token list match; displayed "
                             "mints cross-checked via CoinGecko contract "
                             "lookup (see verified_via)",
                   "mints": mints}, f, indent=2)
    with open(os.path.join(OUT, "raw-markets.json"), "w") as f:
        json.dump({"fetched_at": fetched_at, "rows": rows}, f, indent=2)
    with open(os.path.join(OUT, "report.json"), "w") as f:
        f.write(verdicts_to_json(verdicts))
    with open(os.path.join(OUT, "paper-ledger.json"), "w") as f:
        f.write(ledger.to_json())
    with open(os.path.join(OUT, "exhibit-onchain.json"), "w") as f:
        json.dump(exhibit, f, indent=2)
    with open(os.path.join(OUT, "dashboard.html"), "w") as f:
        f.write(dashboard_html(verdicts, tokens, banner))
    with open(os.path.join(OUT, "LIVE-RUN.json"), "w") as f:
        json.dump(live_run, f, indent=2)
    print(json.dumps({k: live_run[k] for k in
                      ("fetched_at", "markets_rows", "band_tokens",
                       "categories", "decisions", "paper_buys")}, indent=2))
    print("door:", [(v.symbol, v.score) for v in door])
    print("hero refused:", [(v.symbol, v.score) for v in hero_refused])
    print(f"mint coverage: {mint_cov['band_with_mint']}/{len(band)} band, "
          f"{mint_cov['in_scope_with_mint']}/{len(in_scope)} in-scope, "
          f"{mint_cov['door_with_mint']}/{len(door)} door")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
