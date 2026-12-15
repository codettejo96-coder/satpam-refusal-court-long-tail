# SATPAM — Refusal Court of the Long Tail

**Score 89. Still not getting in.**

**Every verdict expires.**

*Satpam* is Indonesian for the guard at the gate. SATPAM is a read-only
agent for the Superteam × CoinGecko "Long Tail" bounty (AI Agents track)
whose job is not to find tokens to buy, but to stand at the door of
Solana's long tail and turn most of them away — in writing. And because
the market does not sit still, no verdict is a lifetime pass: SATPAM
keeps watching, notarizes every change of state, and revokes paper
permission the moment structure breaks. Alert bots notify; SATPAM
notarizes its own restraint.

> Of 1,000 tokens, only 50–100 have a reason to live. Every token stands
> trial; the rest get stamped **REFUSED**, with the reason on the receipt.
> The score measures temptation. The gate makes the decision.

## Live evidence first

![Score 89, still not getting in — WOO 89 and PORTAL 85 refused](screenshots-live/01-score-89-turned-away.png)

In its live run on **2026-12-14 20:02 UTC**, SATPAM pulled the
`solana-ecosystem` category from the CoinGecko API (250 rows; 32 above
the band excluded), put the **218** tokens in the $1M–$500M market-cap
band on trial, and:

| Door decision | Count | Meaning |
|---|---:|---|
| **DI LUAR YURISDIKSI** — out of scope (`OUT_OF_SCOPE`) | **105** | Stablecoins, tokenized equities/ETFs, RWA/vaults, wrapped/bridged assets and liquid-staking receipts. Not long-tail risk; never reach the door list. |
| **DITOLAK DI PINTU** — turned away (`BLOCK`) | **56** | A hard rule fired. Allocation 0%. |
| **TUNGGU DI LUAR** — wait outside (`WATCH`) | **18** | No hard rule fired, score too low — or mint not verified, so no paper entry. |
| **MASUK (PAPER SAJA)** — let in, paper only (`ALLOW_PAPER`) | **39** | Simulated portfolio only, capped at 5%. |

Of the 113 in-scope long-tail tokens, only 39 got in. The two
best-looking refusals, **WOO (score 89)** and **PORTAL (score 85)** —
liquid, sized right, fine on any dashboard — were still turned away for
sitting **−99% / −100% below their all-time highs**. A pretty score does
not overrule a hard rule. That refusal, not a buy signal, is the product.

Why the 56 were refused (first hard rule that fired, same run): **33**
collapsed from ATH (< −97%), **22** too illiquid to exit (24h turnover
< 0.5% of market cap), **1** dilution overhang (FDV/mcap > 8×).
Out-of-scope breakdown: 35 tokenized equity, 29 stablecoin, 14 liquid
staking, 14 RWA/vault, 13 wrapped/bridged.

![The door list — refused first, scores second](screenshots-live/02-door-list.png)

The door list — the top 10 let in, paper only, each capped at 5%:
**FIGHT 86 · PUMPCADE 84 · JELLYJELLY 82 · STONK 82 · ZEREBRO 80 ·
MPLX 80 · ALCH 80 · TROLL 80 · NEET 80 · SI 80**. All ten carry a
verified Solana mint (see below).

Raw evidence for this run is committed next to the code:
[`output-live/LIVE-RUN.json`](output-live/LIVE-RUN.json) (timestamp,
source, counts, door list, mint coverage),
[`output-live/report.json`](output-live/report.json) (every verdict with
its reasons and provenance),
[`output-live/exhibit-onchain.json`](output-live/exhibit-onchain.json)
(the one-mint exhibit), and
[`output-live/dashboard.html`](output-live/dashboard.html) (the door
list, refused first). Re-running later may legitimately change verdicts;
every number here is tied to the timestamp above.

## Exhibit: the one that got in, looked at closer

FIGHT scored 86 and passed the door. Then SATPAM opened the on-chain
file (`output-live/exhibit-onchain.json`, fetched 2026-12-14 20:03 UTC):

