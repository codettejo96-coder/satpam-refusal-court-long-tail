"""Solana helpers: mint validation, explorer links, read-only RPC adapter.

Read-only by design: this module never signs, never sends transactions,
and never touches a private key or seed phrase.
"""
import json
import urllib.request

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_INDEX = {c: i for i, c in enumerate(_B58)}


def base58_decode(text):
    """Decode a base58 string to bytes. Raises ValueError on bad input."""
    if not text or any(c not in _B58_INDEX for c in text):
        raise ValueError("not base58")
    n = 0
    for c in text:
        n = n * 58 + _B58_INDEX[c]
    body = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(text) - len(text.lstrip("1"))
    return b"\x00" * pad + body


def is_valid_mint(address):
    """A Solana mint / public key is base58 decoding to exactly 32 bytes."""
    if not isinstance(address, str) or not (32 <= len(address) <= 44):
        return False
    try:
        return len(base58_decode(address)) == 32
    except ValueError:
        return False


def explorer_url(mint):
    if not is_valid_mint(mint):
        raise ValueError(f"invalid Solana mint: {mint!r}")
    return f"https://solscan.io/token/{mint}"


def jupiter_swap_url(mint):
    """Deep link only — opening it is the user's choice; nothing is signed here."""
    if not is_valid_mint(mint):
        raise ValueError(f"invalid Solana mint: {mint!r}")
    return f"https://jup.ag/swap/SOL-{mint}"


class SolanaRpc:
    """Minimal read-only JSON-RPC client (getTokenSupply / getAccountInfo).

    `opener` is injectable for tests; default uses urllib. No write methods
    exist on this class on purpose.
    """

    def __init__(self, rpc_url="https://api.mainnet-beta.solana.com", opener=None):
        self.rpc_url = rpc_url
        self._opener = opener or self._default_opener

    @staticmethod
    def _default_opener(url, payload, timeout=15):
        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _call(self, method, params):
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        ).encode("utf-8")
        out = self._opener(self.rpc_url, payload)
        if "error" in out:
            raise RuntimeError(f"Solana RPC error: {out['error']}")
        return out["result"]

    def token_supply(self, mint):
        if not is_valid_mint(mint):
            raise ValueError(f"invalid Solana mint: {mint!r}")
        return self._call("getTokenSupply", [mint])

    def mint_account(self, mint):
        """Parsed mint account: authorities, decimals, supply (read-only)."""
        if not is_valid_mint(mint):
            raise ValueError(f"invalid Solana mint: {mint!r}")
        result = self._call("getAccountInfo",
                            [mint, {"encoding": "jsonParsed"}])
        return result

    def largest_accounts(self, mint):
        """Top token accounts by balance. Public RPC often rate-limits
        this method (HTTP 429); callers must handle that and fall back to
        a labelled public source instead of inventing concentration."""
        if not is_valid_mint(mint):
            raise ValueError(f"invalid Solana mint: {mint!r}")
        return self._call("getTokenLargestAccounts", [mint])

    def account_exists(self, address):
        if not is_valid_mint(address):
            raise ValueError(f"invalid Solana address: {address!r}")
        result = self._call("getAccountInfo", [address, {"encoding": "base64"}])
        return result.get("value") is not None


def parse_mint_account(account_info_result):
    """Extract authority facts from getAccountInfo(jsonParsed) on a mint.

    Returns dict with mint_authority / freeze_authority (None = revoked),
    decimals, supply_ui. Pure function: replayable from cached RPC JSON.
    """
    value = (account_info_result or {}).get("value") or {}
    info = (((value.get("data") or {}).get("parsed") or {}).get("info")
            or {})
    if not info:
        raise ValueError("not a parsed mint account")
    decimals = info.get("decimals")
    supply_raw = info.get("supply")
    supply_ui = None
    if supply_raw is not None and decimals is not None:
        supply_ui = int(supply_raw) / (10 ** decimals)
    return {
        "mint_authority": info.get("mintAuthority"),
        "freeze_authority": info.get("freezeAuthority"),
        "decimals": decimals,
        "supply_ui": supply_ui,
        "is_initialized": info.get("isInitialized"),
        "owner_program": value.get("owner"),
    }


def concentration(top_holders):
    """Holder-concentration indication from a top-holders list.

    `top_holders` items carry `pct` (share of supply, %). These are token
    accounts, not proven distinct people: pools, vaults and CEX wallets
    inflate the top. Label every output as an indication, never an
    accusation. Pure function for cache/replay + tests.
    """
    pcts = sorted((float(h["pct"]) for h in top_holders
                   if h.get("pct") is not None), reverse=True)
    def top(n):
        return round(sum(pcts[:n]), 2) if pcts else None
    return {
        "accounts_reported": len(pcts),
        "top1_pct": top(1),
        "top5_pct": top(5),
        "top10_pct": top(10),
        "top20_pct": top(20),
        "caveat": ("token accounts, not proven distinct owners; pools/vaults/"
                   "exchange wallets may sit in the top — indication only"),
    }


def exit_indication(market_cap_usd, liquidity_usd, volume_24h_usd):
    """How wide is the exit door? Liquidity & turnover vs market cap."""
    if not market_cap_usd:
        return {"liquidity_to_mcap_pct": None, "turnover_24h_pct": None}
    return {
        "liquidity_to_mcap_pct": (round(100 * liquidity_usd / market_cap_usd, 3)
                                  if liquidity_usd else None),
        "turnover_24h_pct": (round(100 * volume_24h_usd / market_cap_usd, 2)
                             if volume_24h_usd else None),
        "caveat": ("liquidity is a point-in-time public-source reading; "
                   "actual exit slippage depends on size and venue"),
    }
