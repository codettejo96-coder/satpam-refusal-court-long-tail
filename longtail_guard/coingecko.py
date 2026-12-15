"""CoinGecko Demo API adapter.

Key comes from the COINGECKO_API_KEY environment variable only — never
hard-code it, never commit it, never paste it into chat. Without a key the
adapter refuses live calls and the app falls back to labelled fixtures.

Demo tier (per parent research 2026-12-14, not a guarantee): free, no card,
~10,000 credits/month. Default rate limit here is deliberately conservative
(20 calls/min, configurable) to stay well inside any Demo quota.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.coingecko.com/api/v3"


class MissingApiKey(RuntimeError):
    pass


class RateLimiter:
    """Simple minimum-interval limiter (conservative by default)."""

    def __init__(self, max_per_minute=20, clock=time.monotonic, sleep=time.sleep):
        self.interval = 60.0 / max_per_minute
        self._clock, self._sleep = clock, sleep
        self._last = None

    def wait(self):
        now = self._clock()
        if self._last is not None:
            gap = self.interval - (now - self._last)
            if gap > 0:
                self._sleep(gap)
        self._last = self._clock()


class CoinGeckoClient:
    """Thin, testable wrapper. `opener(url, headers) -> (status, dict)`."""

    def __init__(self, api_key=None, opener=None, limiter=None, max_retries=3,
                 sleep=time.sleep):
        self.api_key = api_key if api_key is not None else os.environ.get(
            "COINGECKO_API_KEY", "")
        self._opener = opener or self._default_opener
        self._limiter = limiter or RateLimiter(
            int(os.environ.get("COINGECKO_MAX_PER_MINUTE", "20")))
        self.max_retries = max_retries
        self._sleep = sleep

    @property
    def has_key(self):
        return bool(self.api_key)

    @staticmethod
    def _default_opener(url, headers, timeout=20):
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                return e.code, json.loads(body)
            except json.JSONDecodeError:
                return e.code, {"error": body[:200]}

    def _get(self, path, params=None):
        if not self.has_key:
            raise MissingApiKey(
                "COINGECKO_API_KEY is not set; use fixture mode or add a "
                "free CoinGecko Demo key via environment (see .env.example)")
        url = BASE_URL + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {"accept": "application/json",
                   "x-cg-demo-api-key": self.api_key}
        last = None
        for attempt in range(self.max_retries + 1):
            self._limiter.wait()
            status, payload = self._opener(url, headers)
            if status == 200:
                return payload
            last = (status, payload)
            if status == 429 and attempt < self.max_retries:
                self._sleep(2 ** attempt * 5)  # 5s, 10s, 20s backoff
                continue
            break
        raise RuntimeError(f"CoinGecko HTTP {last[0]}: {str(last[1])[:200]}")

    # -- endpoints used by LongTail Guard ---------------------------------
    def solana_markets(self, per_page=50, page=1):
        """Long-tail discovery: Solana-ecosystem coins by market cap."""
        return self._get("/coins/markets", {
            "vs_currency": "usd", "category": "solana-ecosystem",
            "order": "market_cap_desc", "per_page": per_page, "page": page,
            "sparkline": "false",
            "price_change_percentage": "24h,7d,30d"})

    def token_by_mint(self, mint):
        """Resolve a Solana mint address to CoinGecko coin data."""
        return self._get(f"/coins/solana/contract/{mint}")

    def token_price_by_mint(self, mints):
        return self._get("/simple/token_price/solana", {
            "contract_addresses": ",".join(mints), "vs_currencies": "usd",
            "include_24hr_vol": "true", "include_24hr_change": "true",
            "include_market_cap": "true"})

    def ping(self):
        return self._get("/ping")
