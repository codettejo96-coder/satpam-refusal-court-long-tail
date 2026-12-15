"""Risk scoring + paper-trade gate + hash-chained provenance ledger.

Every number in a verdict carries its source and timestamp (arsenal
provenance rule): a score without provenance is not shown as fact.
Paper trading only — the gate can ALLOW a simulated position, never a
real order.
"""
import hashlib
import json
import math
from dataclasses import dataclass, field, asdict

from longtail_guard.solana import is_valid_mint
from longtail_guard.universe import LONG_TAIL, classify_universe

# Long-tail band: big enough to trade, small enough to be "long tail".
MCAP_MIN, MCAP_MAX = 1_000_000, 500_000_000
TURNOVER_BLOCK = 0.005      # 24h volume / mcap below this = illiquid trap
TURNOVER_HEALTHY = 0.05
FDV_RATIO_BLOCK = 8.0       # fully-diluted >> mcap = unlock overhang
CHANGE_24H_BLOCK = 60.0     # % pump in a day = chasing
ATH_DRAWDOWN_BLOCK = -97.0  # % from ATH = likely dead
DOOR_LIST_SIZE = 10         # paper portfolio shows top-10 ALLOW only


@dataclass
class TokenSnapshot:
    coin_id: str
    symbol: str
    name: str
    mint: str
    price_usd: float
    market_cap_usd: float
    fdv_usd: float
    volume_24h_usd: float
    change_24h_pct: float
    change_7d_pct: float
    ath_change_pct: float
    source: str            # e.g. "coingecko-demo" or "FIXTURE-SYNTHETIC"
    fetched_at: str        # ISO timestamp of the data
    category: str = ""     # universe category; "" = classify on scoring
    mint_source: str = ""  # how `mint` was resolved (provenance)


@dataclass
class Verdict:
    coin_id: str
    symbol: str
    score: int             # 0-100, higher = healthier
    grade: str             # A/B/C/D
    decision: str          # ALLOW_PAPER / WATCH / BLOCK / OUT_OF_SCOPE
    reasons: list = field(default_factory=list)
    max_paper_allocation_pct: float = 0.0
    provenance: dict = field(default_factory=dict)


def _clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def score_token(t: TokenSnapshot) -> Verdict:
    reasons, blocks = [], []
    category = t.category or classify_universe(t.coin_id, t.symbol, t.name)[0]
    _, category_reason = classify_universe(t.coin_id, t.symbol, t.name)
    turnover = (t.volume_24h_usd / t.market_cap_usd) if t.market_cap_usd else 0.0
    fdv_ratio = (t.fdv_usd / t.market_cap_usd) if t.market_cap_usd and t.fdv_usd else 1.0

    # --- hard blocks (any one => BLOCK regardless of score) ---
    if not (MCAP_MIN <= t.market_cap_usd <= MCAP_MAX):
        blocks.append(f"market cap ${t.market_cap_usd:,.0f} outside long-tail "
                      f"band ${MCAP_MIN:,}-${MCAP_MAX:,}")
    if turnover < TURNOVER_BLOCK:
        blocks.append(f"illiquid: 24h turnover {turnover:.3%} of mcap "
                      f"(< {TURNOVER_BLOCK:.1%}) — exit may be impossible")
    if fdv_ratio > FDV_RATIO_BLOCK:
        blocks.append(f"dilution overhang: FDV/mcap {fdv_ratio:.1f}x "
                      f"(> {FDV_RATIO_BLOCK}x)")
    if t.change_24h_pct > CHANGE_24H_BLOCK:
        blocks.append(f"pump-chasing: +{t.change_24h_pct:.0f}% in 24h")
    if t.ath_change_pct < ATH_DRAWDOWN_BLOCK:
        blocks.append(f"dead-chart risk: {t.ath_change_pct:.0f}% from ATH")
    if t.price_usd <= 0 or t.volume_24h_usd <= 0:
        blocks.append("missing price/volume data")

    # --- soft score 0-100 ---
    liquidity = _clamp(math.log10(max(turnover, 1e-6) / TURNOVER_BLOCK) /
                       math.log10(TURNOVER_HEALTHY / TURNOVER_BLOCK)) * 35
    size = _clamp(1 - abs(math.log10(max(t.market_cap_usd, 1)) - 7.3) / 2.3) * 20
    momentum = _clamp(0.5 + t.change_7d_pct / 100.0) * 20
    dilution = _clamp(1 - (fdv_ratio - 1) / (FDV_RATIO_BLOCK - 1)) * 15
    ath_health = _clamp(1 + t.ath_change_pct / 100.0) * 10
    score = round(liquidity + size + momentum + dilution + ath_health)

    reasons.append(f"turnover {turnover:.2%} of mcap; FDV/mcap {fdv_ratio:.2f}x; "
                   f"7d {t.change_7d_pct:+.1f}%; ATH {t.ath_change_pct:.0f}%")
    grade = "A" if score >= 75 else "B" if score >= 60 else "C" if score >= 45 else "D"
    if category != LONG_TAIL:
        # Scope gate beats score: a stablecoin/tokenized share can look
        # perfect and still never enter the door list. Score is kept as
        # "surface attractiveness" evidence, decision is OUT_OF_SCOPE.
        decision, alloc = "OUT_OF_SCOPE", 0.0
        reasons = [f"out of scope ({category}): {category_reason}"] + reasons
    elif blocks:
        decision, alloc = "BLOCK", 0.0
        reasons = blocks + reasons
    elif not is_valid_mint(t.mint):
        # No resolved Solana mint = cannot verify the asset on-chain in
        # this run, so it may not enter the paper door list however
        # tempting the score. WATCH, not BLOCK: unresolved is our data
        # limit, not a verdict on the token.
        decision, alloc = "WATCH", 0.0
        reasons = ["Solana mint not resolved from public sources in this "
                   "run; paper entry requires a verified mint"] + reasons
    elif score >= 60:
        decision = "ALLOW_PAPER"
        alloc = 5.0 if grade == "A" else 3.0
    else:
        decision, alloc = "WATCH", 0.0
    return Verdict(t.coin_id, t.symbol.upper(), score, grade, decision,
                   reasons, alloc,
                   {"source": t.source, "fetched_at": t.fetched_at,
                    "mint": t.mint, "mint_source": t.mint_source,
                    "category": category})


