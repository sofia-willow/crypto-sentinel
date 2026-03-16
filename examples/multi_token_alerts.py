"""Multi-token alert example.

Monitors several tokens and fires console alerts on price thresholds.
"""

import asyncio

from sentinel.config import AlertType, SentinelConfig
from sentinel.monitor import PriceMonitor


async def main() -> None:
    config = SentinelConfig(
        tokens=["btc", "eth", "sol", "doge"],
        poll_interval=30.0,
    )

    # Alert if BTC goes above 90k or below 75k
    config.add_alert("btc", AlertType.ABOVE, 90_000)
    config.add_alert("btc", AlertType.BELOW, 75_000)

    # Alert if ETH drops below 1500
    config.add_alert("eth", AlertType.BELOW, 1_500)

    # Alert on large SOL moves (>10% in 24h)
    config.add_alert("sol", AlertType.PERCENT_CHANGE, 10.0)

    monitor = PriceMonitor(config=config)

    print("🔔 Monitoring BTC, ETH, SOL, DOGE with alerts...")
    print(f"   {len(config.alert_rules)} rules active\n")

    try:
        await monitor.run()
    except KeyboardInterrupt:
        monitor.stop()


if __name__ == "__main__":
    asyncio.run(main())