- **Mint authority still live** — the mint can still create more supply
  (freeze authority: none). Source: Solana RPC `getAccountInfo`.
- **Top-5 token accounts hold 72.98%** of supply (top-10: 83.23%).
  Source: RugCheck public report. Token accounts are not proven
  distinct owners — pools/vaults/exchange wallets may sit at the top.
- **Exit door is narrow**: visible liquidity ≈ $134,320, about
  **0.166% of market cap** at that timestamp.

![Exhibit FIGHT — indication only](screenshots-live/06-exhibit-fight.png)

This is labelled **INDICATION ONLY — structure, not accusation**. It is
not a scam/rug verdict and not financial advice. Passing the gate is
never a claim that a token is "safe"; the exhibit shows why the paper
cap exists.

## The akta penolakan (refusal receipt)

Every "no" comes with a receipt — an *akta penolakan*: token, temptation
score, the exact rule that fired, the CoinGecko fields behind it, the
fetch timestamp, and a SHA-256 hash of the canonical verdict record that
anyone can recompute from `report.json`. Don't trust the bouncer. Check
his list.

![Akta penolakan — refusal receipt for WOO](screenshots-live/03-refusal-receipt.png)

![Why most tokens get refused](screenshots-live/04-why-most-get-refused.png)

Paper entries for the door-list top 10 are appended to a SHA-256
hash-chained ledger (`output-live/paper-ledger.json`) whose `verify()`
detects tampering. Refusals are not paper trades and are not claimed to
be in that ledger; their receipt hash covers the verdict record itself.

> Read-only due diligence, not financial advice. A refusal is a
> rule-based decision at a stated timestamp — not a scam verdict, not a
> prediction, and never a claim that anything let in is "safe" or worth
> buying. SATPAM never signs, never holds keys, and never touches real
> funds. A guard doesn't go inside.

## Every verdict expires — the watch and the shift log

A static verdict is a photograph; the long tail is weather. So the court
stays on shift (`longtail_guard/watch.py`): each new snapshot is diffed
against the last, every token moves through a state machine —
`OUT_OF_SCOPE / REFUSED / WAIT_OUTSIDE / PROBATION / IN_PAPER /
EXIT_CLOSED`, with a data-quality overlay `FRESH / STALE / EXPIRED /
DATA_BLIND` — and every transition is notarized as a hash-chained
*akta* (mint, timestamp, trigger, changed fields, old/new state; each
akta carries the previous akta's hash, so rewriting history breaks the
chain). The rules are asymmetric on purpose — leaving is fast, entering
is slow:

- **Evict immediately.** A hard rule firing on fresh data revokes paper
  permission in the same cycle (`IN_PAPER → EXIT_CLOSED`). No cooldown
  protects an incumbent.
- **Admit slowly.** `WAIT_OUTSIDE → PROBATION → IN_PAPER` needs two
  consecutive consistent fresh cycles at score ≥ 65 — a hysteresis
  margin above the gate's 60, so a token flapping around the threshold
  never accumulates its way in. After an eviction, an anti-flap
  cooldown refuses re-entry even if the next snapshot looks fine.
- **BLOCK never jumps straight to IN_PAPER.** A refused token whose
  score rises without structural evidence stays refused — parole
  denied, in writing. With structural evidence it may enter
  `PROBATION`, then still needs a second consistent cycle.
- **Every verdict has a TTL (45 min).** Stale data (>15 min) freezes
  admission progress; data older than the TTL expires the verdict and
  closes any paper position until re-trial on fresh data. Blind/missing
  data freezes the token — nobody is admitted on absent evidence.

### LIVE vs REPLAY — read the label

The live evidence above is one committed run (2026-12-14 20:02 UTC).
The shift log shipped in this package,
[`output-replay/shift-log.json`](output-replay/shift-log.json) and
[`output-replay/shift-log.html`](output-replay/shift-log.html), is
**REPLAY/STRESS — not live, not historical, and no second live run is
claimed.** Its base numbers are exactly that live run's 218 verdicts;
on top of them, `scripts/replay_shift_log.py` applies a handful of
deterministic, per-transition documented perturbations (everything else
held at its live value) to prove the state machine actually moves:

