"""Price data providers for Crypto Sentinel.

Uses the CoinGecko free API (no key required).
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import aiohttp

logger = logging.getLogger(__name__)

# CoinGecko free tier: ~10-30 req/min. We stay well under.
COINGECKO_BASE = "https://api.coingecko.com/api/v3"
DEFAULT_RATE_LIMIT = 1.5  # seconds between requests

# Common aliases → CoinGecko IDs
SYMBOL_ALIASES: dict[str, str] = {
    "btc": "bitcoin",
    "eth": "ethereum",
    "sol": "solana",
    "ada": "cardano",
    "dot": "polkadot",
    "doge": "dogecoin",
    "xrp": "ripple",
    "bnb": "binancecoin",
    "avax": "avalanche-2",
    "matic": "matic-network",
    "link": "chainlink",
    "atom": "cosmos",
    "ltc": "litecoin",
    "uni": "uniswap",
    "shib": "shiba-inu",
}


def resolve_token_id(symbol: str) -> str:
    """Resolve a ticker symbol to a CoinGecko coin ID.

    Args:
        symbol: Token ticker (e.g. 'btc') or CoinGecko ID (e.g. 'bitcoin').

    Returns:
        The CoinGecko coin ID string.
    """
    return SYMBOL_ALIASES.get(symbol.lower(), symbol.lower())


@dataclass
class PriceData:
    """Price data for a single token."""

    token_id: str
    symbol: str
    price: float
    currency: str
    market_cap: float | None = None
    volume_24h: float | None = None
    change_24h: float | None = None
    last_updated: float = 0.0


@dataclass
class CoinGeckoProvider:
    """Async price provider using the CoinGecko free API."""

    base_url: str = COINGECKO_BASE
    rate_limit: float = DEFAULT_RATE_LIMIT
    _last_request: float = field(default=0.0, init=False, repr=False)
    _session: aiohttp.ClientSession | None = field(default=None, init=False, repr=False)

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={"Accept": "application/json"}
            )
        return self._session

    async def close(self) -> None:
        """Close the underlying HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def _throttle(self) -> None:
        """Respect rate limiting between requests."""
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.rate_limit:
            await asyncio.sleep(self.rate_limit - elapsed)
        self._last_request = time.monotonic()

    async def _get(self, endpoint: str, params: dict[str, Any] | None = None) -> Any:
        """Make a throttled GET request to CoinGecko.

        Args:
            endpoint: API path (without base URL).
            params: Query parameters.

        Returns:
            Parsed JSON response.

        Raises:
            aiohttp.ClientResponseError: On HTTP errors.
        """
        await self._throttle()
        session = await self._ensure_session()
        url = f"{self.base_url}{endpoint}"
        logger.debug("GET %s params=%s", url, params)
        async with session.get(url, params=params) as resp:
            resp.raise_for_status()
            return await resp.json()

    async def get_prices(
        self,
        tokens: list[str],
        vs_currency: str = "usd",
    ) -> list[PriceData]:
        """Fetch current prices for a list of tokens.

        Args:
            tokens: List of ticker symbols or CoinGecko IDs.
            vs_currency: Quote currency (default: 'usd').

        Returns:
            List of PriceData objects with current prices.
        """
        if not tokens:
            return []

        ids = [resolve_token_id(t) for t in tokens]
        symbol_map = {resolve_token_id(t): t.lower() for t in tokens}
        ids_str = ",".join(ids)

        data = await self._get(
            "/simple/price",
            params={
                "ids": ids_str,
                "vs_currencies": vs_currency,
                "include_market_cap": "true",
                "include_24hr_vol": "true",
                "include_24hr_change": "true",
            },
        )

        results: list[PriceData] = []
        now = time.time()
        for coin_id in ids:
            info = data.get(coin_id, {})
            if not info:
                logger.warning("No data returned for %s", coin_id)
                continue
            results.append(
                PriceData(
                    token_id=coin_id,
                    symbol=symbol_map.get(coin_id, coin_id),
                    price=info.get(vs_currency, 0.0),
                    currency=vs_currency,
                    market_cap=info.get(f"{vs_currency}_market_cap"),
                    volume_24h=info.get(f"{vs_currency}_24h_vol"),
                    change_24h=info.get(f"{vs_currency}_24h_change"),
                    last_updated=now,
                )
            )
        return results

    async def ping(self) -> bool:
        """Check if the CoinGecko API is reachable.

        Returns:
            True if API responds with 'gecko_says', False otherwise.
        """
        try:
            data = await self._get("/ping")
            return "gecko_says" in data
        except Exception:
            logger.exception("CoinGecko ping failed")
            return False
