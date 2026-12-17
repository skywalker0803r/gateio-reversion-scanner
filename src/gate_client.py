import asyncio
import logging
import random

import aiohttp

from .config import BASE_URL


LOGGER = logging.getLogger(__name__)
STABLECOINS = {"USDC_USDT", "FDUSD_USDT", "DAI_USDT", "TUSD_USDT", "USDE_USDT"}


def is_tradeable(pair: str) -> bool:
    if not pair.endswith("_USDT") or pair in STABLECOINS:
        return False
    upper = pair.upper()
    return not any(token in upper for token in ("3L", "3S", "5L", "5S"))


class GateClient:
    def __init__(self, session: aiohttp.ClientSession, semaphore_limit: int = 15):
        self.session = session
        self.semaphore = asyncio.Semaphore(semaphore_limit)

    async def _get(self, path: str, params: dict | None = None):
        for attempt in range(4):
            try:
                async with self.semaphore:
                    async with self.session.get(f"{BASE_URL}{path}", params=params) as response:
                        if response.status in (429, 500, 502, 503, 504):
                            if attempt == 3:
                                response.raise_for_status()
                            delay = (2 ** attempt) + random.uniform(0, 0.5)
                            LOGGER.warning("%s returned %s; retrying in %.2fs", path, response.status, delay)
                            await asyncio.sleep(delay)
                            continue
                        response.raise_for_status()
                        return await response.json()
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                if attempt == 3:
                    raise
                delay = (2 ** attempt) + random.uniform(0, 0.5)
                LOGGER.warning("%s failed (%s); retrying in %.2fs", path, exc, delay)
                await asyncio.sleep(delay)
        raise RuntimeError(f"request failed: {path}")

    async def spot_tickers(self):
        return await self._get("/spot/tickers")

    async def candlesticks(self, pair: str, interval: str, limit: int = 100):
        return await self._get(
            "/spot/candlesticks",
            {"currency_pair": pair, "interval": interval, "limit": limit},
        )