def rank_tokens(tokens):
    verdicts = [score_token(t) for t in tokens]
    order = {"ALLOW_PAPER": 0, "WATCH": 1, "BLOCK": 2, "OUT_OF_SCOPE": 3}
    return sorted(verdicts, key=lambda v: (order[v.decision], -v.score))


class PaperLedger:
    """Append-only, hash-chained paper-trade ledger (tamper-evident)."""

    def __init__(self, entries=None):
        self.entries = entries or []

    @staticmethod
    def _hash(entry):
        blob = json.dumps(entry, sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()

    def record(self, verdict: Verdict, action, notional_usd, price_usd, at):
        if action == "PAPER_BUY" and verdict.decision != "ALLOW_PAPER":
            raise ValueError(
                f"gate {verdict.decision}: paper buy refused "
                "(only ALLOW_PAPER may enter the paper portfolio)")
        prev = self.entries[-1]["hash"] if self.entries else "GENESIS"
        entry = {"seq": len(self.entries) + 1, "at": at, "action": action,
                 "coin_id": verdict.coin_id, "symbol": verdict.symbol,
                 "decision": verdict.decision, "score": verdict.score,
                 "notional_usd": notional_usd, "price_usd": price_usd,
                 "provenance": verdict.provenance, "prev_hash": prev}
        entry["hash"] = self._hash(entry)
        self.entries.append(entry)
        return entry

    def verify(self):
        prev = "GENESIS"
        for e in self.entries:
            if e["prev_hash"] != prev:
                return False
            body = {k: v for k, v in e.items() if k != "hash"}
            if self._hash(body) != e["hash"]:
                return False
            prev = e["hash"]
        return True

    def to_json(self):
        return json.dumps(self.entries, indent=2)


def verdicts_to_json(verdicts):
    return json.dumps([asdict(v) for v in verdicts], indent=2)


def door_list(verdicts, size=DOOR_LIST_SIZE):
    """The ALLOW door list: top-`size` ALLOW_PAPER verdicts, nothing else.

    Stablecoins/tokenized equities are OUT_OF_SCOPE before ranking, so they
    can never appear here; the paper portfolio mirrors this list exactly
    instead of buying every ALLOW indiscriminately.
    """
    return [v for v in verdicts if v.decision == "ALLOW_PAPER"][:size]
