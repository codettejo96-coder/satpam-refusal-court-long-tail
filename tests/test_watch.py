"""Dynamic watch tests: anti-flap, freeze/expiry, parole, hash chain.

Offline and deterministic. Timestamps are synthetic REPLAY times.
"""
import copy
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from longtail_guard.watch import (DATA_BLIND, EXPIRED, EXIT_CLOSED, IN_PAPER,
                                  OUT_OF_SCOPE, PROBATION, REFUSED, STALE,
                                  WAIT_OUTSIDE, Watch, diff_fields,
                                  verify_chain)

T0 = datetime(2026, 12, 14, 20, 2, tzinfo=timezone.utc)


def verdict(decision="WATCH", score=57, at=T0, **kw):
    v = {"coin_id": "x", "symbol": "X", "score": score,
         "decision": decision, "reasons": [],
         "provenance": {"mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"},
         "data_as_of": at.isoformat(),
         "fields": {"turnover_pct_of_mcap": 2.0}}
    v.update(kw)
    return v


def feed(watch, minutes, **kw):
    at = T0 + timedelta(minutes=minutes)
    kw.setdefault("at", at)
    return watch.observe([verdict(**kw)], at, label="REPLAY/STRESS")


class TestAntiFlap(unittest.TestCase):
    def test_oscillation_never_admits(self):
        w = Watch()
        feed(w, 0, decision="WATCH", score=57)
        for i in range(1, 7):
            decision = "ALLOW_PAPER" if i % 2 else "WATCH"
            feed(w, i * 5, decision=decision, score=70)
            self.assertNotEqual(w.state_of("x")[0], IN_PAPER)
        self.assertFalse(any(a["event"] == "ADMITTED" for a in w.aktas))

    def test_two_consistent_cycles_admit(self):
        w = Watch()
        feed(w, 0, decision="WATCH", score=57)
        issued = feed(w, 5, decision="ALLOW_PAPER", score=68)
        self.assertEqual(w.state_of("x")[0], PROBATION)
        self.assertEqual(issued[0]["event"], "PROBATION")
        issued = feed(w, 10, decision="ALLOW_PAPER", score=69)
        self.assertEqual(w.state_of("x")[0], IN_PAPER)
        self.assertEqual(issued[0]["event"], "ADMITTED")

    def test_hysteresis_margin(self):
        # Static gate admits at 60; the watch demands 65.
        w = Watch()
        feed(w, 0, decision="WATCH", score=57)
        feed(w, 5, decision="ALLOW_PAPER", score=62)
        feed(w, 10, decision="ALLOW_PAPER", score=64)
        self.assertEqual(w.state_of("x")[0], WAIT_OUTSIDE)

    def test_cooldown_blocks_reentry_then_probation(self):
        w = Watch(cooldown_cycles=2)
        feed(w, 0, decision="ALLOW_PAPER", score=86)
        feed(w, 5, decision="BLOCK", score=71)          # evicted
        self.assertEqual(w.state_of("x")[0], EXIT_CLOSED)
        issued = feed(w, 10, decision="ALLOW_PAPER", score=88,
                      structural_evidence=True)
        self.assertEqual(issued[0]["event"], "REENTRY_DENIED_COOLDOWN")
        self.assertEqual(w.state_of("x")[0], EXIT_CLOSED)
        feed(w, 15, decision="ALLOW_PAPER", score=88,
             structural_evidence=True)                   # still cooldown
        self.assertEqual(w.state_of("x")[0], EXIT_CLOSED)
        feed(w, 20, decision="ALLOW_PAPER", score=88,
             structural_evidence=True)                   # cooldown over
        self.assertEqual(w.state_of("x")[0], PROBATION)
        feed(w, 25, decision="ALLOW_PAPER", score=88,
             structural_evidence=True)
        self.assertEqual(w.state_of("x")[0], IN_PAPER)


