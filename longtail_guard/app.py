"""SATPAM - Refusal Court of the Long Tail.

CLI: fixture mode (default, offline) or live CoinGecko Demo mode.

  python3 -m longtail_guard.app                 # fixture demo
  COINGECKO_API_KEY=... python3 -m longtail_guard.app --live
Outputs: terminal table, output/report.json, output/dashboard.html,
output/paper-ledger.json. Paper trading only; nothing is signed or sent.
"""
import argparse
import html
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from longtail_guard.coingecko import CoinGeckoClient, MissingApiKey
from longtail_guard.engine import (PaperLedger, TokenSnapshot, door_list,
                                   rank_tokens, verdicts_to_json)
from longtail_guard.universe import classify_universe
from longtail_guard.solana import explorer_url, is_valid_mint

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_fixture():
    with open(os.path.join(ROOT, "data", "fixture_solana_longtail.json")) as f:
        data = json.load(f)
    return [TokenSnapshot(source=data["source"], fetched_at=data["fetched_at"],
                          **t) for t in data["tokens"]], data["warning"]


def load_mint_map():
    """coin_id -> {mint, mint_source, verified_via} from data/mint_map.json.

    Built by scripts/run_live.py (Jupiter verified list match, displayed
    mints cross-checked via CoinGecko /coins/solana/contract/{mint}).
    Missing file = empty map; verdicts then honestly show mint n/a.
    """
    path = os.path.join(ROOT, "data", "mint_map.json")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f).get("mints", {})


def snapshot_from_market_row(r, fetched_at, mint_map=None, source="coingecko-demo"):
    mint_map = mint_map or {}
    entry = mint_map.get(r["id"], {})
    category, _ = classify_universe(r["id"], r.get("symbol", ""),
                                    r.get("name", ""))
    return TokenSnapshot(
        coin_id=r["id"], symbol=r.get("symbol", "?"), name=r.get("name", ""),
        mint=entry.get("mint", ""),
        mint_source=entry.get("mint_source", ""),
        category=category,
        price_usd=r.get("current_price") or 0,
        market_cap_usd=r.get("market_cap") or 0,
        fdv_usd=r.get("fully_diluted_valuation") or 0,
        volume_24h_usd=r.get("total_volume") or 0,
        change_24h_pct=r.get("price_change_percentage_24h_in_currency") or 0,
        change_7d_pct=r.get("price_change_percentage_7d_in_currency") or 0,
        ath_change_pct=r.get("ath_change_percentage") or 0,
        source=source, fetched_at=fetched_at)


def load_live(client, per_page=250):
    now = datetime.now(timezone.utc).isoformat()
    rows = client.solana_markets(per_page=per_page)
    mint_map = load_mint_map()
    tokens = [snapshot_from_market_row(r, now, mint_map) for r in rows]
    return tokens, f"live CoinGecko Demo data fetched {now}"


VERDICT_ID = {"BLOCK": "DITOLAK DI PINTU", "WATCH": "TUNGGU DI LUAR",
              "ALLOW_PAPER": "MASUK (PAPER SAJA)",
              "OUT_OF_SCOPE": "DI LUAR YURISDIKSI"}


