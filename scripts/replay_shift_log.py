"""REPLAY/STRESS shift log: prove the watch moves, honestly labelled.

  python3 scripts/replay_shift_log.py

Base numbers are the committed LIVE run (output-live/report.json,
2026-12-14 20:02 UTC, 218 tokens). On top of that base this script runs
two deterministic REPLAY/STRESS cycles: a handful of documented
perturbations, everything else held at its live value and re-observed
fresh. This is NOT a second live run and NOT historical data — it is a
stress replay that exercises the state machine (evict, expire, parole
denied, probation, admit, cooldown) so the transitions can be verified
offline before any live watch is claimed.

Outputs (both stamped REPLAY/STRESS):
  output-replay/shift-log.json   hash-chained aktas + provenance
  output-replay/shift-log.html   the SHIFT LOG rail, same aktas
Offline only: no network, no key.
"""
import copy
import html
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from longtail_guard.watch import Watch, verify_chain  # noqa: E402

LABEL = "REPLAY/STRESS"
BASE_AT = "2026-12-14T20:02:01.637768+00:00"  # live run fetched_at


def base_fields(verdict):
    """Structural fields parsed from the live verdict's own reasons."""
    text = "; ".join(verdict["reasons"])
    fields = {}
    for key, pattern in (
            ("turnover_pct_of_mcap", r"turnover ([\d.]+)% of mcap"),
            ("fdv_mcap_x", r"FDV/mcap ([\d.]+)x"),
            ("change_7d_pct", r"7d ([+-][\d.]+)%"),
            ("ath_change_pct", r"ATH (-?\d+)%")):
        match = re.search(pattern, text)
        if match:
            fields[key] = float(match.group(1))
    return fields


def snapshot(verdicts, at, perturbations=None):
    """Deep-copy verdicts, stamp data_as_of, apply documented changes."""
    out = []
    for verdict in verdicts:
        v = copy.deepcopy(verdict)
        v["fields"] = base_fields(v)
        v["data_as_of"] = at
        change = (perturbations or {}).get(v["symbol"])
        if change:
            change(v)
        out.append(v)
    return {"fetched_at": at, "label": LABEL, "verdicts": out}


def perturb_fight(v):
    # Live base: ALLOW_PAPER 86, turnover 24.46% of mcap.
    v["score"] = 71
    v["decision"] = "BLOCK"
    v["fields"]["turnover_pct_of_mcap"] = 0.31
    v["reasons"] = ["illiquid: 24h turnover 0.310% of mcap (< 0.5%) — "
                    "exit may be impossible (REPLAY/STRESS perturbation)"]
    v["replay_perturbation"] = (
        "REPLAY/STRESS: turnover_pct_of_mcap 24.46 -> 0.31 (below the "
        "0.5% illiquidity hard rule), score 86 -> 71, decision "
        "ALLOW_PAPER -> BLOCK. Deterministic stress input, not observed "
        "market data.")


def perturb_woo(v):
    # Live base: BLOCK 89, ATH -99% (the hard rule that refused it).
    v["score"] = 93
    v["fields"]["change_7d_pct"] = 61.2
    v["replay_perturbation"] = (
        "REPLAY/STRESS: score 89 -> 93 and 7d momentum +47.8% -> +61.2%, "
        "but ath_change_pct unchanged at -99% and no structural "
        "evidence: temptation rose, structure did not. Deterministic "
        "stress input, not observed market data.")


def perturb_pumpcade_stale(v):
    # Live base: ALLOW_PAPER 84. Data simply stops arriving: data_as_of
    # stays at the live timestamp while the replay clock advances.
    v["data_as_of"] = BASE_AT
    v["replay_perturbation"] = (
        "REPLAY/STRESS: no new data — data_as_of frozen at the live "
        "2026-12-14T20:02:01Z timestamp while the replay clock "
        "advances past the stale threshold, then the 45-minute verdict "
        "TTL. Deterministic stress input, not observed market data.")


def perturb_kmno(v):
    # Live base: WATCH 57, turnover 1.84% of mcap, verified mint.
    v["score"] = 68
    v["decision"] = "ALLOW_PAPER"
    v["fields"]["turnover_pct_of_mcap"] = 6.20
    v["structural_evidence"] = True
    v["reasons"] = ["turnover 6.20% of mcap (REPLAY/STRESS perturbation)"]
    v["replay_perturbation"] = (
        "REPLAY/STRESS: turnover_pct_of_mcap 1.84 -> 6.20, score 57 -> "
        "68, decision WATCH -> ALLOW_PAPER, structural_evidence=true. "
        "Deterministic stress input, not observed market data.")


def perturb_kmno_cycle2(v):
    perturb_kmno(v)
    v["score"] = 69
    v["replay_perturbation"] = (
        "REPLAY/STRESS: second consecutive consistent cycle, score "
        "68 -> 69, turnover held at 6.20% of mcap. Deterministic stress "
        "input, not observed market data.")


def perturb_fight_reentry(v):
    # One cycle after eviction, FIGHT looks fine again — cooldown must
    # still refuse re-entry (anti-flap).
    v["score"] = 88
    v["decision"] = "ALLOW_PAPER"
    v["fields"]["turnover_pct_of_mcap"] = 26.10
    v["structural_evidence"] = True
    v["replay_perturbation"] = (
        "REPLAY/STRESS: turnover_pct_of_mcap 0.31 -> 26.10, score 71 -> "
        "88 one cycle after eviction, inside the anti-flap cooldown. "
        "Deterministic stress input, not observed market data.")


