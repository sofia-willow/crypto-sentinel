"""Webhook integration example.

Sends alerts to a webhook endpoint when thresholds are crossed.
Replace WEBHOOK_URL with your actual endpoint (e.g. Slack, Discord, custom).
"""

import asyncio

from sentinel.alerts import AlertDispatcher, ConsoleAlertHandler, WebhookAlertHandler
from sentinel.config import (
    AlertChannel,
    AlertType,
    SentinelConfig,
    WebhookConfig,
)
from sentinel.monitor import PriceMonitor

WEBHOOK_URL = "https://hooks.example.com/your-webhook-endpoint"


async def main() -> None:
    config = SentinelConfig(
        tokens=["btc", "eth"],
        poll_interval=60.0,
    )

    # Alerts fire to both console and webhook
    channels = [AlertChannel.CONSOLE, AlertChannel.WEBHOOK]
    config.add_alert("btc", AlertType.ABOVE, 100_000, channels)
    config.add_alert("eth", AlertType.BELOW, 1_500, channels)

    # Set up webhook handler
    webhook_config = WebhookConfig(
        url=WEBHOOK_URL,
        headers={"Content-Type": "application/json"},
    )

    dispatcher = AlertDispatcher(
        handlers={
            AlertChannel.CONSOLE: ConsoleAlertHandler(),
            AlertChannel.WEBHOOK: WebhookAlertHandler(webhook_config),
        }
    )

    monitor = PriceMonitor(config=config, dispatcher=dispatcher)

    print("🔔 Monitoring with webhook alerts...")
    print(f"   Webhook: {WEBHOOK_URL}\n")

    try:
        await monitor.run()
    except KeyboardInterrupt:
        monitor.stop()


if __name__ == "__main__":
    asyncio.run(main())