class TestEvictFreezeExpire(unittest.TestCase):
    def test_evict_immediately_on_block(self):
        w = Watch()
        feed(w, 0, decision="ALLOW_PAPER", score=86)
        issued = feed(w, 5, decision="BLOCK", score=71)
        self.assertEqual(issued[0]["event"], "EVICTED")
        self.assertEqual((issued[0]["from_state"], issued[0]["to_state"]),
                         (IN_PAPER, EXIT_CLOSED))

    def test_stale_freezes_then_ttl_expires(self):
        w = Watch()  # stale >15m, TTL 45m
        feed(w, 0, decision="ALLOW_PAPER", score=84)
        at = T0 + timedelta(minutes=30)
        issued = w.observe([verdict(decision="ALLOW_PAPER", score=84,
                                    at=T0)], at, label="REPLAY/STRESS")
        self.assertEqual(issued[0]["event"], "FROZEN")
        self.assertEqual(w.state_of("x"), (IN_PAPER, STALE))
        at = T0 + timedelta(minutes=60)
        issued = w.observe([verdict(decision="ALLOW_PAPER", score=84,
                                    at=T0)], at, label="REPLAY/STRESS")
        self.assertEqual(issued[0]["event"], "VERDICT_EXPIRED")
        self.assertEqual(w.state_of("x"), (EXIT_CLOSED, EXPIRED))

    def test_stale_data_cannot_admit(self):
        w = Watch()
        feed(w, 0, decision="WATCH", score=57)
        feed(w, 5, decision="ALLOW_PAPER", score=68)   # probation
        at = T0 + timedelta(minutes=40)                  # data from T0+5
        w.observe([verdict(decision="ALLOW_PAPER", score=69,
                           at=T0 + timedelta(minutes=5))], at,
                  label="REPLAY/STRESS")
        self.assertEqual(w.state_of("x")[0], PROBATION)  # frozen, not in

    def test_data_blind_freezes(self):
        w = Watch()
        feed(w, 0, decision="WATCH", score=57)
        issued = feed(w, 5, decision="ALLOW_PAPER", score=90,
                      data_blind=True)
        self.assertEqual(issued[0]["event"], "FROZEN")
        self.assertEqual(w.state_of("x"), (WAIT_OUTSIDE, DATA_BLIND))

    def test_out_of_scope_mapping(self):
        w = Watch()
        feed(w, 0, decision="OUT_OF_SCOPE", score=95)
        self.assertEqual(w.state_of("x")[0], OUT_OF_SCOPE)


class TestParole(unittest.TestCase):
    def test_score_rise_without_structure_stays_refused(self):
        w = Watch()
        feed(w, 0, decision="BLOCK", score=89)
        issued = feed(w, 5, decision="BLOCK", score=93)
        self.assertEqual(issued[0]["event"], "PAROLE_DENIED")
        self.assertEqual(w.state_of("x")[0], REFUSED)

    def test_block_never_jumps_straight_to_in_paper(self):
        w = Watch()
        feed(w, 0, decision="BLOCK", score=89)
        # Even a clean ALLOW verdict without structural evidence: denied.
        issued = feed(w, 5, decision="ALLOW_PAPER", score=95)
        self.assertEqual(issued[0]["event"], "PAROLE_DENIED")
        self.assertEqual(w.state_of("x")[0], REFUSED)
        # With structural evidence: probation only, never direct entry.
        issued = feed(w, 10, decision="ALLOW_PAPER", score=95,
                      structural_evidence=True)
        self.assertEqual(issued[0]["to_state"], PROBATION)
        self.assertNotEqual(w.state_of("x")[0], IN_PAPER)
        feed(w, 15, decision="ALLOW_PAPER", score=95,
             structural_evidence=True)
        self.assertEqual(w.state_of("x")[0], IN_PAPER)


class TestAktaChain(unittest.TestCase):
    def _watch_with_aktas(self):
        w = Watch()
        feed(w, 0, decision="ALLOW_PAPER", score=86)
        feed(w, 5, decision="BLOCK", score=71,
             fields={"turnover_pct_of_mcap": 0.31})
        feed(w, 10, decision="BLOCK", score=75)   # EXIT_CLOSED -> REFUSED
        feed(w, 15, decision="BLOCK", score=79)   # score rose: parole denied
        return w

    def test_chain_links_and_fields(self):
        w = self._watch_with_aktas()
        self.assertTrue(verify_chain(w.aktas))
        self.assertEqual(w.aktas[0]["prev_hash"], "GENESIS")
        self.assertEqual(w.aktas[1]["prev_hash"], w.aktas[0]["hash"])
        self.assertIn("turnover_pct_of_mcap", w.aktas[0]["changed_fields"])
        self.assertEqual(w.aktas[0]["mint"],
                         "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v")
        self.assertEqual(w.aktas[0]["label"], "REPLAY/STRESS")

    def test_tamper_detected(self):
        w = self._watch_with_aktas()
        tampered = copy.deepcopy(w.aktas)
        tampered[0]["to_state"] = IN_PAPER  # rewrite history
        self.assertFalse(verify_chain(tampered))
        tampered = copy.deepcopy(w.aktas)
        tampered[1]["prev_hash"] = "GENESIS"  # break the link
        self.assertFalse(verify_chain(tampered))

    def test_diff_fields(self):
        changed = diff_fields({"a": 1, "b": 2}, {"a": 1, "b": 3, "c": 4})
        self.assertEqual(changed, {"b": {"before": 2, "after": 3},
                                   "c": {"before": None, "after": 4}})


if __name__ == "__main__":
    unittest.main()
