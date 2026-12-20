"""Backtest the trend-bias scoring rule on historical candles.

Educational only: past performance does not guarantee future results.
The simulation is long-only, enters when the single-timeframe score turns
bullish and exits when it stops being bullish. Fees are modelled as a
configurable percentage per side; slippage is ignored.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import market, signals
from .market import Candle

# Single-timeframe score ranges -3..+3; >=2 is the bullish threshold here
# (the live /signal analysis sums two timeframes and uses >=3 of 6).
BULLISH_THRESHOLD = 2
WARMUP_BARS = 60  # EMA50/MACD need history before the first signal
DEFAULT_FEE_PCT = 0.1  # percent per side
SUPPORTED_TIMEFRAMES = ("1h", "4h", "1d")

BACKTEST_DISCLAIMER = (
    "⚠️ بک‌تست صرفاً آموزشی است؛ عملکرد گذشته هیچ تضمینی برای آینده نیست. "
    "لغزش قیمت (اسلیپیج) در این شبیه‌سازی لحاظ نشده و نتیجه‌ی واقعی می‌تواند متفاوت باشد."
)


@dataclass
class Trade:
    entry_index: int
    exit_index: int
    entry_price: float
    exit_price: float
    return_pct: float  # net of fees
    forced_exit: bool = False  # still open at the end of the data


@dataclass
class BacktestResult:
    trades: list[Trade] = field(default_factory=list)
    total_return_pct: float = 0.0
    win_rate_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    bars: int = 0
    fee_pct: float = DEFAULT_FEE_PCT

    @property
    def trade_count(self) -> int:
        return len(self.trades)


def score_at(candles: list[Candle], index: int) -> int:
    """Single-timeframe bias score using only candles up to ``index`` (no lookahead)."""
    reasons: list[str] = []
    return signals._timeframe_score(candles[: index + 1], "", reasons)


def run_backtest(
    candles: list[Candle],
    fee_pct: float = DEFAULT_FEE_PCT,
    threshold: int = BULLISH_THRESHOLD,
    warmup: int = WARMUP_BARS,
) -> BacktestResult:
    """Replay the scoring rule bar by bar; long-only, close-price execution."""
    fee = fee_pct / 100.0
    trades: list[Trade] = []
    equity = 1.0
    peak = 1.0
    max_drawdown = 0.0
    entry_index: int | None = None
    entry_price = 0.0
    prev_close: float | None = None

    for i in range(warmup, len(candles)):
        close = candles[i].close
        # Mark to market while holding, for the drawdown calculation.
        if entry_index is not None and prev_close:
            equity *= close / prev_close
            peak = max(peak, equity)
            max_drawdown = max(max_drawdown, (peak - equity) / peak)
        score = score_at(candles, i)
        if entry_index is None and score >= threshold:
            entry_index, entry_price = i, close
            equity *= 1 - fee
        elif entry_index is not None and score < threshold:
            ret = close * (1 - fee) / (entry_price * (1 + fee)) - 1
            trades.append(Trade(entry_index, i, entry_price, close, ret * 100))
            equity *= 1 - fee
            entry_index = None
        prev_close = close

    if entry_index is not None and candles:
        close = candles[-1].close
        ret = close * (1 - fee) / (entry_price * (1 + fee)) - 1
        trades.append(
            Trade(entry_index, len(candles) - 1, entry_price, close, ret * 100, True)
        )
        equity *= 1 - fee

    wins = sum(1 for t in trades if t.return_pct > 0)
    return BacktestResult(
        trades=trades,
        total_return_pct=(equity - 1) * 100,
        win_rate_pct=(wins / len(trades) * 100) if trades else 0.0,
        max_drawdown_pct=max_drawdown * 100,
        bars=len(candles),
        fee_pct=fee_pct,
    )


def fetch_and_run(symbol: str, timeframe: str = "4h") -> tuple[str, BacktestResult]:
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise market.MarketError(
            "تایم‌فریم معتبر نیست؛ یکی از 1h، 4h یا 1d را وارد کنید."
        )
    candles = market.get_klines(symbol, timeframe, limit=1000)
    return market.normalize_symbol(symbol), run_backtest(candles)


_TIMEFRAME_FA = {"1h": "۱ ساعته", "4h": "۴ ساعته", "1d": "روزانه"}


def format_report(symbol: str, timeframe: str, result: BacktestResult) -> str:
    lines = [
        f"🧪 بک‌تست {symbol} — تایم‌فریم {_TIMEFRAME_FA.get(timeframe, timeframe)}",
        f"بر اساس {result.bars} کندل اخیر؛ ورود هنگام صعودی‌شدن سوگیری و خروج هنگام خنثی/نزولی‌شدن آن.",
        f"کارمزد فرضی: {result.fee_pct:.2f}٪ در هر طرف معامله.",
        "",
    ]
    if not result.trades:
        lines.append("در این بازه هیچ معامله‌ای طبق این قاعده شکل نگرفت.")
    else:
        lines += [
            f"تعداد معامله: {result.trade_count}",
            f"نرخ برد: {result.win_rate_pct:.1f}٪",
            f"بازده کل (ترکیبی، پس از کارمزد): {result.total_return_pct:+.2f}٪",
            f"بیشینه‌ی افت سرمایه (دراوداون): {result.max_drawdown_pct:.2f}٪",
            "",
            "آخرین معامله‌ها:",
        ]
        for trade in result.trades[-5:]:
            icon = "🟢" if trade.return_pct > 0 else "🔴"
            note = " (بسته‌شده در پایان داده)" if trade.forced_exit else ""
            lines.append(
                f"{icon} ورود {trade.entry_price:,.4f} ← خروج {trade.exit_price:,.4f} "
                f"دلار | بازده {trade.return_pct:+.2f}٪{note}"
            )
    lines += ["", BACKTEST_DISCLAIMER, signals.DISCLAIMER]
    return "\n".join(lines)