| Replay akta | Transition | What the stress input changed |
|---|---|---|
| FIGHT `EVICTED` | `IN_PAPER → EXIT_CLOSED` | turnover 24.46% → 0.31% of mcap (illiquidity hard rule), score 86 → 71: paper permission revoked same cycle |
| PUMPCADE `FROZEN` → `VERDICT_EXPIRED` | `IN_PAPER → EXIT_CLOSED` | data stops arriving: stale at +30 min, verdict expired past the 45-min TTL at +60 min |
| WOO `PAROLE_DENIED` | `REFUSED → REFUSED` | score 89 → 93, momentum up, but ATH still −99% and no structural evidence: still not getting in |
| KMNO `PROBATION` → `ADMITTED` | `WAIT_OUTSIDE → IN_PAPER` | turnover 1.84% → 6.20%, score 57 → 68 → 69 over two consistent cycles |
| FIGHT `REENTRY_DENIED_COOLDOWN` | `EXIT_CLOSED → EXIT_CLOSED` | looks fine again one cycle after eviction; anti-flap cooldown refuses |

That is the honest boundary: the replay proves the mechanism and its
hash chain (recompute it with `scripts/verify_evidence.py`); it is not
evidence about what any token did after 20:02 UTC, and a paper verdict
is never a buy signal. A live watch — scheduled re-trials feeding the
same state machine — is the roadmap step this slice is built for.

## Run it

Offline demo (no key, clearly labelled synthetic fixture):

```bash
python3 -m longtail_guard.app
python3 -m unittest discover -s tests -v
python3 scripts/replay_shift_log.py  # REPLAY/STRESS shift log on the
                                      # live base (offline, no key)
python3 scripts/verify_evidence.py   # offline: counts, door list,
                                      # receipt hash, ledger chain, exhibit,
                                      # shift-log chain + labels
python3 -m longtail_guard.watch prev.json next.json --label REPLAY
                                      # diff any two verdict snapshots
open output/dashboard.html        # the door list, refused first
open output-replay/shift-log.html # the SHIFT LOG rail (REPLAY/STRESS)
```

Live mode (CoinGecko Demo API):

```bash
cp .env.example .env              # put your own Demo key in .env
export $(grep -v '^#' .env | xargs)
python3 scripts/run_live.py       # full live run + exhibit
python3 scripts/make_screenshots.py output-live
```

Requires Python 3.10+. Zero third-party dependencies for the app and
tests (Pillow only for screenshot/video rendering). Fixture data is
always labelled `FIXTURE-SYNTHETIC` and is never presented as live.

## How CoinGecko API is used

CoinGecko is the sole market-data source; without it there is no trial.

- **`GET /coins/markets?category=solana-ecosystem&per_page=250`** — the
  live run above. Discovery plus the evidence for every verdict: price,
  market cap, FDV, 24h volume, 24h/7d change, and ATH drawdown
  (`ath_change_percentage`, the field that refused WOO and PORTAL).
  Tokens are banded to $1M–$500M market cap, classified
  (long-tail vs stablecoin/tokenized/RWA/wrapped/liquid-staking), then
  gated.
- **`GET /coins/solana/contract/{mint}`** — used in the live run to
  verify the mints displayed for the door list and hero refusals
  (12 contract lookups, 0 dropped).
- **`GET /simple/token_price/solana`** — used in the live run as a
  price/market-cap cross-check for the door-list mints.
- **`GET /ping`** — health check before the live run.

The Demo key is read from the `COINGECKO_API_KEY` environment variable
only (see `.env.example`, which contains no key), sent as the
`x-cg-demo-api-key` header, with a conservative self-imposed rate limit
(default 20 calls/min) and exponential backoff on HTTP 429.

