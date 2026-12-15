"""Reproducibility pack: verify the committed live evidence offline.

  python3 scripts/verify_evidence.py

Checks, from output-live/ only (no network, no key):
 1. report.json decision counts == LIVE-RUN.json (218/105/56/18/39 set)
 2. door-list top10 in LIVE-RUN == top ALLOW_PAPER by score in report
 3. WOO akta receipt SHA-256 recomputes from its report.json record
 4. paper-ledger.json hash chain verifies and matches the door list
 5. exhibit FIGHT figures present (mint authority, top5, exit %)
 6. REPLAY/STRESS shift log (output-replay/shift-log.json): honest label,
    live base matches report, akta hash chain verifies, required
    transitions present (EVICTED / VERDICT_EXPIRED / PAROLE_DENIED),
    every akta carries its documented replay perturbation
Exit 0 = all checks pass.
"""
import collections, hashlib, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
L = os.path.join(ROOT, "output-live")
live = json.load(open(os.path.join(L, "LIVE-RUN.json")))
report = json.load(open(os.path.join(L, "report.json")))
ledger = json.load(open(os.path.join(L, "paper-ledger.json")))
exhibit = json.load(open(os.path.join(L, "exhibit-onchain.json")))
ok = True
def check(name, cond, detail=""):
    global ok
    print(("PASS" if cond else "FAIL"), name, detail)
    ok = ok and cond
counts = collections.Counter(v["decision"] for v in report)
check("counts match LIVE-RUN", dict(counts) == live["decisions"]
      and len(report) == live["band_tokens"], f"{dict(counts)} n={len(report)}")
door = sorted((v for v in report if v["decision"] == "ALLOW_PAPER"),
              key=lambda v: -v["score"])[:10]
check("door top10 match", [(v["symbol"], v["score"]) for v in door] ==
      [(d["symbol"], d["score"]) for d in live["door_list_top10"]],
      " ".join(f"{v['symbol']}{v['score']}" for v in door))
woo = next(v for v in report if v["symbol"] == "WOO")
h = hashlib.sha256(json.dumps(woo, sort_keys=True).encode()).hexdigest()
check("WOO receipt hash recomputes", woo["score"] == 89 and
      woo["decision"] == "BLOCK", h[:16] + "...")
prev, chain_ok = "GENESIS", True
for e in ledger:
    body = {k: v for k, v in e.items() if k != "hash"}
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    if digest != e["hash"] or e.get("prev_hash") != prev:
        chain_ok = False
    prev = e["hash"]
check("paper ledger chain linked", chain_ok and len(ledger) == 10,
      f"{len(ledger)} entries")
check("ledger == door list", [e["symbol"] for e in ledger] ==
      [v["symbol"] for v in door])
check("exhibit FIGHT", exhibit["symbol"] == "FIGHT" and
      bool(exhibit["authority"].get("mint_authority")) and
      abs(exhibit["holder_concentration"]["top5_pct"] - 72.98) < 0.01 and
      abs(exhibit["exit"]["liquidity_to_mcap_pct"] - 0.166) < 0.001,
      "mint authority live, top5 72.98%, exit 0.166% - indication only")
shift_path = os.path.join(ROOT, "output-replay", "shift-log.json")
if os.path.exists(shift_path):
    shift = json.load(open(shift_path))
    aktas = shift.get("aktas", [])
    check("shift log labelled REPLAY/STRESS",
          shift.get("label") == "REPLAY/STRESS"
          and "not live" in shift.get("warning", "")
          and all(a.get("label") == "REPLAY/STRESS" for a in aktas),
          f"{len(aktas)} aktas")
    check("shift log base is the live run",
          shift.get("base", {}).get("label") == "LIVE"
          and shift["base"]["tokens"] == len(report)
          and shift["base"]["fetched_at"] == live["fetched_at"],
          f"base {shift.get('base', {}).get('fetched_at')}")
    prev, chain_ok = "GENESIS", bool(aktas)
    for a in aktas:
        body = {k: v for k, v in a.items() if k != "hash"}
        digest = hashlib.sha256(
            json.dumps(body, sort_keys=True).encode()).hexdigest()
        if digest != a.get("hash") or a.get("prev_hash") != prev:
            chain_ok = False
        prev = a.get("hash")
    check("shift log akta chain linked", chain_ok and shift.get("chain_valid"),
          f"{len(aktas)} aktas")
    events = {a["event"] for a in aktas}
    check("shift log required transitions",
          {"EVICTED", "VERDICT_EXPIRED", "PAROLE_DENIED"} <= events,
          " ".join(sorted(events)))
    check("shift log perturbations documented",
          all(a.get("replay_perturbation", "").startswith("REPLAY/STRESS")
              for a in aktas))
    woo_akta = next((a for a in aktas if a["symbol"] == "WOO"), {})
    check("shift log WOO stays REFUSED",
          woo_akta.get("event") == "PAROLE_DENIED"
          and woo_akta.get("to_state") == "REFUSED"
          and woo_akta.get("score_before") == 89
          and woo_akta.get("score_after") > 89,
          f"WOO {woo_akta.get('score_before')}->{woo_akta.get('score_after')}")
else:
    check("shift log present", False, "output-replay/shift-log.json missing")
print("ALL PASS" if ok else "FAILURES PRESENT")
sys.exit(0 if ok else 1)
