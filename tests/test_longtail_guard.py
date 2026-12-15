import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from longtail_guard.app import load_fixture
from longtail_guard.coingecko import CoinGeckoClient, MissingApiKey, RateLimiter
from longtail_guard.engine import (PaperLedger, TokenSnapshot, door_list,
                                   rank_tokens, score_token)
from longtail_guard.solana import (SolanaRpc, concentration, exit_indication,
                                   explorer_url, is_valid_mint,
                                   parse_mint_account)
from longtail_guard.universe import (LIQUID_STAKING, LONG_TAIL, RWA_OR_VAULT,
                                     STABLECOIN, TOKENIZED_EQUITY,
                                     WRAPPED_BRIDGED, classify_universe)


def snap(**kw):
    base = dict(coin_id="x", symbol="X", name="X",
                mint="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
                price_usd=1.0, market_cap_usd=40_000_000, fdv_usd=50_000_000,
                volume_24h_usd=3_000_000, change_24h_pct=2.0,
                change_7d_pct=8.0, ath_change_pct=-40.0,
                source="FIXTURE-SYNTHETIC", fetched_at="2026-12-14T19:45:00+07:00")
    base.update(kw)
    return TokenSnapshot(**base)


class TestGate(unittest.TestCase):
    def test_healthy_allows_paper(self):
        v = score_token(snap())
        self.assertEqual(v.decision, "ALLOW_PAPER")
        self.assertGreater(v.max_paper_allocation_pct, 0)
        self.assertEqual(v.provenance["source"], "FIXTURE-SYNTHETIC")

    def test_illiquid_blocked(self):
        v = score_token(snap(volume_24h_usd=10_000))
        self.assertEqual(v.decision, "BLOCK")
        self.assertIn("illiquid", v.reasons[0])

    def test_pump_blocked(self):
        self.assertEqual(score_token(snap(change_24h_pct=150)).decision, "BLOCK")

    def test_dilution_blocked(self):
        self.assertEqual(score_token(snap(fdv_usd=600_000_000)).decision, "BLOCK")

    def test_dead_and_tiny_blocked(self):
        self.assertEqual(score_token(snap(ath_change_pct=-99.5)).decision, "BLOCK")
        self.assertEqual(score_token(snap(market_cap_usd=100_000)).decision, "BLOCK")

    def test_fixture_end_to_end_ranking(self):
        tokens, warning = load_fixture()
        self.assertIn("FIXTURE-SYNTHETIC", warning)
        verdicts = rank_tokens(tokens)
        decisions = {v.symbol: v.decision for v in verdicts}
        self.assertEqual(decisions["HLTH"], "ALLOW_PAPER")
        for sym in ("TRAP", "PUMP", "DILU", "DEAD", "TINY"):
            self.assertEqual(decisions[sym], "BLOCK", sym)
        self.assertEqual(verdicts[0].decision, "ALLOW_PAPER")  # ranked first


class TestLedger(unittest.TestCase):
    def test_chain_and_tamper_detection(self):
        ledger = PaperLedger()
        ledger.record(score_token(snap()), "PAPER_BUY", 500, 1.0,
                      "2026-12-14T20:00:00+07:00")
        self.assertTrue(ledger.verify())
        ledger.entries[0]["notional_usd"] = 999999  # tamper
        self.assertFalse(ledger.verify())

    def test_blocked_buy_refused(self):
        ledger = PaperLedger()
        with self.assertRaises(ValueError):
            ledger.record(score_token(snap(volume_24h_usd=1)), "PAPER_BUY",
                          100, 1.0, "2026-12-14T20:00:00+07:00")


