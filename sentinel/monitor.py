"""Core price monitoring engine for Crypto Sentinel."""

from __future__ import annotations

import asyncio
import logging
from typing import Callable

from .alerts import AlertDispatcher
from .config import SentinelConfig
from .providers import CoinGeckoProvider, PriceData, resolve_token_id

logger = logging.getLogger(__name__)


class PriceMonitor:
    """Async cryptocurrency price monitor.

    Polls prices at a configurable interval and evaluates alert rules.

    Args:
        config: Sentinel configuration.
        provider: Price data provider (defaults to CoinGecko).
        dispatcher: Alert dispatcher.
        on_update: Optional callback invoked with new prices each cycle.
    """

    def __init__(
        self,
        config: SentinelConfig,
        provider: CoinGeckoProvider | None = None,
        dispatcher: AlertDispatcher | None = None,
        on_update: Callable[[list[PriceData]], None] | None = None,
    ) -> None:
        self.config = config
        self.provider = provider or CoinGeckoProvider()
        self.dispatcher = dispatcher or AlertDispatcher()
        self.on_update = on_update
        self._running = False
        self._latest_prices: dict[str, PriceData] = {}

    @property
    def latest_prices(self) -> dict[str, PriceData]:
        """Most recent price data keyed by symbol."""
        return dict(self._latest_prices)

    async def fetch_once(self) -> list[PriceData]:
        """Fetch prices once for all configured tokens.

        Returns:
            List of PriceData from the provider.

        Raises:
            Exception: On API errors (logged and re-raised).
        """
        prices = await self.provider.get_prices(
            self.config.tokens,
            self.config.vs_currency,
        )
        # Update latest cache
        for p in prices:
            self._latest_prices[p.symbol] = p
        return prices

    async def check_alerts(self, prices: list[PriceData]) -> None:
        """Evaluate all alert rules against current prices.

        Args:
            prices: Current price data to check against rules.
        """
        price_by_id: dict[str, PriceData] = {p.token_id: p for p in prices}
        price_by_sym: dict[str, PriceData] = {p.symbol: p for p in prices}

        for rule in self.config.alert_rules:
            token_id = resolve_token_id(rule.token)
            pd = price_by_id.get(token_id) or price_by_sym.get(rule.token)
            if not pd:
                continue
            event = self.dispatcher.evaluate(rule, pd)
            if event:
                await self.dispatcher.dispatch(event)

    async def run(self) -> None:
        """Start the monitoring loop. Runs until stop() is called."""
        self._running = True
        logger.info(
            "Monitoring %s every %.0fs",
            ", ".join(self.config.tokens),
            self.config.poll_interval,
        )
        while self._running:
            try:
                prices = await self.fetch_once()
                if self.on_update:
                    self.on_update(prices)
                await self.check_alerts(prices)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Error fetching prices")

            try:
                await asyncio.sleep(self.config.poll_interval)
            except asyncio.CancelledError:
                break

        await self.provider.close()
        logger.info("Monitor stopped")

    def stop(self) -> None:
        """Signal the monitoring loop to stop."""
        self._running = False
