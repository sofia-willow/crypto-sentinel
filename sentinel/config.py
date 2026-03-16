"""Configuration management for Crypto Sentinel."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class AlertType(Enum):
    """Types of price alerts."""

    ABOVE = "above"
    BELOW = "below"
    PERCENT_CHANGE = "percent_change"


class AlertChannel(Enum):
    """Available alert delivery channels."""

    CONSOLE = "console"
    EMAIL = "email"
    WEBHOOK = "webhook"


@dataclass
class AlertRule:
    """A single alert rule for a token."""

    token: str
    alert_type: AlertType
    threshold: float
    channels: list[AlertChannel] = field(default_factory=lambda: [AlertChannel.CONSOLE])
    triggered: bool = False

    def reset(self) -> None:
        """Reset the triggered state so the alert can fire again."""
        self.triggered = False


@dataclass
class EmailConfig:
    """SMTP email configuration."""

    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    username: str = ""
    password: str = ""
    from_addr: str = ""
    to_addrs: list[str] = field(default_factory=list)
    use_tls: bool = True


@dataclass
class WebhookConfig:
    """Webhook delivery configuration."""

    url: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    method: str = "POST"


@dataclass
class SentinelConfig:
    """Top-level configuration for the sentinel monitor."""

    tokens: list[str] = field(default_factory=list)
    vs_currency: str = "usd"
    poll_interval: float = 30.0
    alert_rules: list[AlertRule] = field(default_factory=list)
    email: EmailConfig = field(default_factory=EmailConfig)
    webhook: WebhookConfig = field(default_factory=WebhookConfig)

    def add_alert(
        self,
        token: str,
        alert_type: AlertType,
        threshold: float,
        channels: list[AlertChannel] | None = None,
    ) -> AlertRule:
        """Add an alert rule and return it."""
        rule = AlertRule(
            token=token.lower(),
            alert_type=alert_type,
            threshold=threshold,
            channels=channels or [AlertChannel.CONSOLE],
        )
        self.alert_rules.append(rule)
        return rule

    def to_dict(self) -> dict[str, Any]:
        """Serialize config to a plain dict."""
        return {
            "tokens": self.tokens,
            "vs_currency": self.vs_currency,
            "poll_interval": self.poll_interval,
            "alert_rules": [
                {
                    "token": r.token,
                    "alert_type": r.alert_type.value,
                    "threshold": r.threshold,
                    "channels": [c.value for c in r.channels],
                }
                for r in self.alert_rules
            ],
        }

    def save(self, path: str | Path) -> None:
        """Save configuration to a JSON file."""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load(cls, path: str | Path) -> SentinelConfig:
        """Load configuration from a JSON file."""
        data = json.loads(Path(path).read_text())
        cfg = cls(
            tokens=data.get("tokens", []),
            vs_currency=data.get("vs_currency", "usd"),
            poll_interval=data.get("poll_interval", 30.0),
        )
        for r in data.get("alert_rules", []):
            cfg.add_alert(
                token=r["token"],
                alert_type=AlertType(r["alert_type"]),
                threshold=r["threshold"],
                channels=[AlertChannel(c) for c in r.get("channels", ["console"])],
            )
        return cfg