class TestSolana(unittest.TestCase):
    def test_mint_validation(self):
        self.assertTrue(is_valid_mint("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"))
        self.assertTrue(is_valid_mint("So11111111111111111111111111111111111111112"))
        self.assertFalse(is_valid_mint("not-a-mint"))
        self.assertFalse(is_valid_mint("0OIl" * 10))  # non-base58 chars
        self.assertFalse(is_valid_mint(""))
        self.assertIn("solscan.io/token/", explorer_url(
            "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"))

    def test_rpc_read_only_with_mock(self):
        seen = {}

        def fake_opener(url, payload):
            seen["body"] = json.loads(payload)
            return {"result": {"value": {"amount": "1000", "decimals": 6}}}

        rpc = SolanaRpc(opener=fake_opener)
        out = rpc.token_supply("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v")
        self.assertEqual(out["value"]["decimals"], 6)
        self.assertEqual(seen["body"]["method"], "getTokenSupply")
        self.assertFalse(hasattr(rpc, "send_transaction"))


class TestCoinGeckoAdapter(unittest.TestCase):
    def test_missing_key_refuses_live(self):
        client = CoinGeckoClient(api_key="", opener=lambda u, h: (200, {}))
        with self.assertRaises(MissingApiKey):
            client.solana_markets()

    def test_header_and_url(self):
        seen = {}

        def fake_opener(url, headers):
            seen["url"], seen["headers"] = url, headers
            return 200, [{"id": "x"}]

        client = CoinGeckoClient(api_key="TEST-KEY-NOT-REAL",
                                 opener=fake_opener,
                                 limiter=RateLimiter(6000))
        self.assertEqual(client.solana_markets()[0]["id"], "x")
        self.assertIn("category=solana-ecosystem", seen["url"])
        self.assertEqual(seen["headers"]["x-cg-demo-api-key"],
                         "TEST-KEY-NOT-REAL")

    def test_429_backoff_then_success(self):
        calls = {"n": 0}

        def flaky(url, headers):
            calls["n"] += 1
            return (429, {"error": "rate"}) if calls["n"] < 3 else (200, {"ok": 1})

        client = CoinGeckoClient(api_key="K", opener=flaky,
                                 limiter=RateLimiter(6000),
                                 sleep=lambda s: None)
        self.assertEqual(client.ping(), {"ok": 1})
        self.assertEqual(calls["n"], 3)


