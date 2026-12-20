"""Tests for coin search, add-validation and scan summary formatting."""

from __future__ import annotations

import pytest

from app import market, strategy
from app.market import SymbolInfo
from app.strategy import BUY, SELL, WAIT, StrategyDecision

FAKE_EXCHANGE_INFO = {
    "symbols": [
        {"symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT",
         "status": "TRADING", "isSpotTradingAllowed": True},
        {"symbol": "ETHUSDT", "baseAsset": "ETH", "quoteAsset": "USDT",
         "status": "TRADING", "isSpotTradingAllowed": True},
        {"symbol": "SOLUSDT", "baseAsset": "SOL", "quoteAsset": "USDT",
         "status": "TRADING", "isSpotTradingAllowed": True},
        {"symbol": "SOLVUSDT", "baseAsset": "SOLV", "quoteAsset": "USDT",
         "status": "TRADING", "isSpotTradingAllowed": True},
        {"symbol": "WIFUSDT", "baseAsset": "WIF", "quoteAsset": "USDT",
         "status": "TRADING", "isSpotTradingAllowed": True},
        {"symbol": "PEPEUSDT", "baseAsset": "PEPE", "quoteAsset": "USDT",
         "status": "TRADING", "isSpotTradingAllowed": True},
        # Must be filtered out: not USDT quote.
        {"symbol": "ETHBTC", "baseAsset": "ETH", "quoteAsset": "BTC",
         "status": "TRADING", "isSpotTradingAllowed": True},
        # Must be filtered out: not trading.
        {"symbol": "OLDUSDT", "baseAsset": "OLD", "quoteAsset": "USDT",
         "status": "BREAK", "isSpotTradingAllowed": True},
        # Must be filtered out: spot not allowed.
        {"symbol": "MGNUSDT", "baseAsset": "MGN", "quoteAsset": "USDT",
         "status": "TRADING", "isSpotTradingAllowed": False},
    ]
}


@pytest.fixture(autouse=True)
def fake_exchange_info(monkeypatch):
    market._symbol_cache = None
    market._symbol_cache_at = 0.0
    calls = {"count": 0}

    def fake_fetch():
        calls["count"] += 1
        return FAKE_EXCHANGE_INFO

    monkeypatch.setattr(market, "_fetch_exchange_info", fake_fetch)
    yield calls
    market._symbol_cache = None
    market._symbol_cache_at = 0.0


def test_parse_filters_to_tradable_usdt_spot():
    symbols = market.list_usdt_symbols()
    names = {s.symbol for s in symbols}
    assert names == {"BTCUSDT", "ETHUSDT", "SOLUSDT", "SOLVUSDT", "WIFUSDT", "PEPEUSDT"}


def test_symbol_list_is_cached(fake_exchange_info):
    market.list_usdt_symbols()
    market.list_usdt_symbols()
    market.search_symbols("sol")
    assert fake_exchange_info["count"] == 1


def test_search_exact_match_ranks_first():
    results = market.search_symbols("sol")
    assert [r.base_asset for r in results] == ["SOL", "SOLV"]


def test_search_substring_and_case_insensitive():
    assert [r.base_asset for r in market.search_symbols("PEP")] == ["PEPE"]
    assert [r.base_asset for r in market.search_symbols("et")] == ["ETH"]


def test_search_accepts_full_pair_and_no_match():
    assert [r.base_asset for r in market.search_symbols("btcusdt")] == ["BTC"]
    assert market.search_symbols("zzzz") == []
    assert market.search_symbols("") == []


def test_search_limit():
    many = [SymbolInfo(symbol=f"A{i}USDT", base_asset=f"A{i}") for i in range(30)]
    assert len(market.rank_symbols(many, "a", limit=15)) == 15


def test_add_validation_find_exact():
    symbols = market.list_usdt_symbols()
    assert market.find_exact(symbols, "btc").symbol == "BTCUSDT"
    assert market.find_exact(symbols, "SOLUSDT").base_asset == "SOL"
    assert market.find_exact(symbols, "nope") is None
    assert market.symbol_exists("pepe") is True
    assert market.symbol_exists("old") is False  # not TRADING


def _decision(symbol: str, action: str, price: float, pct: float,
              target: float | None = None) -> StrategyDecision:
    return StrategyDecision(
        symbol=symbol, price=price, floor=price * 0.9, ceiling=price * 1.1,
        position_pct=pct, direction_1h="رنج", movement_15m="خنثی",
        action=action, target=target,
    )


def test_format_scan_sorts_buy_sell_before_wait():
    decisions = [
        _decision("SOLUSDT", WAIT, 60.0, 76.0),
        _decision("BTCUSDT", SELL, 46134.0, 24.0, target=45712.0),
        _decision("ETHUSDT", BUY, 1530.0, 40.0, target=1590.0),
    ]
    text = strategy.format_scan(decisions, errors=["XYZUSDT: خطا"])
    lines = text.splitlines()
    body = [line for line in lines if line and line[0] in "🟢🔴🟡⚪"]
    assert body[0].startswith("🟢 ETH")
    assert body[1].startswith("🔴 BTC")
    assert body[2].startswith("🟡 SOL")
    assert body[3].startswith("⚪ XYZUSDT")
    assert "هدف 45,712 دلار" in text
    assert "موقعیت در رنج 24٪" in text
    # Wait line carries no target.
    assert "هدف" not in body[2]
    assert "/strategy BTC" in text
