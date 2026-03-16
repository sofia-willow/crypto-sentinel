"""Tests for the providers module."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sentinel.providers import (
    CoinGeckoProvider,
    PriceData,
    SYMBOL_ALIASES,
    resolve_token_id,
)


class _FakeResponse:
    """Fake aiohttp response that works as an async context manager."""

    def __init__(self, json_data: dict, status: int = 200) -> None:
        self._json_data = json_data
        self.status = status

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise Exception(f"HTTP {self.status}")

    async def json(self) -> dict:
        return self._json_data

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


class _FakeSession:
    """Fake aiohttp.ClientSession."""

    def __init__(self, response: _FakeResponse) -> None:
        self._response = response
        self.closed = False

    def get(self, url, **kwargs):
        return self._response

    async def close(self):
        self.closed = True


class TestResolveTokenId(unittest.TestCase):
    """Tests for resolve_token_id."""

    def test_known_alias(self) -> None:
        self.assertEqual(resolve_token_id("btc"), "bitcoin")
        self.assertEqual(resolve_token_id("ETH"), "ethereum")

    def test_unknown_passes_through(self) -> None:
        self.assertEqual(resolve_token_id("bitcoin"), "bitcoin")
        self.assertEqual(resolve_token_id("some-new-coin"), "some-new-coin")

    def test_case_insensitive(self) -> None:
        self.assertEqual(resolve_token_id("BTC"), "bitcoin")
        self.assertEqual(resolve_token_id("Sol"), "solana")


class TestCoinGeckoProvider(unittest.TestCase):
    """Tests for CoinGeckoProvider with mocked HTTP."""

    def setUp(self) -> None:
        self.provider = CoinGeckoProvider(rate_limit=0.0)

    def tearDown(self) -> None:
        asyncio.get_event_loop().run_until_complete(self.provider.close())

    def _run(self, coro):
        return asyncio.get_event_loop().run_until_complete(coro)

    def test_get_prices_returns_data(self) -> None:
        """Test that get_prices parses API response correctly."""
        fake_resp = _FakeResponse({
            "bitcoin": {
                "usd": 84000.0,
                "usd_market_cap": 1650000000000,
                "usd_24h_vol": 35000000000,
                "usd_24h_change": 2.5,
            },
            "ethereum": {
                "usd": 1900.0,
                "usd_market_cap": 230000000000,
                "usd_24h_vol": 12000000000,
                "usd_24h_change": -1.2,
            },
        })
        self.provider._session = _FakeSession(fake_resp)

        prices = self._run(self.provider.get_prices(["btc", "eth"]))

        self.assertEqual(len(prices), 2)
        btc = next(p for p in prices if p.symbol == "btc")
        self.assertEqual(btc.price, 84000.0)
        self.assertEqual(btc.token_id, "bitcoin")
        self.assertAlmostEqual(btc.change_24h, 2.5)

        eth = next(p for p in prices if p.symbol == "eth")
        self.assertEqual(eth.price, 1900.0)

    def test_get_prices_empty_tokens(self) -> None:
        """Test that empty token list returns empty result."""
        result = self._run(self.provider.get_prices([]))
        self.assertEqual(result, [])

    def test_ping_success(self) -> None:
        """Test ping returns True on valid response."""
        fake_resp = _FakeResponse({"gecko_says": "(V3) To the Moon!"})
        self.provider._session = _FakeSession(fake_resp)

        result = self._run(self.provider.ping())
        self.assertTrue(result)

    def test_ping_failure(self) -> None:
        """Test ping returns False on error."""
        fake_resp = _FakeResponse({}, status=500)
        self.provider._session = _FakeSession(fake_resp)

        result = self._run(self.provider.ping())
        self.assertFalse(result)


class TestPriceData(unittest.TestCase):
    """Tests for PriceData dataclass."""

    def test_creation(self) -> None:
        pd = PriceData(
            token_id="bitcoin",
            symbol="btc",
            price=84000.0,
            currency="usd",
        )
        self.assertEqual(pd.price, 84000.0)
        self.assertIsNone(pd.market_cap)

    def test_optional_fields(self) -> None:
        pd = PriceData(
            token_id="ethereum",
            symbol="eth",
            price=1900.0,
            currency="usd",
            change_24h=-3.5,
            market_cap=230000000000,
        )
        self.assertEqual(pd.change_24h, -3.5)


if __name__ == "__main__":
    unittest.main()
