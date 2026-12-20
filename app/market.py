"""Binance public market data client (no API key required)."""

from __future__ import annotations

import json
from dataclasses import dataclass

import requests

BASE_URLS = [
    "https://api.binance.com/api/v3",
    # Public market-data mirror; works from regions where api.binance.com
    # returns HTTP 451.
    "https://data-api.binance.vision/api/v3",
]
TIMEOUT = 10


class MarketError(Exception):
    """Raised when market data cannot be fetched or parsed."""


@dataclass
class Candle:
    open_time: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class Ticker:
    symbol: str
    price: float
    change_24h_pct: float
    high_24h: float
    low_24h: float


def normalize_symbol(raw: str) -> str:
    """BTC -> BTCUSDT, btc/usdt -> BTCUSDT, BTCUSDT stays BTCUSDT."""
    symbol = raw.strip().upper().replace("/", "").replace("-", "")
    if not symbol:
        raise MarketError("نماد خالی است.")
    if not symbol.endswith("USDT"):
        symbol += "USDT"
    return symbol


def _get(path: str, params: dict) -> object:
    last_exc: Exception | None = None
    for base_url in BASE_URLS:
        try:
            response = requests.get(f"{base_url}{path}", params=params, timeout=TIMEOUT)
            response.raise_for_status()
            return response.json()
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 400:
                raise MarketError("این نماد در بایننس پیدا نشد.") from exc
            last_exc = exc
        except requests.RequestException as exc:
            last_exc = exc
    raise MarketError("اتصال به بایننس برقرار نشد.") from last_exc


def get_ticker(raw_symbol: str) -> Ticker:
    symbol = normalize_symbol(raw_symbol)
    data = _get("/ticker/24hr", {"symbol": symbol})
    try:
        return Ticker(
            symbol=symbol,
            price=float(data["lastPrice"]),
            change_24h_pct=float(data["priceChangePercent"]),
            high_24h=float(data["highPrice"]),
            low_24h=float(data["lowPrice"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise MarketError("پاسخ بایننس قابل خواندن نبود.") from exc


def get_klines(raw_symbol: str, interval: str = "1h", limit: int = 200) -> list[Candle]:
    symbol = normalize_symbol(raw_symbol)
    data = _get("/klines", {"symbol": symbol, "interval": interval, "limit": limit})
    candles: list[Candle] = []
    try:
        for row in data:  # type: ignore[union-attr]
            candles.append(
                Candle(
                    open_time=int(row[0]),
                    open=float(row[1]),
                    high=float(row[2]),
                    low=float(row[3]),
                    close=float(row[4]),
                    volume=float(row[5]),
                )
            )
    except (TypeError, ValueError, IndexError) as exc:
        raise MarketError("داده‌ی کندل‌ها قابل خواندن نبود.") from exc
    if len(candles) < 60:
        raise MarketError("داده‌ی کافی برای تحلیل این نماد وجود ندارد.")
    return candles


def get_prices(raw_symbols: list[str]) -> dict[str, float]:
    """Batch latest prices for several symbols in one Binance call."""
    symbols = sorted({normalize_symbol(s) for s in raw_symbols})
    if not symbols:
        return {}
    data = _get("/ticker/price", {"symbols": json.dumps(symbols)})
    prices: dict[str, float] = {}
    try:
        for row in data:  # type: ignore[union-attr]
            prices[row["symbol"]] = float(row["price"])
    except (KeyError, TypeError, ValueError) as exc:
        raise MarketError("پاسخ بایننس قابل خواندن نبود.") from exc
    return prices
