"""Alert system for Crypto Sentinel.

Supports console, email (SMTP), and webhook delivery channels.
"""

from __future__ import annotations

import json
import logging
import smtplib
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from email.mime.text import MIMEText
from typing import Any

import aiohttp

from .config import AlertChannel, AlertRule, AlertType, EmailConfig, WebhookConfig
from .providers import PriceData

logger = logging.getLogger(__name__)


class AlertEvent:
    """Represents a triggered alert event."""

    def __init__(self, rule: AlertRule, price_data: PriceData) -> None:
        self.rule = rule
        self.price_data = price_data
        self.timestamp = datetime.now(timezone.utc)

    @property
    def message(self) -> str:
        """Human-readable alert message."""
        symbol = self.price_data.symbol.upper()
        price = self.price_data.price
        currency = self.price_data.currency.upper()
        if self.rule.alert_type == AlertType.ABOVE:
            return (
                f"🔔 {symbol} is above {self.rule.threshold:,.2f} {currency}! "
                f"Current price: {price:,.2f} {currency}"
            )
        elif self.rule.alert_type == AlertType.BELOW:
            return (
                f"🔔 {symbol} is below {self.rule.threshold:,.2f} {currency}! "
                f"Current price: {price:,.2f} {currency}"
            )
        elif self.rule.alert_type == AlertType.PERCENT_CHANGE:
            change = self.price_data.change_24h or 0.0
            return (
                f"🔔 {symbol} 24h change ({change:+.2f}%) exceeded "
                f"threshold ({self.rule.threshold:+.2f}%). "
                f"Current price: {price:,.2f} {currency}"
            )
        return f"🔔 Alert for {symbol} at {price:,.2f} {currency}"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict (for webhook payloads)."""
        return {
            "token": self.price_data.symbol,
            "token_id": self.price_data.token_id,
            "price": self.price_data.price,
            "currency": self.price_data.currency,
            "alert_type": self.rule.alert_type.value,
            "threshold": self.rule.threshold,
            "change_24h": self.price_data.change_24h,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
        }


class AlertHandler(ABC):
    """Base class for alert delivery handlers."""

    @abstractmethod
    async def send(self, event: AlertEvent) -> bool:
        """Send an alert event. Returns True on success."""
        ...


class ConsoleAlertHandler(AlertHandler):
    """Print alerts to the terminal."""

    async def send(self, event: AlertEvent) -> bool:
        """Print alert to stdout.

        Args:
            event: The alert event to display.

        Returns:
            Always True.
        """
        timestamp = event.timestamp.strftime("%Y-%m-%d %H:%M:%S UTC")
        print(f"[{timestamp}] {event.message}")
        return True


class EmailAlertHandler(AlertHandler):
    """Send alerts via SMTP email."""

    def __init__(self, config: EmailConfig) -> None:
        self.config = config

    async def send(self, event: AlertEvent) -> bool:
        """Send an email alert.

        Args:
            event: The alert event to deliver.

        Returns:
            True if email was sent successfully, False otherwise.
        """
        if not self.config.to_addrs:
            logger.warning("No email recipients configured")
            return False

        try:
            msg = MIMEText(event.message)
            msg["Subject"] = f"Crypto Sentinel Alert: {event.price_data.symbol.upper()}"
            msg["From"] = self.config.from_addr
            msg["To"] = ", ".join(self.config.to_addrs)

            with smtplib.SMTP(self.config.smtp_host, self.config.smtp_port) as server:
                if self.config.use_tls:
                    server.starttls()
                if self.config.username:
                    server.login(self.config.username, self.config.password)
                server.send_message(msg)

            logger.info("Email alert sent for %s", event.price_data.symbol)
            return True
        except Exception:
            logger.exception("Failed to send email alert")
            return False


class WebhookAlertHandler(AlertHandler):
    """Send alerts via HTTP webhook."""

    def __init__(self, config: WebhookConfig) -> None:
        self.config = config

    async def send(self, event: AlertEvent) -> bool:
        """POST alert data to webhook URL.

        Args:
            event: The alert event to deliver.

        Returns:
            True if webhook responded with 2xx, False otherwise.
        """
        if not self.config.url:
            logger.warning("No webhook URL configured")
            return False

        try:
            async with aiohttp.ClientSession() as session:
                async with session.request(
                    self.config.method,
                    self.config.url,
                    json=event.to_dict(),
                    headers=self.config.headers,
                ) as resp:
                    ok = 200 <= resp.status < 300
                    if ok:
                        logger.info("Webhook alert sent for %s", event.price_data.symbol)
                    else:
                        logger.warning("Webhook returned %d", resp.status)
                    return ok
        except Exception:
            logger.exception("Failed to send webhook alert")
            return False


class AlertDispatcher:
    """Evaluates alert rules and dispatches to configured handlers."""

    def __init__(
        self,
        handlers: dict[AlertChannel, AlertHandler] | None = None,
    ) -> None:
        self.handlers: dict[AlertChannel, AlertHandler] = handlers or {
            AlertChannel.CONSOLE: ConsoleAlertHandler(),
        }

    def evaluate(self, rule: AlertRule, price_data: PriceData) -> AlertEvent | None:
        """Check if a rule is triggered by current price data.

        Args:
            rule: The alert rule to evaluate.
            price_data: Current price data for the token.

        Returns:
            An AlertEvent if triggered, None otherwise.
        """
        if rule.triggered:
            return None

        triggered = False
        if rule.alert_type == AlertType.ABOVE and price_data.price >= rule.threshold:
            triggered = True
        elif rule.alert_type == AlertType.BELOW and price_data.price <= rule.threshold:
            triggered = True
        elif rule.alert_type == AlertType.PERCENT_CHANGE:
            change = abs(price_data.change_24h or 0.0)
            if change >= abs(rule.threshold):
                triggered = True

        if triggered:
            rule.triggered = True
            return AlertEvent(rule, price_data)
        return None

    async def dispatch(self, event: AlertEvent) -> None:
        """Send an alert event through all configured channels.

        Args:
            event: The alert event to deliver.
        """
        for channel in event.rule.channels:
            handler = self.handlers.get(channel)
            if handler:
                await handler.send(event)
            else:
                logger.warning("No handler for channel %s", channel.value)