class TestUniverse(unittest.TestCase):
    def test_stablecoins_out_of_scope(self):
        for cid, sym, name in [
                ("paxos-standard", "USDP", "Pax Dollar"),
                ("jupusd", "JUPUSD", "JupUSD"),
                ("straitsx-xusd", "XUSD", "StraitsX XUSD"),
                ("societe-generale-forge-eurcv", "EURCV", "EUR CoinVertible"),
                ("usd-coin", "USDC", "USD Coin")]:
            self.assertEqual(classify_universe(cid, sym, name)[0], STABLECOIN, cid)

    def test_tokenized_equity_out_of_scope(self):
        for cid, sym, name in [
                ("tesla-ondo-tokenized-stock", "TSLAON",
                 "Tesla (Ondo Tokenized Stock)"),
                ("spacex-backpack-securities", "SPCX",
                 "SpaceX (Backpack Securities)"),
                ("nvidia-xstock", "NVDAX", "NVIDIA xStock"),
                ("openai-republic-pre-ipo", "PREOPAI",
                 "OpenAI (Republic Pre-IPO)"),
                ("ishares-core-s-p-500-etf-ondo-tokenized-etf", "IVVON",
                 "iShares Core S&P 500 ETF (Ondo Tokenized ETF)")]:
            self.assertEqual(classify_universe(cid, sym, name)[0],
                             TOKENIZED_EQUITY, cid)

    def test_representations_out_of_scope(self):
        self.assertEqual(classify_universe(
            "okx-wrapped-btc", "XBTC", "OKX Wrapped BTC")[0], WRAPPED_BRIDGED)
        self.assertEqual(classify_universe(
            "wormhole-bridged-hype", "HYPE", "Wormhole Bridged HYPE")[0],
            WRAPPED_BRIDGED)
        self.assertEqual(classify_universe(
            "jupiter-staked-sol", "JUPSOL", "Jupiter Staked SOL")[0],
            LIQUID_STAKING)
        self.assertEqual(classify_universe("ousg", "OUSG",
                                           "Ondo Short-Term U.S. Government "
                                           "Bond Fund")[0], RWA_OR_VAULT)

    def test_native_long_tail_stays_in_scope(self):
        for cid, sym, name in [("raydium", "RAY", "Raydium"),
                               ("fight-2", "FIGHT", "FIGHT"),
                               ("portal-2", "PORTAL", "Portal"),
                               ("chip-2", "CHIP", "USD.AI")]:
            self.assertEqual(classify_universe(cid, sym, name)[0],
                             LONG_TAIL, cid)

    def test_perfect_stablecoin_never_allows(self):
        v = score_token(snap(coin_id="jupusd", symbol="JUPUSD", name="JupUSD",
                             price_usd=1.0, ath_change_pct=0.0))
        self.assertEqual(v.decision, "OUT_OF_SCOPE")
        self.assertEqual(v.max_paper_allocation_pct, 0.0)
        self.assertEqual(v.provenance["category"], STABLECOIN)

    def test_door_list_excludes_out_of_scope_and_caps_at_10(self):
        toks = [snap(coin_id=f"c{i}", symbol=f"C{i}", name=f"C{i}")
                for i in range(15)]
        toks.append(snap(coin_id="tesla-ondo-tokenized-stock",
                         symbol="TSLAON", name="Tesla (Ondo Tokenized Stock)",
                         ath_change_pct=0.0))
        verdicts = rank_tokens(toks)
        door = door_list(verdicts)
        self.assertEqual(len(door), 10)
        self.assertTrue(all(v.decision == "ALLOW_PAPER" for v in door))
        self.assertNotIn("TSLAON", [v.symbol for v in door])

    def test_unresolved_mint_caps_at_watch(self):
        v = score_token(snap(coin_id="starpower", symbol="STAR",
                             name="Starpower", mint=""))
        self.assertEqual(v.decision, "WATCH")
        self.assertIn("mint not resolved", v.reasons[0])
        self.assertEqual(v.max_paper_allocation_pct, 0.0)

    def test_ledger_refuses_out_of_scope_and_watch_buys(self):
        ledger = PaperLedger()
        with self.assertRaises(ValueError):
            ledger.record(score_token(snap(coin_id="jupusd", symbol="JUPUSD",
                                           name="JupUSD")),
                          "PAPER_BUY", 100, 1.0, "2026-12-15T03:00:00+07:00")
        with self.assertRaises(ValueError):
            ledger.record(score_token(snap(volume_24h_usd=1_000_000,
                                           change_7d_pct=-40,
                                           ath_change_pct=-90)),
                          "PAPER_BUY", 100, 1.0, "2026-12-15T03:00:00+07:00")


class TestExhibitMath(unittest.TestCase):
    def test_parse_mint_account_authorities(self):
        parsed = parse_mint_account({"value": {
            "owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
            "data": {"parsed": {"info": {
                "decimals": 9, "freezeAuthority": None,
                "mintAuthority": "8TRG47KgD9KgZaHyKH5CKZRCAhfUAzbqivXV8SZWWhYk",
                "isInitialized": True, "supply": "8943425026225194447"}}}}})
        self.assertIsNone(parsed["freeze_authority"])
        self.assertTrue(parsed["mint_authority"])
        self.assertAlmostEqual(parsed["supply_ui"], 8943425026.225195, places=3)

    def test_concentration_and_exit_indication(self):
        holders = [{"pct": p} for p in (26.8, 19.57, 5.0, 4.0, 3.0, 2.0)]
        c = concentration(holders)
        self.assertEqual(c["top1_pct"], 26.8)
        self.assertAlmostEqual(c["top5_pct"], 58.37)
        self.assertIn("indication only", c["caveat"])
        e = exit_indication(81_000_000, 134_320, 5_000_000)
        self.assertAlmostEqual(e["liquidity_to_mcap_pct"], 0.166, places=3)
        self.assertAlmostEqual(e["turnover_24h_pct"], 6.17, places=2)


if __name__ == "__main__":
    unittest.main()
