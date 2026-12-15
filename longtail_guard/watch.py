"""Dynamic watch: every verdict expires.

SATPAM's static court issues a verdict at one timestamp. The market does
not sit still, so a verdict is a lease, not a lifetime pass: this module
diffs successive verdict snapshots, moves each token through a state
machine, and notarizes every transition as a hash-chained *akta*
(transition deed) that anyone can recompute.

States:  OUT_OF_SCOPE / REFUSED / WAIT_OUTSIDE / PROBATION / IN_PAPER /
         EXIT_CLOSED
Overlay: FRESH / STALE / EXPIRED / DATA_BLIND (data quality, on top of
         any state)

Rules (asymmetric on purpose — leaving is fast, entering is slow):
  * Evict immediately: a hard-rule BLOCK (or a downgrade to WATCH) revokes
    paper permission in the same cycle. No cooldown protects an incumbent.
  * Admit slowly: WAIT_OUTSIDE -> PROBATION -> IN_PAPER needs two
    consecutive consistent fresh cycles at score >= admit_score (65),
    a hysteresis margin above the static gate's 60, so a token flapping
    around the threshold never gets in.
  * BLOCK never jumps straight to IN_PAPER. A REFUSED token whose score
    rises without structural evidence stays REFUSED (parole denied); with
    structural evidence it may enter PROBATION, then still needs a second
    consistent cycle.
  * Every verdict has a TTL. Stale data freezes admission progress;
    data older than the TTL expires the verdict — an IN_PAPER token is
    closed out (EXIT_CLOSED) until it is re-tried on fresh data.
  * After an eviction/expiry, a cooldown blocks re-entry for a few cycles
    (anti-flap), even if the next snapshot looks fine again.
  * Missing/blind data freezes the token: no admission, no silent pass.

Language is indication only: a transition records that structure changed,
never an accusation about who caused it, and IN_PAPER is a simulated
paper state — never a buy signal. Read-only; nothing is signed or sent.

CLI (offline diff of two snapshot files):
  python3 -m longtail_guard.watch prev.json next.json [--label REPLAY]
Snapshot format: a list of verdict dicts (as in output-live/report.json)
or {"fetched_at": ..., "verdicts": [...]}. A verdict may carry
"data_as_of" (when its underlying data was fetched), "fields" (numeric
structural fields to diff), "structural_evidence" (bool: parole-grade
structural change, not just a score move) and "replay_perturbation"
(documentation string, copied into the akta).
"""
import argparse
import hashlib
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone

OUT_OF_SCOPE = "OUT_OF_SCOPE"
REFUSED = "REFUSED"
WAIT_OUTSIDE = "WAIT_OUTSIDE"
PROBATION = "PROBATION"
IN_PAPER = "IN_PAPER"
EXIT_CLOSED = "EXIT_CLOSED"

FRESH = "FRESH"
STALE = "STALE"
EXPIRED = "EXPIRED"
DATA_BLIND = "DATA_BLIND"

_DECISION_STATE = {
    "OUT_OF_SCOPE": OUT_OF_SCOPE,
    "BLOCK": REFUSED,
    "WATCH": WAIT_OUTSIDE,
    "ALLOW_PAPER": IN_PAPER,
}

GENESIS = "GENESIS"
DISCLAIMER = ("Indication only: a transition records that structure "
              "changed, not who caused it. IN_PAPER is a simulated paper "
              "state, never a buy signal.")


