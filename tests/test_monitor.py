"""Tests for the monitor and alerts modules."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sentinel.alerts import AlertDispatcher, AlertEvent, ConsoleAlertHandler
from sentinel.config import (
    AlertChannel,
    AlertRule,
    AlertType,
    SentinelConfig,
)
from sentinel.monitor import PriceMonitor
from sentinel.providers import CoinGeckoProvider, PriceData


class TestAlertDispatcher(unittest.TestCase):
    """Tests for alert rule evaluation and dispatching."""

    def test_above_triggers(self) -> None:
        """Alert triggers when price is above threshold."""
        rule = AlertRule(token="btc", alert_type=AlertType.ABOVE, threshold=80000)
        pd = PriceData(token_id="bitcoin", symbol="btc", price=84000, currency="usd")
        dispatcher = AlertDispatcher()
        event = dispatcher.evaluate(rule, pd)
        self.assertIsNotNone(event)
        self.assertIn("above", event.message.lower())

    def test_above_does_not_trigger_below(self) -> None:
        """Alert does NOT trigger when price is below threshold."""
        rule = AlertRule(token="btc", alert_type=AlertType.ABOVE, threshold=90000)
        pd = PriceData(token_id="bitcoin", symbol="btc", price=84000, currency="usd")
        dispatcher = AlertDispatcher()
        event = dispatcher.evaluate(rule, pd)
        self.assertIsNone(event)

    def test_below_triggers(self) -> None:
        """Alert triggers when price is below threshold."""
        rule = AlertRule(token="eth", alert_type=AlertType.BELOW, threshold=2000)
        pd = PriceData(token_id="ethereum", symbol="eth", price=1900, currency="usd")
        dispatcher = AlertDispatcher()
        event = dispatcher.evaluate(rule, pd)
        self.assertIsNotNone(event)
        self.assertIn("below", event.message.lower())

    def test_triggered_only_once(self) -> None:
        """Alert should only fire once (until reset)."""
        rule = AlertRule(token="btc", alert_type=AlertType.ABOVE, threshold=80000)
        pd = PriceData(token_id="bitcoin", symbol="btc", price=84000, currency="usd")
        dispatcher = AlertDispatcher()

        event1 = dispatcher.evaluate(rule, pd)
        self.assertIsNotNone(event1)

        event2 = dispatcher.evaluate(rule, pd)
        self.assertIsNone(event2)

    def test_reset_allows_retriggering(self) -> None:
        """After reset, alert can fire again."""
        rule = AlertRule(token="btc", alert_type=AlertType.ABOVE, threshold=80000)
        pd = PriceData(token_id="bitcoin", symbol="btc", price=84000, currency="usd")
        dispatcher = AlertDispatcher()

        dispatcher.evaluate(rule, pd)
        rule.reset()
        event = dispatcher.evaluate(rule, pd)
        self.assertIsNotNone(event)

    def test_percent_change_triggers(self) -> None:
        """Percentage change alert triggers correctly."""
        rule = AlertRule(token="sol", alert_type=AlertType.PERCENT_CHANGE, threshold=5.0)
        pd = PriceData(
            token_id="solana", symbol="sol", price=130, currency="usd", change_24h=7.3
        )
        dispatcher = AlertDispatcher()
        event = dispatcher.evaluate(rule, pd)
        self.assertIsNotNone(event)

    def test_percent_change_no_trigger(self) -> None:
        """Percentage change alert does not trigger below threshold."""
        rule = AlertRule(token="sol", alert_type=AlertType.PERCENT_CHANGE, threshold=10.0)
        pd = PriceData(
            token_id="solana", symbol="sol", price=130, currency="usd", change_24h=3.0
        )
        dispatcher = AlertDispatcher()
        event = dispatcher.evaluate(rule, pd)
        self.assertIsNone(event)


class TestAlertEvent(unittest.TestCase):
    """Tests for AlertEvent formatting."""

    def test_message_format_above(self) -> None:
        rule = AlertRule(token="btc", alert_type=AlertType.ABOVE, threshold=80000)
        pd = PriceData(token_id="bitcoin", symbol="btc", price=84000, currency="usd")
        event = AlertEvent(rule, pd)
        self.assertIn("BTC", event.message)
        self.assertIn("84,000", event.message)

    def test_to_dict(self) -> None:
        rule = AlertRule(token="eth", alert_type=AlertType.BELOW, threshold=2000)
        pd = PriceData(token_id="ethereum", symbol="eth", price=1900, currency="usd")
        event = AlertEvent(rule, pd)
        d = event.to_dict()
        self.assertEqual(d["token"], "eth")
        self.assertEqual(d["price"], 1900)
        self.assertEqual(d["alert_type"], "below")


class TestSentinelConfig(unittest.TestCase):
    """Tests for configuration management."""

    def test_add_alert(self) -> None:
        cfg = SentinelConfig(tokens=["btc"])
        rule = cfg.add_alert("btc", AlertType.ABOVE, 90000)
        self.assertEqual(len(cfg.alert_rules), 1)
        self.assertEqual(rule.threshold, 90000)

    def test_to_dict_roundtrip(self) -> None:
        cfg = SentinelConfig(tokens=["btc", "eth"], poll_interval=15)
        cfg.add_alert("btc", AlertType.ABOVE, 90000)
        d = cfg.to_dict()
        self.assertEqual(d["tokens"], ["btc", "eth"])
        self.assertEqual(len(d["alert_rules"]), 1)

    def test_save_and_load(self, tmp_path: str = "/tmp/test_sentinel_cfg.json") -> None:
        cfg = SentinelConfig(tokens=["btc"], poll_interval=10)
        cfg.add_alert("btc", AlertType.BELOW, 50000)
        cfg.save(tmp_path)

        loaded = SentinelConfig.load(tmp_path)
        self.assertEqual(loaded.tokens, ["btc"])
        self.assertEqual(loaded.poll_interval, 10)
        self.assertEqual(len(loaded.alert_rules), 1)
        self.assertEqual(loaded.alert_rules[0].threshold, 50000)


class TestPriceMonitor(unittest.TestCase):
    """Tests for PriceMonitor with mocked provider."""

    def _run(self, coro):
        return asyncio.get_event_loop().run_until_complete(coro)

    def test_fetch_once(self) -> None:
        """Monitor fetches and caches prices."""
        config = SentinelConfig(tokens=["btc"])
        mock_provider = AsyncMock(spec=CoinGeckoProvider)
        mock_provider.get_prices.return_value = [
            PriceData(token_id="bitcoin", symbol="btc", price=84000, currency="usd")
        ]

        monitor = PriceMonitor(config=config, provider=mock_provider)
        prices = self._run(monitor.fetch_once())

        self.assertEqual(len(prices), 1)
        self.assertEqual(prices[0].price, 84000)
        self.assertIn("btc", monitor.latest_prices)

    def test_check_alerts_dispatches(self) -> None:
        """Monitor evaluates rules and dispatches alerts."""
        config = SentinelConfig(tokens=["btc"])
        config.add_alert("btc", AlertType.ABOVE, 80000)

        mock_handler = AsyncMock()
        mock_handler.send.return_value = True
        dispatcher = AlertDispatcher(handlers={AlertChannel.CONSOLE: mock_handler})

        monitor = PriceMonitor(config=config, dispatcher=dispatcher)
        prices = [
            PriceData(token_id="bitcoin", symbol="btc", price=84000, currency="usd")
        ]
        self._run(monitor.check_alerts(prices))
        mock_handler.send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
