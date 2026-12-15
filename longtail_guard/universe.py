"""Universe hygiene: who is allowed to stand trial in the Refusal Court.

CoinGecko's `solana-ecosystem` category is a neighbourhood, not a universe:
it mixes native long-tail tokens with stablecoins, tokenized equities/ETFs,
RWA funds, wrapped/bridged representations of other assets, liquid-staking
receipts and lending/vault receipts. Letting a dollar stablecoin or a
tokenized Tesla share top the ALLOW door list tells a Solana judge the agent
does not know what it is buying.

`classify_universe` is a transparent, rule-based screen. Every exclusion
carries the rule that fired so the verdict can be audited; anything not
matched stays in scope (`long_tail`) and faces the normal gate. Rules are
ordered: the most specific representation wins. Curated id sets cover known
issuers whose names do not self-describe; pattern rules catch the long tail
of lookalikes (every `*xStock`, every `*ondo-tokenized-*`, symbols carrying
`usd`, "staked SOL" receipts, ...).

This is a scope decision, not a quality judgement: OUT_OF_SCOPE means
"not the asset class this court judges", never "scam" or "safe".
"""
import re

LONG_TAIL = "long_tail"
STABLECOIN = "stablecoin"
TOKENIZED_EQUITY = "tokenized_equity"
RWA_OR_VAULT = "rwa_or_vault"
WRAPPED_BRIDGED = "wrapped_bridged"
LIQUID_STAKING = "liquid_staking"

OUT_OF_SCOPE_CATEGORIES = (
    STABLECOIN, TOKENIZED_EQUITY, RWA_OR_VAULT, WRAPPED_BRIDGED,
    LIQUID_STAKING,
)

# Known stablecoins / fiat tokens whose id+name do not self-describe.
_STABLE_IDS = {
    "usd-coin", "tether", "dai", "paxos-standard", "first-digital-usd",
    "paypal-usd", "true-usd", "gemini-dollar", "usdd",
    "societe-generale-forge-eurcv", "allunity-chf", "cad-digital",
    "xsgd", "schuman-europ", "tokenised-gbp", "brz", "cash-4",
    "wrappedm-by-m0", "usx", "agora-dollar", "straitsx-xusd",
    "jupusd", "usdpt-western-union", "blackrock-daily-reinvestment-"
    "stablecoin-reserve-vehicle",
}
# Yield-bearing dollar receipts are still dollar representations.
_STABLE_ID_HINTS = ("stablecoin", "dollar", "tokenised-gbp", "tokenized-gbp")
# Tokenized equity/ETF/portfolio issuers (Ondo, Backpack Securities,
# Republic pre-IPO, xStocks) plus curated ids.
_EQUITY_ID_HINTS = (
    "tokenized-stock", "tokenized-etf", "xstock", "backpack-securities",
    "pre-ipo", "ondo-tokenized", "tokenized-stock", "securities",
)
_EQUITY_IDS = {
    "ondo-ai-leaders-portfolio", "ondo-magnificent-7-and-crypto-portfolio",
    "ondo-high-growth-powered-by-blackrock",
}
# RWA funds, treasury/credit vehicles, vault & lending receipts.
_RWA_IDS = {
    "ousg", "acred", "vbill", "hinc", "onyc", "otfy",
    "apollo-diversified-credit-securitize-fund",
    "vaneck-treasury-fund", "defi-janus-henderson-anemoy-aaa-clo-fund",
    "neuberger-securitize-high-income-tokenized-fund",
    "nest-blackopal-liquidstone-ii-vault", "payfi-strategy-token-usdc",
    "hastra-prime", "hastra-auto", "hastra-wrapped-ylds",
    "obligate-trade-finance-yield", "onre-tokenized-reinsurance",
    "matrixdock-gold", "tether-gold-tokens", "pax-gold",
}
_RWA_ID_HINTS = (
    "tokenized-fund", "tokenized-reinsurance", "treasury-fund",
    "credit-securitize", "clo-fund", "jupiter-lend-",
)
# Wrapped / bridged representations of an asset that lives elsewhere.
_WRAPPED_IDS = {
    "ignition-fbtc", "solv-btc", "lombard-staked-btc", "gate-wrapped-btc",
    "tbtc", "universal-btc", "solv-protocol-solvbtc-bbn", "okx-wrapped-btc",
    "hex-trust-wrapped-xrp", "wrapped-ethereum-sollet", "wrapped-solana",
    "coinbase-wrapped-btc", "wrapped-bitcoin",
}
_WRAPPED_ID_HINTS = ("wrapped", "bridged", "sollet")
# Liquid-staking receipts (name usually says "Staked SOL"; curate the rest).
_LST_IDS = {
    "msol", "socean-staked-sol", "jpool", "marinade-staked-sol",
    "jito-staked-sol", "sanctum-infinity", "blazestake-staked-sol",
}
_LST_ID_HINTS = ("staked-sol", "staked_sol")


def _norm(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def classify_universe(coin_id, symbol, name):
    """Return (category, reason). category == LONG_TAIL means in scope."""
    cid = _norm(coin_id)
    sym = (symbol or "").lower()
    nm = _norm(name)

    # 1. Tokenized equity / ETF / pre-IPO / securities portfolios.
    if cid in _EQUITY_IDS or any(h in cid or h in nm for h in _EQUITY_ID_HINTS):
        return TOKENIZED_EQUITY, (
            "tokenized equity/ETF representation (issuer wrapper), "
            "not a native long-tail token")
    if "xstock" in nm or nm.endswith("-pre-ipo"):
        return TOKENIZED_EQUITY, "tokenized equity (xStock/pre-IPO wrapper)"

    # 2. Stablecoins & fiat tokens, incl. yield-bearing dollar receipts.
    if cid in _STABLE_IDS or any(h in cid for h in _STABLE_ID_HINTS):
        return STABLECOIN, "stablecoin/fiat representation, not long-tail risk"
    if "usd" in sym or sym in ("usdc", "usdt", "dai", "eurcv", "europ",
                               "chfau", "cadd", "xsgd", "tgbp", "brz"):
        return STABLECOIN, (
            f"symbol {symbol.upper()} carries a fiat/stablecoin marker")
    if "stablecoin" in nm or nm.endswith("-dollar") or "usd-coin" in cid:
        return STABLECOIN, "stablecoin/fiat representation, not long-tail risk"

    # 3. RWA funds / vault & lending receipts.
    if cid in _RWA_IDS or any(h in cid for h in _RWA_ID_HINTS):
        return RWA_OR_VAULT, (
            "RWA fund / vault or lending receipt, not a native long-tail token")
    if "tokenized" in cid or "tokenised" in cid:
        return RWA_OR_VAULT, "tokenized real-world asset representation"

    # 4. Wrapped / bridged representations.
    if cid in _WRAPPED_IDS or any(h in cid or h in nm for h in _WRAPPED_ID_HINTS):
        return WRAPPED_BRIDGED, (
            "wrapped/bridged representation of an asset native elsewhere")

    # 5. Liquid-staking receipts.
    if cid in _LST_IDS or any(h in cid or h in nm for h in _LST_ID_HINTS):
        return LIQUID_STAKING, "liquid-staking receipt, not long-tail risk"

    return LONG_TAIL, "native long-tail token: in scope for the gate"