def parse_ts(value):
    """Parse an ISO timestamp (or pass a datetime through) as aware UTC."""
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _hash(body):
    blob = json.dumps(body, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()


def verify_chain(aktas):
    """True iff every akta hash recomputes and prev_hash links in order."""
    prev = GENESIS
    for akta in aktas:
        if akta.get("prev_hash") != prev:
            return False
        body = {k: v for k, v in akta.items() if k != "hash"}
        if _hash(body) != akta.get("hash"):
            return False
        prev = akta["hash"]
    return True


def diff_fields(before, after):
    """{field: {before, after}} for every field whose value changed."""
    changed = {}
    for key in sorted(set(before) | set(after)):
        if before.get(key) != after.get(key):
            changed[key] = {"before": before.get(key),
                            "after": after.get(key)}
    return changed


@dataclass
class _Record:
    state: str
    overlay: str = FRESH
    score: object = None
    decision: str = ""
    fields: dict = field(default_factory=dict)
    consistent_cycles: int = 0     # consecutive fresh ALLOW >= admit_score
    cooldown_until_cycle: int = -1  # re-entry blocked while cycle <= this
    verdict_expires_at: str = ""


class Watch:
    """Stateful diff engine over successive verdict snapshots."""

    def __init__(self, ttl_seconds=45 * 60, stale_after_seconds=15 * 60,
                 admit_cycles=2, admit_score=65, cooldown_cycles=2):
        self.ttl_seconds = ttl_seconds
        self.stale_after_seconds = stale_after_seconds
        self.admit_cycles = admit_cycles
        self.admit_score = admit_score
        self.cooldown_cycles = cooldown_cycles
        self.records = {}          # coin_id -> _Record
        self.aktas = []            # hash-chained transition deeds
        self.cycle = -1

    # -- snapshot handling -------------------------------------------------
    @staticmethod
    def _verdicts(snapshot):
        if isinstance(snapshot, dict):
            return snapshot.get("verdicts", []), snapshot.get("fetched_at")
        return list(snapshot), None

    def observe(self, snapshot, at, label="LIVE"):
        """Feed one snapshot; return the aktas issued this cycle.

        `at` is the observation time; each verdict's own data age is
        measured from its "data_as_of" (falling back to the snapshot's
        fetched_at, then to `at`). The first observation establishes
        state silently — transitions are what get notarized.
        """
        verdicts, fetched_at = self._verdicts(snapshot)
        at_dt = parse_ts(at)
        self.cycle += 1
        issued = []
        for verdict in verdicts:
            akta = self._observe_one(verdict, at_dt, fetched_at, label)
            if akta is not None:
                issued.append(akta)
        return issued

    def state_of(self, coin_id):
        rec = self.records.get(coin_id)
        return (rec.state, rec.overlay) if rec else None

    # -- internals ---------------------------------------------------------
    def _overlay(self, verdict, at_dt, fetched_at):
        if verdict.get("data_blind") or verdict.get("decision") not in \
                _DECISION_STATE or verdict.get("score") is None:
            return DATA_BLIND
        data_as_of = verdict.get("data_as_of") or fetched_at
        if not data_as_of:
            return FRESH
        age = (at_dt - parse_ts(data_as_of)).total_seconds()
        if age > self.ttl_seconds:
            return EXPIRED
        if age > self.stale_after_seconds:
            return STALE
        return FRESH

    def _issue(self, verdict, rec, at_dt, label, event, to_state, overlay,
               trigger, changed):
        akta = {
            "seq": len(self.aktas) + 1,
            "at": at_dt.isoformat(),
            "label": label,
            "cycle": self.cycle,
            "coin_id": verdict.get("coin_id", ""),
            "symbol": verdict.get("symbol", ""),
            "mint": (verdict.get("provenance") or {}).get("mint", "")
                    or verdict.get("mint", ""),
            "event": event,
            "from_state": rec.state,
            "to_state": to_state,
            "overlay": overlay,
            "trigger": trigger,
            "changed_fields": changed,
            "score_before": rec.score,
            "score_after": verdict.get("score"),
            "decision_before": rec.decision,
            "decision_after": verdict.get("decision"),
            "reasons": verdict.get("reasons", []),
            "replay_perturbation": verdict.get("replay_perturbation", ""),
            "note": DISCLAIMER,
            "prev_hash": self.aktas[-1]["hash"] if self.aktas else GENESIS,
        }
        akta["hash"] = _hash(akta)
        self.aktas.append(akta)
        return akta

    def _observe_one(self, verdict, at_dt, fetched_at, label):
        coin_id = verdict.get("coin_id") or verdict.get("symbol", "")
        overlay = self._overlay(verdict, at_dt, fetched_at)
        fields = dict(verdict.get("fields") or {})
        fields.setdefault("score", verdict.get("score"))
        fields.setdefault("decision", verdict.get("decision"))

        rec = self.records.get(coin_id)
        if rec is None:
            # First sighting establishes state; no transition to notarize.
            state = _DECISION_STATE.get(verdict.get("decision"),
                                        WAIT_OUTSIDE)
            self.records[coin_id] = _Record(
                state=state, overlay=overlay, score=verdict.get("score"),
                decision=verdict.get("decision", ""), fields=fields)
            return None

        changed = diff_fields(rec.fields, fields)
        decision = verdict.get("decision")
        score = verdict.get("score")
        structural = bool(verdict.get("structural_evidence"))
        akta = None

        def issue(event, to_state, trigger):
            return self._issue(verdict, rec, at_dt, label, event, to_state,
                               overlay, trigger, changed)

        if overlay == DATA_BLIND:
            # Freeze: blind data admits nobody and silently passes nobody.
            rec.consistent_cycles = 0
            if rec.overlay != DATA_BLIND:
                akta = issue("FROZEN", rec.state,
                             "data blind (missing decision/score): verdict "
                             "frozen, no admission on absent evidence")
        elif overlay == EXPIRED:
            # Every verdict expires. Paper permission dies with the TTL.
            rec.consistent_cycles = 0
            if rec.state == IN_PAPER:
                rec.cooldown_until_cycle = self.cycle + self.cooldown_cycles
                akta = issue("VERDICT_EXPIRED", EXIT_CLOSED,
                             f"data older than verdict TTL "
                             f"({self.ttl_seconds}s): paper permission "
                             f"expired, position closed until re-trial on "
                             f"fresh data")
                rec.state = EXIT_CLOSED
            elif rec.overlay != EXPIRED:
                akta = issue("VERDICT_EXPIRED", rec.state,
                             f"data older than verdict TTL "
                             f"({self.ttl_seconds}s): verdict expired, "
                             f"re-trial required before any admission")
        elif overlay == STALE:
            # Freeze admission progress; incumbents keep state but the
            # staleness itself is notarized once.
            if rec.overlay != STALE:
                akta = issue("FROZEN", rec.state,
                             f"data stale (> {self.stale_after_seconds}s): "
                             f"admission progress frozen until fresh data")
        elif decision == "OUT_OF_SCOPE":
            if rec.state != OUT_OF_SCOPE:
                event = "EVICTED" if rec.state == IN_PAPER else "RECLASSIFIED"
                akta = issue(event, OUT_OF_SCOPE,
                             "reclassified out of scope: not long-tail risk")
                rec.state = OUT_OF_SCOPE
                rec.consistent_cycles = 0
        elif decision == "BLOCK":
            rec.consistent_cycles = 0
            if rec.state in (IN_PAPER, PROBATION):
                # Evict immediately — structure broke a hard rule.
                rec.cooldown_until_cycle = self.cycle + self.cooldown_cycles
                akta = issue("EVICTED", EXIT_CLOSED,
                             "hard rule fired on fresh data: paper "
                             "permission revoked in the same cycle "
                             "(indication only, structure not accusation)")
                rec.state = EXIT_CLOSED
            elif rec.state == WAIT_OUTSIDE:
                akta = issue("REFUSED", REFUSED,
                             "hard rule fired while waiting outside")
                rec.state = REFUSED
            elif rec.state == EXIT_CLOSED:
                rec.state = REFUSED  # closed stays closed, now refused too
            elif rec.state == REFUSED and score is not None \
                    and rec.score is not None and score > rec.score:
                # Temptation rose, structure did not change: parole denied.
                akta = issue("PAROLE_DENIED", REFUSED,
                             f"score rose {rec.score} -> {score} but a hard "
                             f"rule still fires and no structural evidence "
                             f"was presented: parole denied, still REFUSED")
        elif decision == "WATCH":
            rec.consistent_cycles = 0
            if rec.state == IN_PAPER:
                rec.cooldown_until_cycle = self.cycle + self.cooldown_cycles
                akta = issue("EVICTED", EXIT_CLOSED,
                             "downgraded to WATCH on fresh data: no longer "
                             "qualifies, paper permission revoked")
                rec.state = EXIT_CLOSED
            elif rec.state == PROBATION:
                akta = issue("PROBATION_FAILED", WAIT_OUTSIDE,
                             "probation cycle did not stay ALLOW: back "
                             "outside, consistency counter reset")
                rec.state = WAIT_OUTSIDE
            elif rec.state == REFUSED:
                # Hard rule cleared is itself a structural change, but it
                # only earns a place outside — never direct paper entry.
                akta = issue("PAROLE_HEARING", WAIT_OUTSIDE,
                             "hard rule no longer fires: moved to "
                             "WAIT_OUTSIDE; admission still needs two "
                             "consistent ALLOW cycles")
                rec.state = WAIT_OUTSIDE
        elif decision == "ALLOW_PAPER":
            if rec.state == IN_PAPER:
                pass  # fresh consistent data renews the lease silently
            elif rec.state == REFUSED and not structural:
                akta = issue("PAROLE_DENIED", REFUSED,
                             "score/decision improved without structural "
                             "evidence: BLOCK never jumps straight to "
                             "IN_PAPER, parole denied")
                rec.consistent_cycles = 0
            elif self.cycle <= rec.cooldown_until_cycle:
                akta = issue("REENTRY_DENIED_COOLDOWN", rec.state,
                             "re-entry inside post-eviction cooldown "
                             "(anti-flap): a single good snapshot does not "
                             "undo an eviction")
                rec.consistent_cycles = 0
            elif score is None or score < self.admit_score:
                # Hysteresis: the static gate admits at 60, the watch
                # demands 65 so threshold-flapping never accumulates.
                if rec.state == PROBATION:
                    rec.state = WAIT_OUTSIDE
                    akta = issue("PROBATION_FAILED", WAIT_OUTSIDE,
                                 f"score {score} below admit margin "
                                 f"{self.admit_score} (hysteresis)")
                rec.consistent_cycles = 0
            else:
                rec.consistent_cycles += 1
                if rec.state in (WAIT_OUTSIDE, EXIT_CLOSED, REFUSED,
                                 OUT_OF_SCOPE):
                    event = ("PAROLE_HEARING" if rec.state == REFUSED
                             else "PROBATION")
                    trigger = ("structural evidence presented: REFUSED -> "
                               "PROBATION (never direct IN_PAPER); one more "
                               "consistent cycle required"
                               if rec.state == REFUSED else
                               f"consistent ALLOW cycle "
                               f"{rec.consistent_cycles}/{self.admit_cycles} "
                               f"at score >= {self.admit_score}: PROBATION")
                    akta = issue(event, PROBATION, trigger)
                    rec.state = PROBATION
                elif rec.state == PROBATION and \
                        rec.consistent_cycles >= self.admit_cycles:
                    akta = issue("ADMITTED", IN_PAPER,
                                 f"{self.admit_cycles} consecutive consistent "
                                 f"fresh ALLOW cycles: admitted to paper "
                                 f"(simulated only, not a buy signal)")
                    rec.state = IN_PAPER
                    rec.consistent_cycles = 0

        rec.overlay = overlay
        rec.score = score
        rec.decision = decision or rec.decision
        rec.fields = fields
        return akta


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Diff two verdict snapshots through the watch state "
                    "machine and print hash-chained transition aktas.")
    parser.add_argument("prev", help="previous snapshot JSON")
    parser.add_argument("next", help="next snapshot JSON")
    parser.add_argument("--label", default="LIVE",
                        help="provenance label stamped on every akta "
                             "(use REPLAY/STRESS for replayed data)")
    parser.add_argument("--at", default=None,
                        help="observation time for the next snapshot "
                             "(ISO; default: its fetched_at)")
    args = parser.parse_args(argv)
    prev = json.load(open(args.prev))
    nxt = json.load(open(args.next))
    prev_at = prev.get("fetched_at") if isinstance(prev, dict) else None
    next_at = args.at or (nxt.get("fetched_at")
                          if isinstance(nxt, dict) else None)
    if not prev_at or not next_at:
        parser.error("snapshots need fetched_at, or pass --at for next "
                     "(prev must carry fetched_at)")
    watch = Watch()
    watch.observe(prev, prev_at, label=args.label)
    issued = watch.observe(nxt, next_at, label=args.label)
    json.dump({"label": args.label, "aktas": issued,
               "chain_valid": verify_chain(watch.aktas),
               "note": DISCLAIMER}, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
