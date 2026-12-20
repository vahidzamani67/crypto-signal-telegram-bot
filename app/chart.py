"""15m candlestick chart rendering for the /strategy command.

Renders the last ~60 fifteen-minute candles as a dark PNG with the daily
ceiling/floor levels, EMA20 and the last price. Returns PNG bytes; writes
nothing to disk. Headless-safe (Agg backend).
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from . import indicators  # noqa: E402
from .market import Candle  # noqa: E402
from .signals import _fmt  # noqa: E402

_BG = "#0b0e14"
_GRID = "#2a2f3a"
_UP = "#26a69a"
_DOWN = "#ef5350"
_EMA = "#f5c542"
_CEILING = "#26a69a"
_FLOOR = "#ef5350"
_TEXT = "#e6e6e6"


def render_strategy_chart(
    symbol: str,
    candles: list[Candle],
    ceiling: float,
    floor: float,
    decision: str,
    limit: int = 60,
) -> bytes:
    """Render a 15m candlestick PNG and return its bytes."""
    if not candles:
        raise ValueError("no candles to chart")
    window = candles[-limit:]
    closes_all = [c.close for c in candles]
    try:
        ema_all = indicators.ema_series(closes_all, 20)
        # ema_series starts at index 19 of closes_all; align to window.
        offset = len(candles) - len(window)
        ema_window = [
            ema_all[i - 19] if i >= 19 else None
            for i in range(offset, len(candles))
        ]
    except ValueError:
        ema_window = [None] * len(window)

    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=150)
    fig.patch.set_facecolor(_BG)
    ax.set_facecolor(_BG)
    try:
        for i, candle in enumerate(window):
            color = _UP if candle.close >= candle.open else _DOWN
            ax.plot([i, i], [candle.low, candle.high], color=color, linewidth=1)
            bottom = min(candle.open, candle.close)
            height = max(abs(candle.close - candle.open), 1e-9)
            ax.bar(i, height, bottom=bottom, width=0.65, color=color)

        ema_x = [i for i, v in enumerate(ema_window) if v is not None]
        ema_y = [v for v in ema_window if v is not None]
        if ema_y:
            ax.plot(ema_x, ema_y, color=_EMA, linewidth=1.4, label="EMA20")

        x_max = len(window) - 1
        ax.axhline(ceiling, color=_CEILING, linestyle="--", linewidth=1.2)
        ax.axhline(floor, color=_FLOOR, linestyle="--", linewidth=1.2)
        ax.text(
            x_max, ceiling, f"  Ceiling {_fmt(ceiling)}",
            color=_CEILING, fontsize=9, va="bottom", ha="right",
        )
        ax.text(
            x_max, floor, f"  Floor {_fmt(floor)}",
            color=_FLOOR, fontsize=9, va="top", ha="right",
        )

        last = window[-1].close
        ax.scatter([x_max], [last], color=_TEXT, s=28, zorder=5)
        ax.annotate(
            _fmt(last), (x_max, last), textcoords="offset points",
            xytext=(-4, 10), color=_TEXT, fontsize=10, ha="right",
            fontweight="bold",
        )

        # Keep ceiling/floor visible even when price is far from them.
        lows = [c.low for c in window] + [floor]
        highs = [c.high for c in window] + [ceiling]
        span = max(highs) - min(lows) or 1.0
        ax.set_ylim(min(lows) - span * 0.06, max(highs) + span * 0.06)
        ax.set_xlim(-1, x_max + 1)

        # Persian decision text renders reversed in matplotlib; map to English.
        decision_en = {
            "بای به سمت سقف": "BUY toward ceiling",
            "سل به سمت کف": "SELL toward floor",
            "صبر": "WAIT",
        }.get(decision, decision)
        ax.set_title(
            f"{symbol} 15m — {decision_en}",
            color=_TEXT, fontsize=13, fontweight="bold", loc="left",
        )
        ax.tick_params(colors=_TEXT, labelsize=9)
        for spine in ax.spines.values():
            spine.set_color(_GRID)
        ax.grid(color=_GRID, linewidth=0.5, alpha=0.6)
        ax.set_xticks([])
        if ema_y:
            legend = ax.legend(
                loc="upper left", facecolor=_BG, edgecolor=_GRID, fontsize=9
            )
            for text in legend.get_texts():
                text.set_color(_TEXT)
        fig.tight_layout()
        buffer = io.BytesIO()
        fig.savefig(buffer, format="png", facecolor=_BG)
        return buffer.getvalue()
    finally:
        plt.close(fig)
