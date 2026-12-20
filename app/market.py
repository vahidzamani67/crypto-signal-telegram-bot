"""Binance public market data client (no API key required)."""

from __future__ import annotations

import json
import time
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


# --- Symbol search (Binance exchangeInfo, cached) ---------------------------

@dataclass
class SymbolInfo:
    symbol: str  # e.g. BTCUSDT
    base_asset: str  # e.g. BTC


_SYMBOL_CACHE_TTL = 3600.0  # seconds
_symbol_cache: list[SymbolInfo] | None = None
_symbol_cache_at: float = 0.0


def _fetch_exchange_info() -> object:
    """Raw exchangeInfo payload (separated so tests can monkeypatch it)."""
    return _get("/exchangeInfo", {})


def parse_usdt_symbols(payload: object) -> list[SymbolInfo]:
    """Extract tradable USDT spot pairs from an exchangeInfo payload."""
    symbols: list[SymbolInfo] = []
    try:
        entries = payload["symbols"]  # type: ignore[index]
        for entry in entries:
            if (
                entry.get("status") == "TRADING"
                and entry.get("quoteAsset") == "USDT"
                and entry.get("isSpotTradingAllowed", True)
            ):
                symbols.append(
                    SymbolInfo(symbol=entry["symbol"], base_asset=entry["baseAsset"])
                )
    except (KeyError, TypeError, AttributeError) as exc:
        raise MarketError("فهرست ارزهای بایننس قابل خواندن نبود.") from exc
    return symbols


def list_usdt_symbols() -> list[SymbolInfo]:
    """All tradable USDT spot pairs, cached in memory for an hour."""
    global _symbol_cache, _symbol_cache_at
    now = time.monotonic()
    if _symbol_cache is not None and now - _symbol_cache_at < _SYMBOL_CACHE_TTL:
        return _symbol_cache
    symbols = parse_usdt_symbols(_fetch_exchange_info())
    _symbol_cache = symbols
    _symbol_cache_at = now
    return symbols


def _clean_query(query: str) -> str:
    cleaned = query.strip().upper().replace("/", "").replace("-", "").replace(" ", "")
    if cleaned.endswith("USDT") and len(cleaned) > 4:
        cleaned = cleaned[: -len("USDT")]
    return cleaned


def rank_symbols(
    symbols: list[SymbolInfo], query: str, limit: int = 15
) -> list[SymbolInfo]:
    """Substring match on base asset; exact, then prefix, then shortest first."""
    cleaned = _clean_query(query)
    if not cleaned:
        return []
    matches = [s for s in symbols if cleaned in s.base_asset.upper()]

    def rank(info: SymbolInfo) -> tuple[int, int, str]:
        base = info.base_asset.upper()
        if base == cleaned:
            tier = 0
        elif base.startswith(cleaned):
            tier = 1
        else:
            tier = 2
        return (tier, len(base), base)

    return sorted(matches, key=rank)[:limit]


def search_symbols(query: str, limit: int = 15) -> list[SymbolInfo]:
    """Search tradable USDT pairs by coin name fragment, e.g. 'sol' or 'pepe'."""
    return rank_symbols(list_usdt_symbols(), query, limit)


def find_exact(symbols: list[SymbolInfo], raw: str) -> SymbolInfo | None:
    """Exact tradable-pair lookup for user input like 'btc' or 'BTCUSDT'."""
    try:
        normalized = normalize_symbol(raw)
    except MarketError:
        return None
    for info in symbols:
        if info.symbol == normalized:
            return info
    return None


def symbol_exists(raw: str) -> bool:
    """True when the coin has a tradable USDT spot pair on Binance."""
    return find_exact(list_usdt_symbols(), raw) is not None
