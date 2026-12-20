import math

import pytest

from app import indicators


def test_ema_constant_series():
    assert indicators.ema([10.0] * 30, 20) == pytest.approx(10.0)


def test_ema_rising_series_between_last_and_mean():
    values = [float(i) for i in range(1, 101)]
    result = indicators.ema(values, 20)
    assert values[-1] > result > sum(values) / len(values)


def test_ema_reacts_faster_with_shorter_period():
    values = [10.0] * 50 + [20.0] * 5
    assert indicators.ema(values, 5) > indicators.ema(values, 20)


def test_ema_requires_enough_data():
    with pytest.raises(ValueError):
        indicators.ema([1.0, 2.0], 20)


def test_rsi_all_gains_is_100():
    assert indicators.rsi([float(i) for i in range(1, 40)], 14) == 100.0


def test_rsi_all_losses_is_0():
    assert indicators.rsi([float(i) for i in range(40, 1, -1)], 14) == pytest.approx(0.0)


def test_rsi_flat_series_is_50():
    assert indicators.rsi([5.0] * 40, 14) == 50.0


def test_rsi_oscillating_series_in_range():
    values = [100 + 10 * math.sin(i / 3) for i in range(80)]
    assert 0 <= indicators.rsi(values, 14) <= 100


def test_macd_positive_in_uptrend():
    values = [100 + i * 0.8 + math.sin(i / 4) for i in range(120)]
    result = indicators.macd(values)
    assert result["macd"] > 0
    assert result["histogram"] == pytest.approx(result["macd"] - result["signal"])


def test_macd_negative_in_downtrend():
    values = [200 - i * 0.8 + math.sin(i / 4) for i in range(120)]
    assert indicators.macd(values)["macd"] < 0


def test_macd_flat_series_is_zero():
    result = indicators.macd([42.0] * 80)
    assert result["macd"] == pytest.approx(0.0)
    assert result["histogram"] == pytest.approx(0.0)


def test_swing_high_low_lookback():
    highs = [1.0, 9.0, 3.0, 4.0]
    lows = [0.5, 2.0, 0.1, 1.0]
    assert indicators.swing_high_low(highs, lows, lookback=2) == (4.0, 0.1)