def build():
    report = json.load(open(os.path.join(ROOT, "output-live",
                                         "report.json")))
    base_dt = datetime.fromisoformat(BASE_AT)
    cycle1_at = (base_dt + timedelta(minutes=30)).isoformat()
    cycle2_at = (base_dt + timedelta(minutes=60)).isoformat()

    watch = Watch()  # TTL 45m, stale 15m, admit 2 cycles @ >=65, cd 2
    # Cycle 0: the LIVE base establishes state. No aktas — nothing moved.
    watch.observe(snapshot(report, BASE_AT), BASE_AT, label="LIVE-BASE")
    # Cycles 1-2: REPLAY/STRESS perturbations on the live base numbers.
    watch.observe(snapshot(report, cycle1_at, {
        "FIGHT": perturb_fight,
        "WOO": perturb_woo,
        "PUMPCADE": perturb_pumpcade_stale,
        "KMNO": perturb_kmno,
    }), cycle1_at, label=LABEL)
    watch.observe(snapshot(report, cycle2_at, {
        "FIGHT": perturb_fight_reentry,
        "WOO": perturb_woo,
        "PUMPCADE": perturb_pumpcade_stale,
        "KMNO": perturb_kmno_cycle2,
    }), cycle2_at, label=LABEL)
    return report, watch


def render_html(log):
    rows = []
    for a in log["aktas"]:
        changed = "; ".join(
            f"{html.escape(k)}: {html.escape(str(v['before']))} → "
            f"{html.escape(str(v['after']))}"
            for k, v in a["changed_fields"].items()) or "—"
        rows.append(
            "<tr>"
            f"<td>{a['seq']}</td><td>{html.escape(a['at'])}</td>"
            f"<td><strong>{html.escape(a['symbol'])}</strong></td>"
            f"<td>{html.escape(a['event'])}</td>"
            f"<td>{html.escape(a['from_state'])} → "
            f"{html.escape(a['to_state'])}</td>"
            f"<td>{html.escape(a['overlay'])}</td>"
            f"<td>{changed}</td>"
            f"<td>{html.escape(a['trigger'])}</td>"
            f"<td><code>{a['hash'][:12]}…</code></td></tr>")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>SATPAM SHIFT LOG — {LABEL}</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem;background:#101418;color:#e8e8e8}}
.banner{{background:#7a2d12;border:2px solid #ff8c42;padding:1rem;border-radius:8px}}
table{{border-collapse:collapse;width:100%;font-size:.85rem}}
th,td{{border:1px solid #444;padding:.4rem;text-align:left;vertical-align:top}}
th{{background:#1d242c}}</style></head><body>
<h1>SATPAM — SHIFT LOG</h1>
<div class="banner"><strong>{LABEL} — not live, not historical.</strong>
Base numbers are the LIVE run of {log['base']['fetched_at']} (218 tokens,
output-live/report.json). Every transition below was produced by
deterministic, documented stress perturbations on that base to prove the
watch state machine moves. No second live run is claimed. Indication
only — IN_PAPER is a simulated paper state, never a buy signal.</div>
<p>Every verdict expires. Evict immediately, admit slowly (two consistent
cycles), BLOCK never jumps straight to IN_PAPER, parole needs structural
evidence, stale data freezes, expired data closes. Each row is a
hash-chained akta; tampering breaks the chain
(verify: <code>python3 scripts/verify_evidence.py</code>).</p>
<table><thead><tr><th>#</th><th>Replay time (UTC)</th><th>Token</th>
<th>Event</th><th>State</th><th>Overlay</th><th>Changed fields</th>
<th>Trigger</th><th>Akta hash</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p>Data provided by CoinGecko (live base run). SATPAM — score 89, still
not getting in. Every verdict expires.</p>
</body></html>
"""


def main():
    report, watch = build()
    assert verify_chain(watch.aktas), "akta chain must verify"
    events = [a["event"] for a in watch.aktas]
    for required in ("EVICTED", "VERDICT_EXPIRED", "PAROLE_DENIED"):
        assert required in events, f"missing required transition {required}"
    log = {
        "label": LABEL,
        "warning": ("REPLAY/STRESS — not live, not historical. Base "
                    "numbers are the committed LIVE run; transitions come "
                    "from deterministic documented perturbations on that "
                    "base. No second live run is claimed."),
        "base": {"source": "output-live/report.json",
                 "fetched_at": BASE_AT, "tokens": len(report),
                 "label": "LIVE"},
        "watch_config": {"ttl_seconds": watch.ttl_seconds,
                         "stale_after_seconds": watch.stale_after_seconds,
                         "admit_cycles": watch.admit_cycles,
                         "admit_score": watch.admit_score,
                         "cooldown_cycles": watch.cooldown_cycles},
        "aktas": watch.aktas,
        "chain_valid": verify_chain(watch.aktas),
        "note": ("Indication only: a transition records that structure "
                 "changed, not who caused it. IN_PAPER is a simulated "
                 "paper state, never a buy signal."),
    }
    out_dir = os.path.join(ROOT, "output-replay")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "shift-log.json"), "w") as fh:
        json.dump(log, fh, indent=2)
    with open(os.path.join(out_dir, "shift-log.html"), "w") as fh:
        fh.write(render_html(log))
    print(f"{LABEL} shift log: {len(watch.aktas)} aktas, "
          f"events={events}, chain_valid={log['chain_valid']}")
    for a in watch.aktas:
        print(f"  #{a['seq']} {a['symbol']:<9} {a['event']:<24} "
              f"{a['from_state']} -> {a['to_state']} [{a['overlay']}] "
              f"score {a['score_before']}->{a['score_after']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
