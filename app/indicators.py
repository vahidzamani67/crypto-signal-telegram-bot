"""Technical indicators implemented in pure Python (no pandas/numpy)."""

from __future__ import annotations


def ema_series(values: list[float], period: int) -> list[float]:
    """Exponential moving average series, seeded with the SMA of the first period."""
    if period <= 0:
        raise ValueError("period must be positive")
    if len(values) < period:
        raise ValueError(f"need at least {period} values, got {len(values)}")
    k = 2.0 / (period + 1)
    seed = sum(values[:period]) / period
    out = [seed]
    for value in values[period:]:
        out.append(value * k + out[-1] * (1 - k))
    return out


def ema(values: list[float], period: int) -> float:
    """Latest EMA value."""
    return ema_series(values, period)[-1]


def rsi(values: list[float], period: int = 14) -> float:
    """Relative Strength Index (Wilder smoothing). Returns 0-100."""
    if len(values) < period + 1:
        raise ValueError(f"need at least {period + 1} values, got {len(values)}")
    gains, losses = [], []
    for prev, cur in zip(values, values[1:]):
        diff = cur - prev
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for gain, loss in zip(gains[period:], losses[period:]):
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def macd(
    values: list[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> dict[str, float]:
    """MACD line, signal line and histogram (latest values)."""
    if len(values) < slow + signal:
        raise ValueError(f"need at least {slow + signal} values, got {len(values)}")
    fast_ema = ema_series(values, fast)
    slow_ema = ema_series(values, slow)
    # Align: fast_ema starts at index fast-1, slow_ema at slow-1.
    offset = slow - fast
    macd_line = [f - s for f, s in zip(fast_ema[offset:], slow_ema)]
    signal_line = ema_series(macd_line, signal)
    macd_value = macd_line[-1]
    signal_value = signal_line[-1]
    return {
        "macd": macd_value,
        "signal": signal_value,
        "histogram": macd_value - signal_value,
    }


def swing_high_low(
    highs: list[float], lows: list[float], lookback: int = 50
) -> tuple[float, float]:
    """Recent swing high (resistance) and swing low (support)."""
    if not highs or not lows:
        raise ValueError("highs/lows must not be empty")
    return max(highs[-lookback:]), min(lows[-lookback:])