def dashboard_html(verdicts, tokens, banner):
    """The door list: refused first, scores second. Paper court record."""
    by_id = {t.coin_id: t for t in tokens}
    color = {"ALLOW_PAPER": "#1c6b3a", "WATCH": "#a66a00", "BLOCK": "#b21818",
             "OUT_OF_SCOPE": "#6b6b66"}
    counts = {d: sum(1 for v in verdicts if v.decision == d)
              for d in VERDICT_ID}
    order = {"BLOCK": 0, "WATCH": 1, "ALLOW_PAPER": 2, "OUT_OF_SCOPE": 3}
    door = sorted(verdicts, key=lambda v: (order[v.decision], -v.score))
    rows = []
    for v in door:
        t = by_id[v.coin_id]
        link = (f'<a href="{explorer_url(t.mint)}">Solscan</a>'
                if is_valid_mint(t.mint) else "mint not resolved")
        rows.append(
            f"<tr><td><b>{html.escape(v.symbol)}</b><br>"
            f"{html.escape(t.name)}</td>"
            f"<td>{v.score}</td><td>{v.grade}</td>"
            f'<td style="color:{color[v.decision]}"><b>'
            f"{VERDICT_ID[v.decision]}</b><br><small>{v.decision}</small></td>"
            f"<td>{v.max_paper_allocation_pct:.0f}%</td>"
            f"<td>{html.escape('; '.join(v.reasons))}</td><td>{link}</td></tr>")
    hero = next((v for v in door if v.decision == "BLOCK"), None)
    hero_line = (f"Score {hero.score}. Still not getting in. "
                 f"{html.escape(hero.symbol)} was turned away: "
                 f"{html.escape(hero.reasons[0])}." if hero else "")
    return f"""<!doctype html><html><head><meta charset="utf-8">
<title>SATPAM - Refusal Court of the Long Tail</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem;background:#f4ecd8;color:#1a1a18}}
table{{border-collapse:collapse;width:100%;background:#fcf8ec}}
td,th{{border:1px solid #c9bea0;padding:.5rem;text-align:left}}
.banner{{background:#122036;color:#f5c518;padding:.7rem;border-radius:.5rem}}
.stamp{{display:inline-block;border:4px solid #b21818;color:#b21818;
padding:.2rem .8rem;border-radius:.4rem;transform:rotate(-3deg);
font-weight:800;letter-spacing:.05em}}a{{color:#122036}}</style></head>
<body><h1>SATPAM - Refusal Court of the Long Tail</h1>
<p><i>Satpam</i> is Indonesian for the guard at the gate. The score measures
temptation; the gate makes the decision. Paper only - nothing is signed.</p>
<p class="stamp">DITOLAK DI PINTU</p>
<p><b>{hero_line}</b></p>
<p class="banner">{html.escape(banner)}</p>
<p><b>{counts['BLOCK']} ditolak di pintu</b> - {counts['WATCH']} tunggu
di luar - {counts['ALLOW_PAPER']} masuk (paper saja) -
{counts['OUT_OF_SCOPE']} di luar yurisdiksi (stablecoin/tokenized/RWA/
wrapped/LST, tidak pernah masuk daftar pintu), of
{len(verdicts)} checked.</p>
<table><tr><th>Token</th><th>Temptation score</th><th>Grade</th>
<th>Door decision</th><th>Max paper alloc</th>
<th>Akta penolakan / reasons</th><th>Solana</th></tr>
{''.join(rows)}</table>
<p>Every verdict records source + fetched_at + mint in report.json; paper
entries are hash-chained in paper-ledger.json. A refusal is a rule-based
decision at a stated timestamp, not a scam verdict or financial advice.</p>
<p><b>Data provided by CoinGecko.</b></p></body></html>"""

def main(argv=None):
    ap = argparse.ArgumentParser(
        description="SATPAM - Refusal Court of the Long Tail")
    ap.add_argument("--live", action="store_true",
                    help="use CoinGecko Demo API (needs COINGECKO_API_KEY)")
    ap.add_argument("--out", default=os.path.join(ROOT, "output"))
    args = ap.parse_args(argv)

    if args.live:
        try:
            tokens, banner = load_live(CoinGeckoClient())
        except MissingApiKey as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 2
    else:
        tokens, banner = load_fixture()

    verdicts = rank_tokens(tokens)
    print(f"SATPAM - Refusal Court of the Long Tail\n{banner}\n")
    for v in verdicts:
        print(f"{v.symbol:6} score={v.score:3} grade={v.grade} "
              f"{v.decision:11} alloc<={v.max_paper_allocation_pct:.0f}%  "
              f"{v.reasons[0]}")

    # Paper ledger: top-10 ALLOW door list only, never every ALLOW and
    # never an OUT_OF_SCOPE stablecoin/tokenized share.
    ledger = PaperLedger()
    by_id = {t.coin_id: t for t in tokens}
    for v in door_list(verdicts):
        if v.decision == "ALLOW_PAPER":
            notional = 10_000 * v.max_paper_allocation_pct / 100.0
            ledger.record(v, "PAPER_BUY", notional,
                          by_id[v.coin_id].price_usd,
                          by_id[v.coin_id].fetched_at)
    assert ledger.verify(), "ledger hash chain broken"

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "report.json"), "w") as f:
        f.write(verdicts_to_json(verdicts))
    with open(os.path.join(args.out, "dashboard.html"), "w") as f:
        f.write(dashboard_html(verdicts, tokens, banner))
    with open(os.path.join(args.out, "paper-ledger.json"), "w") as f:
        f.write(ledger.to_json())
    print(f"\nWrote report.json, dashboard.html, paper-ledger.json "
          f"({len(ledger.entries)} paper buys from the door list, "
          f"chain verified) to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
