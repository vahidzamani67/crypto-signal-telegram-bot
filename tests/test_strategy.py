"""Tests for the daily-range / 1h-direction / 15m-entry strategy."""

import math

import pytest

from app import strategy
from app.market import Candle


def make_candles(closes: list[float]) -> list[Candle]:
    return [
        Candle(
            open_time=i * 60_000,
            open=close,
            high=close * 1.001,
            low=close * 0.999,
            close=close,
            volume=1.0,
        )
        for i, close in enumerate(closes)
    ]


def rising(n: int = 120, start: float = 100.0, step: float = 0.5) -> list[Candle]:
    return make_candles([start + step * i for i in range(n)])


def falling(n: int = 120, start: float = 160.0, step: float = 0.5) -> list[Candle]:
    return make_candles([start - step * i for i in range(n)])


def ranging(n: int = 120) -> list[Candle]:
    return make_candles([100 + math.sin(i / 3) for i in range(n)])


# --- 1h direction classification -------------------------------------------

def test_classify_1h_bullish():
    result = strategy.classify_1h(rising())
    assert result.direction == strategy.BULLISH
    assert result.score >= 3


def test_classify_1h_bearish():
    result = strategy.classify_1h(falling())
    assert result.direction == strategy.BEARISH
    assert result.score <= -3


def test_classify_1h_range():
    result = strategy.classify_1h(ranging())
    assert result.direction == strategy.RANGE


# --- 15m movement -----------------------------------------------------------

def test_movement_15m_toward_ceiling():
    result = strategy.movement_15m(rising(60, 100.0, 0.3))
    assert result.movement == strategy.TOWARD_CEILING


def test_movement_15m_toward_floor():
    result = strategy.movement_15m(falling(60, 130.0, 0.3))
    assert result.movement == strategy.TOWARD_FLOOR


def test_movement_15m_neutral_when_flat():
    result = strategy.movement_15m(make_candles([100.0] * 60))
    assert result.movement == strategy.NEUTRAL


# --- Decision matrix ---------------------------------------------------------
# Daily range: floor 90, ceiling 110, price mid-range at 100 unless noted.

@pytest.mark.parametrize(
    "direction,movement,expected",
    [
        # Bullish 1h: buy only with 15m toward ceiling; never sell the pullback.
        (strategy.BULLISH, strategy.TOWARD_CEILING, strategy.BUY),
        (strategy.BULLISH, strategy.TOWARD_FLOOR, strategy.WAIT),
        (strategy.BULLISH, strategy.NEUTRAL, strategy.WAIT),
        # Bearish 1h: sell only with 15m toward floor; never buy the bounce.
        (strategy.BEARISH, strategy.TOWARD_FLOOR, strategy.SELL),
        (strategy.BEARISH, strategy.TOWARD_CEILING, strategy.WAIT),
        (strategy.BEARISH, strategy.NEUTRAL, strategy.WAIT),
        # Range 1h: follow the 15m movement toward its boundary.
        (strategy.RANGE, strategy.TOWARD_CEILING, strategy.BUY),
        (strategy.RANGE, strategy.TOWARD_FLOOR, strategy.SELL),
        (strategy.RANGE, strategy.NEUTRAL, strategy.WAIT),
    ],
)
def test_decision_matrix(direction, movement, expected):
    decision = strategy.decide("BTCUSDT", 100.0, 90.0, 110.0, direction, movement)
    assert decision.action == expected
    assert decision.position_pct == pytest.approx(50.0)
    if expected == strategy.BUY:
        assert decision.target == 110.0
        assert decision.invalidation is not None and decision.invalidation < 100.0
    if expected == strategy.SELL:
        assert decision.target == 90.0
        assert decision.invalidation is not None and decision.invalidation > 100.0


def test_never_against_direction_reasons():
    pullback = strategy.decide(
        "BTCUSDT", 100.0, 90.0, 110.0, strategy.BULLISH, strategy.TOWARD_FLOOR
    )
    assert pullback.action == strategy.WAIT
    assert any("سل نمی‌زنیم" in reason for reason in pullback.reasons)

    bounce = strategy.decide(
        "BTCUSDT", 100.0, 90.0, 110.0, strategy.BEARISH, strategy.TOWARD_CEILING
    )
    assert bounce.action == strategy.WAIT
    assert any("بای نمی‌زنیم" in reason for reason in bounce.reasons)


def test_breakout_above_ceiling_waits_for_retest():
    decision = strategy.decide(
        "BTCUSDT", 115.0, 90.0, 110.0, strategy.BULLISH, strategy.TOWARD_CEILING
    )
    assert decision.action == strategy.WAIT
    assert decision.breakout is True
    assert decision.invalidation == 110.0
    assert decision.position_pct > 100


