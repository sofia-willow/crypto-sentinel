"""Basic price monitoring example.

Fetches current prices for BTC and ETH every 30 seconds.
"""

import asyncio

from sentinel.config import SentinelConfig
from sentinel.monitor import PriceMonitor
from sentinel.providers import PriceData


def print_prices(prices: list[PriceData]) -> None:
    """Simple price printer callback."""
    for p in prices:
        change = f"{p.change_24h:+.2f}%" if p.change_24h else "N/A"
        print(f"  {p.symbol.upper()}: ${p.price:,.2f} ({change})")
    print()


async def main() -> None:
    config = SentinelConfig(
        tokens=["btc", "eth"],
        poll_interval=30.0,
    )

    monitor = PriceMonitor(config=config, on_update=print_prices)

    print("🔔 Starting basic monitor... (Ctrl+C to stop)")
    try:
        await monitor.run()
    except KeyboardInterrupt:
        monitor.stop()


if __name__ == "__main__":
    asyncio.run(main())
