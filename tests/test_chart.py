"""Tests for the 15m strategy chart renderer (synthetic candles only)."""

import math

import pytest

from app import chart
from app.market import Candle


def make_candles(n: int = 80) -> list[Candle]:
    candles = []
    for i in range(n):
        close = 100 + math.sin(i / 4) * 3 + i * 0.05
        candles.append(
            Candle(
                open_time=i * 900_000,
                open=close - 0.4,
                high=close + 0.8,
                low=close - 0.8,
                close=close,
                volume=1.0,
            )
        )
    return candles


def test_render_strategy_chart_returns_png_bytes():
    png = chart.render_strategy_chart(
        "BTCUSDT", make_candles(), ceiling=108.0, floor=94.0,
        decision="بای به سمت سقف",
    )
    assert png[:8] == b"\x89PNG\r\n\x1a\n"  # PNG magic bytes
    assert len(png) > 10_000  # non-trivial image


def test_render_strategy_chart_small_prices_and_few_candles():
    candles = [
        Candle(i * 900_000, 0.001 + i * 0.00001, 0.0011, 0.0009,
               0.00105 + i * 0.00001, 1.0)
        for i in range(30)
    ]
    png = chart.render_strategy_chart(
        "SHIBUSDT", candles, ceiling=0.0012, floor=0.0008, decision="صبر"
    )
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_render_strategy_chart_rejects_empty_candles():
    with pytest.raises(ValueError):
        chart.render_strategy_chart("BTCUSDT", [], 110.0, 90.0, "صبر")