def test_breakout_below_floor_waits_for_retest():
    decision = strategy.decide(
        "BTCUSDT", 85.0, 90.0, 110.0, strategy.BEARISH, strategy.TOWARD_FLOOR
    )
    assert decision.action == strategy.WAIT
    assert decision.breakout is True
    assert decision.invalidation == 90.0
    assert decision.position_pct < 0


def test_no_room_near_ceiling_waits():
    # Price at 95% of the range: buying toward the ceiling has no room.
    decision = strategy.decide(
        "BTCUSDT", 109.0, 90.0, 110.0, strategy.BULLISH, strategy.TOWARD_CEILING
    )
    assert decision.action == strategy.WAIT


def test_no_room_near_floor_waits():
    decision = strategy.decide(
        "BTCUSDT", 91.0, 90.0, 110.0, strategy.BEARISH, strategy.TOWARD_FLOOR
    )
    assert decision.action == strategy.WAIT


def test_invalidation_uses_15m_swing():
    buy = strategy.decide(
        "BTCUSDT", 100.0, 90.0, 110.0,
        strategy.BULLISH, strategy.TOWARD_CEILING, swing_low=97.0,
    )
    assert buy.invalidation == 97.0
    sell = strategy.decide(
        "BTCUSDT", 100.0, 90.0, 110.0,
        strategy.BEARISH, strategy.TOWARD_FLOOR, swing_high=103.0,
    )
    assert sell.invalidation == 103.0


# --- Full analysis + formatting ----------------------------------------------

def test_analyze_strategy_uses_previous_daily_candle():
    daily = make_candles([100.0, 100.0, 105.0])
    daily[1] = Candle(0, 100.0, 112.0, 88.0, 100.0, 1.0)  # yesterday: 88-112
    decision, direction, movement = strategy.analyze_strategy(
        "BTCUSDT", daily, rising(), rising(60, 90.0, 0.2)
    )
    assert decision.floor == 88.0
    assert decision.ceiling == 112.0
    assert direction.direction == strategy.BULLISH
    assert movement.movement == strategy.TOWARD_CEILING
    assert decision.action == strategy.BUY
    assert decision.target == 112.0


def test_format_strategy_persian_with_disclaimer():
    decision, direction, movement = strategy.analyze_strategy(
        "BTCUSDT",
        [Candle(0, 100.0, 101.0, 99.0, 100.0, 1.0),
         Candle(1, 100.0, 112.0, 88.0, 100.0, 1.0),
         Candle(2, 100.0, 106.0, 94.0, 100.0, 1.0)],
        rising(),
        rising(60, 90.0, 0.2),
    )
    text = strategy.format_strategy(decision, direction, movement)
    lines = text.splitlines()
    # Decision is the very first thing the user sees.
    assert lines[0] == "🟢 BTCUSDT — بای به سمت سقف"
    assert "قیمت فعلی:" in text
    assert "سقف روزانه:" in text
    assert "کف روزانه:" in text
    assert "موقعیت در رنج:" in text
    assert "▓" in text and "٪" in text  # range bar
    assert "روزانه: رنج بین" in text
    assert "۱ ساعته: صعودی" in text
    assert "۱۵ دقیقه: به سمت سقف" in text
    assert "هدف:" in text
    assert "ابطال ستاپ:" in text
    assert "آموزشی است" in text  # disclaimer
    assert len(text) <= 1024  # fits a Telegram photo caption


def test_format_strategy_wait_has_no_target_or_invalidation():
    decision = strategy.decide(
        "BTCUSDT", 100.0, 90.0, 110.0,
        strategy.BULLISH, strategy.TOWARD_FLOOR,
    )
    direction = strategy.DirectionResult(strategy.BULLISH, 3, ["دلیل جهت"])
    movement = strategy.MovementResult(strategy.TOWARD_FLOOR, -3, ["دلیل حرکت"])
    text = strategy.format_strategy(decision, direction, movement)
    assert text.splitlines()[0] == "🟡 BTCUSDT — صبر"
    assert "هدف:" not in text
    assert "ابطال ستاپ:" not in text
    assert "▓▓▓▓▓░░░░░" in text  # price mid-range = 50٪


def test_format_strategy_sell_first_line_and_levels():
    decision = strategy.decide(
        "ETHUSDT", 100.0, 90.0, 110.0,
        strategy.BEARISH, strategy.TOWARD_FLOOR,
        swing_high=104.0,
    )
    direction = strategy.DirectionResult(strategy.BEARISH, -4, ["دلیل جهت"])
    movement = strategy.MovementResult(strategy.TOWARD_FLOOR, -4, ["دلیل حرکت"])
    text = strategy.format_strategy(decision, direction, movement)
    assert text.splitlines()[0] == "🔴 ETHUSDT — سل به سمت کف"
    assert "هدف: 90" in text
    assert "ابطال ستاپ: 104" in text
