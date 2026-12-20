"""Tests for the backtest engine using synthetic candle series."""

from __future__ import annotations

from app import backtest
from app.market import Candle


def make_candles(closes: list[float]) -> list[Candle]:
    return [
        Candle(open_time=i, open=c, high=c * 1.001, low=c * 0.999, close=c, volume=1.0)
        for i, c in enumerate(closes)
    ]


def up_then_down() -> list[Candle]:
    closes = [100.0]
    for _ in range(200):  # steady uptrend
        closes.append(closes[-1] * 1.01)
    for _ in range(200):  # steady downtrend
        closes.append(closes[-1] * 0.99)
    return make_candles(closes)


def test_uptrend_generates_profitable_trade():
    result = backtest.run_backtest(up_then_down())
    assert result.trade_count >= 1
    first = result.trades[0]
    assert first.entry_price < first.exit_price
    assert first.return_pct > 0
    assert result.win_rate_pct > 0
    assert result.max_drawdown_pct >= 0


def test_flat_market_makes_no_trades():
    candles = make_candles([100.0] * 300)
    result = backtest.run_backtest(candles)
    assert result.trade_count == 0
    assert result.total_return_pct == 0.0
    assert result.win_rate_pct == 0.0


def test_downtrend_only_stays_out():
    closes = [100.0]
    for _ in range(300):
        closes.append(closes[-1] * 0.99)
    result = backtest.run_backtest(make_candles(closes))
    assert result.trade_count == 0
    assert result.total_return_pct == 0.0


def test_fees_reduce_return():
    candles = up_then_down()
    free = backtest.run_backtest(candles, fee_pct=0.0)
    costly = backtest.run_backtest(candles, fee_pct=1.0)
    assert costly.total_return_pct < free.total_return_pct
    assert costly.trades[0].return_pct < free.trades[0].return_pct


def test_no_lookahead_score_uses_only_past():
    candles = up_then_down()
    for index in (70, 120, 250, 350):
        assert backtest.score_at(candles, index) == backtest.score_at(
            candles[: index + 1], index
        )


def test_no_lookahead_future_crash_does_not_change_past_trades():
    candles = up_then_down()
    base = backtest.run_backtest(candles)
    crashed = candles + make_candles([candles[-1].close * 0.5] * 50)
    extended = backtest.run_backtest(crashed)
    # Trades closed before the appended crash must be identical.
    base_closed = [t for t in base.trades if not t.forced_exit]
    extended_closed = [t for t in extended.trades if not t.forced_exit]
    assert extended_closed[: len(base_closed)] == base_closed


def test_report_contains_disclaimer_and_stats():
    result = backtest.run_backtest(up_then_down())
    report = backtest.format_report("BTCUSDT", "4h", result)
    assert "BTCUSDT" in report
    assert "عملکرد گذشته" in report  # past-performance disclaimer
    assert "کارمزد" in report
    assert "نرخ برد" in report


def test_report_without_trades_still_has_disclaimer():
    result = backtest.run_backtest(make_candles([100.0] * 200))
    report = backtest.format_report("ETHUSDT", "1d", result)
    assert "هیچ معامله‌ای" in report
    assert "عملکرد گذشته" in report
