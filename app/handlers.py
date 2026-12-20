"""Telegram command handlers (Persian UI)."""

from __future__ import annotations

import asyncio
import logging

from telegram import Update
from telegram.ext import ContextTypes

from . import market, signals
from .config import DEFAULT_WATCHLIST
from .market import MarketError

logger = logging.getLogger(__name__)

START_TEXT = """سلام! 👋
من ربات تحلیل بازار کریپتو هستم؛ ساختار بازار، روند و سطوح کلیدی را برایتان خلاصه می‌کنم.

دستورها:
/price BTC — قیمت لحظه‌ای و تغییر ۲۴ ساعته
/signal BTC — تحلیل روند در تایم‌فریم‌های ۱ و ۴ ساعته
/watchlist — خلاصه‌ی سوگیری ارزهای اصلی
/help — راهنما

⚠️ این ربات ابزار آموزشی است؛ سیگنال خرید/فروش یا توصیه‌ی مالی نیست و هیچ سودی تضمین نمی‌شود."""

HELP_TEXT = """راهنمای دستورها:

/price <نماد> — مثال: /price ETH
/signal <نماد> — مثال: /signal SOL
/watchlist — سوگیری BTC, ETH, BNB, SOL

تحلیل‌ها بر اساس EMA، RSI، MACD و سطوح حمایت/مقاومت در تایم‌فریم‌های ۱ و ۴ ساعته ساخته می‌شوند و صرفاً آموزشی‌اند، نه توصیه‌ی مالی."""


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(START_TEXT)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(HELP_TEXT)


def _symbol_arg(context: ContextTypes.DEFAULT_TYPE) -> str | None:
    return context.args[0] if context.args else None


async def price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    symbol = _symbol_arg(context)
    if not symbol:
        await update.message.reply_text("نماد را وارد کنید؛ مثال: /price BTC")
        return
    try:
        ticker = await asyncio.to_thread(market.get_ticker, symbol)
    except MarketError as exc:
        await update.message.reply_text(str(exc))
        return
    arrow = "📈" if ticker.change_24h_pct >= 0 else "📉"
    await update.message.reply_text(
        f"{arrow} {ticker.symbol}\n"
        f"قیمت: {ticker.price:,.4f} دلار\n"
        f"تغییر ۲۴ ساعته: {ticker.change_24h_pct:+.2f}٪\n"
        f"سقف ۲۴ ساعته: {ticker.high_24h:,.4f}\n"
        f"کف ۲۴ ساعته: {ticker.low_24h:,.4f}"
    )


def _fetch_analysis(symbol: str) -> signals.Analysis:
    candles_1h = market.get_klines(symbol, "1h", limit=200)
    candles_4h = market.get_klines(symbol, "4h", limit=200)
    return signals.analyze(market.normalize_symbol(symbol), candles_1h, candles_4h)


async def signal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    symbol = _symbol_arg(context)
    if not symbol:
        await update.message.reply_text("نماد را وارد کنید؛ مثال: /signal BTC")
        return
    await update.message.reply_text("در حال تحلیل… ⏳")
    try:
        analysis = await asyncio.to_thread(_fetch_analysis, symbol)
    except MarketError as exc:
        await update.message.reply_text(str(exc))
        return
    except Exception:  # noqa: BLE001 - keep the bot alive on unexpected errors
        logger.exception("signal failed for %s", symbol)
        await update.message.reply_text("خطای غیرمنتظره‌ای رخ داد؛ کمی بعد دوباره تلاش کنید.")
        return
    await update.message.reply_text(signals.format_analysis(analysis))


async def watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("در حال بررسی واچ‌لیست… ⏳")
    lines = ["👀 خلاصه‌ی واچ‌لیست:"]
    for symbol in DEFAULT_WATCHLIST:
        try:
            analysis = await asyncio.to_thread(_fetch_analysis, symbol)
        except MarketError as exc:
            lines.append(f"• {symbol}: {exc}")
            continue
        icon = {"صعودی": "🟢", "نزولی": "🔴", "خنثی": "🟡"}[analysis.bias]
        lines.append(
            f"{icon} {symbol}: {analysis.bias} | قیمت {analysis.price:,.2f} دلار | "
            f"RSI چهارساعته {analysis.rsi_4h:.0f}"
        )
    lines += ["", signals.DISCLAIMER]
    await update.message.reply_text("\n".join(lines))
