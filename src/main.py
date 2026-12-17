import asyncio
import logging
from datetime import datetime, timezone

import aiohttp

from .config import (
    BB_LEN,
    BB_STD,
    INTERVAL,
    MIN_QUOTE_VOLUME_USDT,
    RSI_LEN,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    TOP_N,
)
from .gate_client import GateClient, is_tradeable
from .notifier import format_message, send_telegram
from .strategy import analyze, closed_candles


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOGGER = logging.getLogger(__name__)


async def scan_pair(client: GateClient, pair: str):
    try:
        rows = await client.candlesticks(pair, INTERVAL, 100)
        frame = closed_candles(rows)
        result = analyze(frame, BB_LEN, BB_STD, RSI_LEN)
        if result:
            result["pair"] = pair
            return result
    except Exception as exc:
        LOGGER.warning("Failed to scan %s: %s", pair, exc)
    return None


async def run():
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        raise RuntimeError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required")

    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        client = GateClient(session)
        tickers = await client.spot_tickers()
        pairs = [
            ticker["currency_pair"]
            for ticker in tickers
            if is_tradeable(ticker.get("currency_pair", ""))
            and float(ticker.get("quote_volume", 0) or 0) >= MIN_QUOTE_VOLUME_USDT
        ]
        LOGGER.info("Scanning %d liquid USDT pairs", len(pairs))
        results = await asyncio.gather(*(scan_pair(client, pair) for pair in pairs))
        candidates = [result for result in results if result]

        longs = sorted(
            (item for item in candidates if item["side"] == "long"),
            key=lambda item: item["score"],
            reverse=True,
        )[:TOP_N]
        shorts = sorted(
            (item for item in candidates if item["side"] == "short"),
            key=lambda item: item["score"],
            reverse=True,
        )[:TOP_N]

        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        message = format_message(longs, shorts, INTERVAL.upper(), timestamp)
        await send_telegram(session, TELEGRAM_CHAT_ID, message)
        LOGGER.info("Sent %d long and %d short candidates", len(longs), len(shorts))


def main():
    asyncio.run(run())


if __name__ == "__main__":
    main()
