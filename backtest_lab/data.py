"""Market data loader for Chainlatch Backtest Lab (Kraken public OHLC)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import requests

KRAKEN_OHLC_URL = "https://api.kraken.com/0/public/OHLC"


class DataError(RuntimeError):
    pass


@dataclass(frozen=True)
class Candle:
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float


def parse_kraken_ohlc(payload: dict[str, Any], pair: str, *, min_candles: int = 30) -> list[Candle]:
    """Parse a Kraken OHLC response into clean, ascending candles."""
    if not isinstance(payload, dict) or payload.get("error"):
        raise DataError(f"Kraken API error: {payload.get('error') if isinstance(payload, dict) else 'invalid payload'}")
    result = payload.get("result") or {}
    key = pair if pair in result else next((k for k in result if k != "last"), None)
    if key is None:
        raise DataError(f"Pair {pair} not found in Kraken response")
    candles: dict[int, Candle] = {}
    for raw in result[key]:
        try:
            ts = int(raw[0])
            o, h, l, c = (float(raw[i]) for i in (1, 2, 3, 4))
            v = float(raw[6])
        except (ValueError, TypeError, IndexError):
            continue
        if ts <= 0 or min(o, h, l, c) <= 0 or h < max(o, c, l) or l > min(o, c, h):
            continue
        candles[ts] = Candle(ts, o, h, l, c, v)
    ordered = [candles[t] for t in sorted(candles)]
    if len(ordered) < min_candles:
        raise DataError(f"Not enough candles for {pair}: {len(ordered)} (need at least {min_candles})")
    return ordered


def fetch_kraken_ohlc(pair: str = "XBTUSD", interval: int = 1440, *, session: requests.Session | None = None, timeout: float = 25.0) -> list[Candle]:
    """Fetch OHLC candles from Kraken's public API. interval is in minutes (1440 = 1 day)."""
    if interval not in {1, 5, 15, 30, 60, 240, 1440, 10080, 21600}:
        raise ValueError("Unsupported Kraken interval")
    session = session or requests.Session()
    response = session.get(KRAKEN_OHLC_URL, params={"pair": pair, "interval": interval}, timeout=timeout, headers={"User-Agent": "ChainlatchBacktestLab/1.0"})
    response.raise_for_status()
    return parse_kraken_ohlc(response.json(), pair)


def fmt_date(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
