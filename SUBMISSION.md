# Submission copy — SATPAM, Refusal Court of the Long Tail

**Title:** SATPAM — Refusal Court of the Long Tail (the bouncer agent
that says no)

**Track:** AI Agents

**One-liner:** Score 89. Still not getting in. Every verdict expires.

**Hook:** Of 1,000 tokens, only 50–100 have a reason to live. SATPAM —
Indonesian for the guard at the gate — puts every Solana long-tail token
on trial with live CoinGecko data and stamps most of them REFUSED, in
writing. The score measures temptation; the gate makes the decision.
And no verdict is a lifetime pass: SATPAM keeps watching, notarizes
every change of state, and revokes paper permission the moment
structure breaks.

## Description (copy-ready)

Most long-tail tools sell you what to buy. SATPAM's product is the word
*no*.

It pulls Solana's long tail live through the CoinGecko API
(`solana-ecosystem` category, $1M–$500M market-cap band), first throws
out what was never long-tail risk — stablecoins, tokenized
equities/ETFs, RWA/vaults, wrapped/bridged assets, liquid-staking
receipts — then scores each remaining token's temptation 0–100 and lets
hard court rules overrule the score: too illiquid to exit, dilution
overhang, pump-chasing, or a chart collapsed from its all-time high all
mean **DITOLAK DI PINTU** — turned away at the gate.

In the committed live run (2026-12-14 20:02 UTC) SATPAM checked 218
tokens: 105 out of scope, 56 refused, 18 on watch, and only 39 let into
a paper portfolio. WOO scored 89/100 and PORTAL 85/100 — both still
turned away at −99%/−100% from ATH. The door-list top 10 (FIGHT 86,
PUMPCADE 84, JELLYJELLY 82, STONK 82, ZEREBRO 80, MPLX 80, ALCH 80,
TROLL 80, NEET 80, SI 80) entered paper only, capped at 5%, every one
with a verified Solana mint. Every refusal issues an *akta penolakan*
(refusal receipt): the rule that fired, the CoinGecko fields behind it,
the timestamp, and a recomputable SHA-256 receipt hash. Don't trust the
bouncer — check his list.

And the one that got in still gets looked at: the on-chain exhibit for
FIGHT (score 86, ALLOW_PAPER) shows a still-live mint authority, top-5
token accounts holding 72.98% of supply, and visible liquidity of about
0.166% of market cap — labelled indication only, structure not
accusation, not a scam verdict. Passing the gate is never a "safe"
claim.

And every verdict expires. The market does not sit still, so SATPAM
stays on shift: a watch state machine (REFUSED / WAIT_OUTSIDE /
PROBATION / IN_PAPER / EXIT_CLOSED, overlay FRESH / STALE / EXPIRED /
DATA_BLIND) diffs each new snapshot against the last and notarizes
every transition as a hash-chained akta. Eviction is immediate — a hard
rule firing revokes paper permission in the same cycle. Admission is
slow — two consecutive consistent cycles through PROBATION, with a
hysteresis margin and an anti-flap cooldown after eviction. BLOCK never
jumps straight to IN_PAPER: a score rise without structural evidence is
parole denied, in writing. Stale data freezes admission; data older
than the 45-minute verdict TTL expires the verdict and closes the paper
position. Alert bots notify; SATPAM notarizes its own restraint.

Honest label on the proof: the shipped shift log
(`output-replay/shift-log.json` / `.html`) is **REPLAY/STRESS — not
live, not historical, and no second live run is claimed.** Its base is
exactly the live run above (218 verdicts, 2026-12-14 20:02 UTC);
deterministic, per-transition documented perturbations on that base
prove the machine moves: FIGHT evicted when turnover collapses
24.46% → 0.31% of mcap, PUMPCADE's verdict expiring when its data goes
stale past the TTL, WOO still REFUSED at score 93 because ATH is still
−99% (parole denied), KMNO admitted only after two consistent cycles,
and FIGHT's instant re-entry refused by the anti-flap cooldown. The
replay proves the mechanism and its tamper-evident chain
(`scripts/verify_evidence.py` recomputes it offline); it is not
evidence about what any token did after the live timestamp. A live
watch feeding the same machine on a schedule is the roadmap step.

Read-only and paper-only throughout: no signing, no keys, no real
funds, no buy signals. A guard doesn't go inside.

## How CoinGecko API is used (copy-ready)

CoinGecko is the sole market-data source. The live run uses
`GET /coins/markets?category=solana-ecosystem&per_page=250` for long-tail
discovery and for every verdict's evidence: price, market cap, FDV, 24h
volume, 24h/7d change, and `ath_change_percentage`. It also uses
`GET /coins/solana/contract/{mint}` to verify displayed mints (12
lookups, 0 dropped), `GET /simple/token_price/solana` as a door-list
price/market-cap cross-check, and `GET /ping` as a health check. The
Demo key comes from the `COINGECKO_API_KEY` environment variable only,
with a conservative self-imposed rate limit and 429 backoff.

Attribution: Data provided by CoinGecko (https://www.coingecko.com).

## How Solana is used (copy-ready)

The universe is Solana's long tail (`solana-ecosystem` category).
Mints are resolved from public sources and verified via CoinGecko
contract lookups before display (coverage: 142/218 band, 85/113
in-scope, 10/10 door list); an unverified mint caps a token at WATCH —
no verified mint, no paper entry. The dashboard links valid mints to
Solscan. A read-only Solana RPC exhibit (`getAccountInfo`,
`getTokenSupply`) checks mint/freeze authority and supply for FIGHT.
There are no write methods anywhere; nothing is signed or sent.

## Links

- Repo: [PLACEHOLDER — publish only with Shina's approval]
- Demo video (60–90s): [PLACEHOLDER — upload only with Shina's approval]
- Screenshots: `screenshots-live/01–06` (hero score-89/85 refusal, door
  list, refusal receipt, refusal reasons, stamp GIF, FIGHT exhibit)
- Shift log: `output-replay/shift-log.html` + `shift-log.json`
  (REPLAY/STRESS on the live base — labelled not live, not historical;
  regenerate with `python3 scripts/replay_shift_log.py`, verify with
  `python3 scripts/verify_evidence.py`)

## Screenshot captions

1. `01-score-89-turned-away.png` — WOO 89 & PORTAL 85, DITOLAK DI
   PINTU. Live CoinGecko run, 218 checked: 105 out of scope, 56
   refused, 18 watch, 39 paper.
2. `02-door-list.png` — The door list: 105 / 56 / 18 / 39, top-10 let
   in (FIGHT 86 … SI 80), refused first, scores second.
3. `03-refusal-receipt.png` — Akta penolakan for WOO: rule, evidence,
   timestamp, receipt hash.
4. `04-why-most-get-refused.png` — 33 collapsed from ATH, 22 illiquid,
   1 dilution overhang (first rule fired, same run); plus 105 out of
   scope before trial.
5. `05-stamp.gif` — Animated DITOLAK DI PINTU stamp on WOO 89.
6. `06-exhibit-fight.png` — FIGHT exhibit: mint authority still live,
   top-5 token accounts 72.98%, exit liquidity 0.166% of market cap.
   Indication only, not an accusation.
