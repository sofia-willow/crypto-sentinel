"""CLI interface for Crypto Sentinel."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from .alerts import (
    AlertDispatcher,
    ConsoleAlertHandler,
    EmailAlertHandler,
    WebhookAlertHandler,
)
from .config import (
    AlertChannel,
    AlertType,
    EmailConfig,
    SentinelConfig,
    WebhookConfig,
)
from .monitor import PriceMonitor
from .providers import PriceData


def _format_price_table(prices: list[PriceData]) -> str:
    """Build a formatted price table string.

    Args:
        prices: List of PriceData to display.

    Returns:
        Formatted table as a string.
    """
    if not prices:
        return "No price data available."

    header = f"{'Token':<10} {'Price':>14} {'24h Change':>12} {'Market Cap':>18}"
    sep = "─" * len(header)
    lines = [sep, header, sep]

    for p in sorted(prices, key=lambda x: x.price, reverse=True):
        change = f"{p.change_24h:+.2f}%" if p.change_24h is not None else "N/A"
        mcap = f"${p.market_cap:,.0f}" if p.market_cap else "N/A"
        arrow = "🟢" if (p.change_24h or 0) >= 0 else "🔴"
        lines.append(
            f"{arrow} {p.symbol.upper():<8} ${p.price:>13,.2f} {change:>11} {mcap:>17}"
        )

    lines.append(sep)
    return "\n".join(lines)


def _print_prices(prices: list[PriceData]) -> None:
    """Clear line and print updated price table."""
    print(f"\n{_format_price_table(prices)}\n", flush=True)


def parse_alert_arg(value: str) -> tuple[str, float]:
    """Parse a 'token:threshold' alert argument.

    Args:
        value: String in the form 'btc:70000'.

    Returns:
        Tuple of (token, threshold).

    Raises:
        argparse.ArgumentTypeError: On invalid format.
    """
    try:
        token, threshold = value.split(":", 1)
        return token.strip().lower(), float(threshold)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Invalid alert format '{value}'. Expected token:threshold (e.g. btc:70000)"
        )


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the CLI.

    Returns:
        Configured ArgumentParser.
    """
    parser = argparse.ArgumentParser(
        prog="sentinel",
        description="🔔 Crypto Sentinel — Real-time crypto price monitor & alert system",
    )
    sub = parser.add_subparsers(dest="command")

    # watch command
    watch = sub.add_parser("watch", help="Monitor token prices in real-time")
    watch.add_argument("tokens", nargs="+", help="Tokens to watch (e.g. btc eth sol)")
    watch.add_argument(
        "--alert-above",
        action="append",
        default=[],
        type=parse_alert_arg,
        metavar="TOKEN:PRICE",
        help="Alert when token price goes above threshold",
    )
    watch.add_argument(
        "--alert-below",
        action="append",
        default=[],
        type=parse_alert_arg,
        metavar="TOKEN:PRICE",
        help="Alert when token price drops below threshold",
    )
    watch.add_argument(
        "--interval",
        type=float,
        default=30.0,
        help="Poll interval in seconds (default: 30)",
    )
    watch.add_argument(
        "--currency",
        default="usd",
        help="Quote currency (default: usd)",
    )
    watch.add_argument(
        "--webhook",
        default=None,
        help="Webhook URL for alert delivery",
    )
    watch.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )

    # price command (one-shot)
    price = sub.add_parser("price", help="Get current price for tokens")
    price.add_argument("tokens", nargs="+", help="Tokens to check (e.g. btc eth)")
    price.add_argument("--currency", default="usd", help="Quote currency")

    return parser


async def cmd_watch(args: argparse.Namespace) -> None:
    """Execute the 'watch' command.

    Args:
        args: Parsed CLI arguments.
    """
    config = SentinelConfig(
        tokens=[t.lower() for t in args.tokens],
        vs_currency=args.currency,
        poll_interval=args.interval,
    )

    # Build alert rules
    channels = [AlertChannel.CONSOLE]
    handlers: dict[AlertChannel, object] = {
        AlertChannel.CONSOLE: ConsoleAlertHandler(),
    }

    if args.webhook:
        channels.append(AlertChannel.WEBHOOK)
        handlers[AlertChannel.WEBHOOK] = WebhookAlertHandler(
            WebhookConfig(url=args.webhook)
        )

    for token, threshold in args.alert_above:
        config.add_alert(token, AlertType.ABOVE, threshold, channels)

    for token, threshold in args.alert_below:
        config.add_alert(token, AlertType.BELOW, threshold, channels)

    dispatcher = AlertDispatcher(handlers=handlers)  # type: ignore[arg-type]
    monitor = PriceMonitor(
        config=config,
        dispatcher=dispatcher,
        on_update=_print_prices,
    )

    print("🔔 Crypto Sentinel — watching", ", ".join(t.upper() for t in config.tokens))
    print(f"   Polling every {config.poll_interval}s | Currency: {config.vs_currency.upper()}")
    if config.alert_rules:
        print(f"   {len(config.alert_rules)} alert rule(s) active")
    print()

    try:
        await monitor.run()
    except KeyboardInterrupt:
        monitor.stop()
        print("\n👋 Sentinel stopped.")


async def cmd_price(args: argparse.Namespace) -> None:
    """Execute the 'price' command (one-shot fetch).

    Args:
        args: Parsed CLI arguments.
    """
    from .providers import CoinGeckoProvider

    provider = CoinGeckoProvider()
    try:
        prices = await provider.get_prices(args.tokens, args.currency)
        print(_format_price_table(prices))
    finally:
        await provider.close()


def main(argv: list[str] | None = None) -> None:
    """Entry point for the CLI.

    Args:
        argv: Command-line arguments (defaults to sys.argv).
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    if getattr(args, "verbose", False):
        logging.basicConfig(level=logging.DEBUG)
    else:
        logging.basicConfig(level=logging.WARNING)

    if args.command == "watch":
        asyncio.run(cmd_watch(args))
    elif args.command == "price":
        asyncio.run(cmd_price(args))


if __name__ == "__main__":
    main()