**Attribution: Data provided by [CoinGecko](https://www.coingecko.com).**
Market data in the live run, screenshots, and demo comes from the
CoinGecko API. This project is not endorsed by CoinGecko.

## How Solana is used

Honestly, and read-only:

- **The universe is Solana's long tail**: discovery is CoinGecko's
  `solana-ecosystem` category, banded and tried token by token.
- **Mint-native identity**: mints are resolved from public sources and
  verified against CoinGecko contract lookups before display. Coverage
  in this run: 142/218 band tokens, 85/113 in-scope, **10/10 door
  list**. A token whose mint cannot be verified is capped at `WATCH` —
  no verified mint, no paper entry. (WOO's mint was not resolved in
  this run; its receipt says so.)
- **Solscan links**: the dashboard links a verdict to
  `https://solscan.io/token/{mint}` only when its mint is valid
  (base58 decoding to exactly 32 bytes).
- **Read-only RPC exhibit**: Solana mainnet RPC `getAccountInfo`
  (parsed mint account: mint/freeze authority, decimals, supply) and
  `getTokenSupply` for the FIGHT exhibit above. There are deliberately
  no write methods anywhere in the codebase.

Nothing is ever signed, sent, or swapped. Paper only.

## The gate (court rules)

Scope first: stablecoins, tokenized equities/ETFs, RWA/vaults,
wrapped/bridged assets and liquid-staking receipts are
`OUT_OF_SCOPE` before scoring can let them in — a perfect score on a
stablecoin is still not long-tail risk.

Hard refusals — any one ⇒ **DITOLAK DI PINTU** (`BLOCK`), allocation 0%:

- market cap outside the $1M–$500M long-tail band
- 24h turnover < 0.5% of market cap (too illiquid to exit)
- FDV/mcap > 8× (dilution overhang)
- +60% in 24h (pump-chasing)
- −97% or worse from ATH (collapsed chart)
- missing price/volume data

Temptation score 0–100 (liquidity turnover 35 + size sweet-spot 20 +
7d momentum 20 + dilution 15 + ATH health 10 → grade A–D) only decides
between **TUNGGU DI LUAR** (`WATCH`) and **MASUK (PAPER SAJA)**
(`ALLOW_PAPER`, score ≥ 60, verified mint required, paper allocation
capped at 5% / 3%). It can never overrule a hard refusal — that is the
whole court.

## Project layout

```
longtail_guard/
  app.py        CLI + door-list dashboard.html / report.json generation
  engine.py     temptation score, gate, hash-chained paper ledger
  watch.py      dynamic state machine: diff, TTL/expiry, parole,
                anti-flap cooldown, hash-chained transition aktas
  coingecko.py  CoinGecko Demo adapter (env key, rate limit, 429 backoff)
  solana.py     mint validation, Solscan/Jupiter links, read-only RPC
  universe.py   scope classification (stablecoin/tokenized/RWA/…)
data/fixture_solana_longtail.json   labelled synthetic demo data
output-live/    committed live-run evidence (LIVE-RUN, report, exhibit)
output-replay/  REPLAY/STRESS shift log (JSON + HTML) on the live base
screenshots-live/  submission screenshots from the live run (01–06)
scripts/run_live.py                 full live run + one-mint exhibit
scripts/replay_shift_log.py         deterministic REPLAY/STRESS cycles
scripts/make_screenshots.py         regenerates all screenshots from a run
scripts/verify_evidence.py          offline reproducibility checks
video-refusal-court/                60–90s demo video + renderer
docs/DEMO-VIDEO-SCRIPT.md           demo beat sheet
SUBMISSION.md                       copy-ready submission text
tests/test_longtail_guard.py        offline tests (gate, ledger, exhibit)
tests/test_watch.py                 offline tests (anti-flap, freeze/
                                    expiry, parole, akta hash chain)
```

## Roadmap

Live watch: scheduled re-trials feeding the same state machine, so the
shift log fills with LIVE aktas instead of replay ones · watchlist-by-mint
· exhibit for every door-list token, not just one · backtest the court
rules on CoinGecko historical data (survivor-cohort limits stated) ·
refusal alerts. Still paper, still unsigned.

## License

MIT — see [LICENSE](LICENSE).

---

*Data provided by [CoinGecko](https://www.coingecko.com). SATPAM —
score 89, still not getting in. Every verdict expires.*
