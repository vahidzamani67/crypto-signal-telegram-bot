"""Telegram command handlers (Persian UI)."""

from __future__ import annotations

import asyncio
import logging

from telegram import Update
from telegram.ext import ContextTypes

from . import chart, market, signals, storage, strategy
from .config import DATABASE_PATH, DEFAULT_WATCHLIST, REPORT_CHAT_ID
from .market import MarketError

logger = logging.getLogger(__name__)

START_TEXT = """سلام! 👋
من ربات تحلیل بازار کریپتو هستم؛ ساختار بازار، روند و سطوح کلیدی را برایتان خلاصه می‌کنم.

دستورها:
/price BTC — قیمت لحظه‌ای و تغییر ۲۴ ساعته
/signal BTC — تحلیل روند در تایم‌فریم‌های ۱ و ۴ ساعته
/strategy BTC — استراتژی سقف/کف روزانه با جهت ۱ ساعته و حرکت ۱۵ دقیقه
/search sol — جست‌وجوی ارز در بایننس
/scan — اسکن استراتژی روی واچ‌لیست شما (یا ارزهای اصلی)
/watchlist — خلاصه‌ی سوگیری ارزهای اصلی
/add BTC و /mywatchlist — واچ‌لیست شخصی شما
/alert BTC 100000 — هشدار رسیدن قیمت به عدد دلخواه
/history — آخرین تحلیل‌های شما
/help — راهنما

⚠️ این ربات ابزار آموزشی است؛ سیگنال خرید/فروش یا توصیه‌ی مالی نیست و هیچ سودی تضمین نمی‌شود."""

HELP_TEXT = """راهنمای دستورها:

قیمت و تحلیل:
/price <نماد> — مثال: /price ETH
/signal <نماد> — مثال: /signal SOL
/strategy <نماد> — استراتژی سقف/کف روزانه: کف و سقف کندل روزانه، جهت مارکت در ۱ ساعته (صعودی/رنج/نزولی) و حرکت ۱۵ دقیقه؛ تصمیم بای به سمت سقف، سل به سمت کف یا صبر، بدون ورود بر خلاف جهت مارکت. مثال: /strategy BTC
/search <بخشی از اسم ارز> — جست‌وجوی ارزهای قابل معامله در بایننس، مثال: /search pepe
/scan — اجرای استراتژی سقف/کف روزانه روی واچ‌لیست شخصی شما (اگر خالی باشد روی BTC, ETH, BNB, SOL) و خلاصه‌ی تصمیم بای/سل/صبر هر ارز
/watchlist — سوگیری BTC, ETH, BNB, SOL
/history — ۱۰ تحلیل آخر شما

واچ‌لیست شخصی:
/add <نماد> — افزودن به واچ‌لیست شخصی، مثال: /add XRP
/remove <نماد> — حذف از واچ‌لیست شخصی
/mywatchlist — تصمیم استراتژی برای نمادهای شخصی شما

هشدار قیمت:
/alert <نماد> <قیمت> — مثال: /alert BTC 100000
/alerts — هشدارهای فعال شما
/delalert <شماره> — حذف هشدار، مثال: /delalert 3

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
    storage.log_signal(
        update.effective_user.id, analysis.symbol, analysis.bias,
        analysis.score, analysis.price, DATABASE_PATH,
    )
    await update.message.reply_text(signals.format_analysis(analysis))


async def strategy_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    symbol = _symbol_arg(context)
    if not symbol:
        await update.message.reply_text("نماد را وارد کنید؛ مثال: /strategy BTC")
        return
    await update.message.reply_text("در حال اجرای استراتژی سقف/کف روزانه… ⏳")
    try:
        decision, direction, movement, candles_15m = await asyncio.to_thread(
            strategy.fetch_strategy, symbol
        )
    except MarketError as exc:
        await update.message.reply_text(str(exc))
        return
    except Exception:  # noqa: BLE001 - keep the bot alive on unexpected errors
        logger.exception("strategy failed for %s", symbol)
        await update.message.reply_text("خطای غیرمنتظره‌ای رخ داد؛ کمی بعد دوباره تلاش کنید.")
        return
    text = strategy.format_strategy(decision, direction, movement)
    try:
        png = await asyncio.to_thread(
            chart.render_strategy_chart,
            decision.symbol,
            candles_15m,
            decision.ceiling,
            decision.floor,
            decision.action,
        )
    except Exception:  # noqa: BLE001 - chart is optional, text still goes out
        logger.exception("strategy chart failed for %s", symbol)
        png = None
    if png is None:
        await update.message.reply_text(text)
    elif len(text) <= 1024:  # Telegram photo caption limit
        await update.message.reply_photo(photo=png, caption=text)
    else:
        await update.message.reply_photo(photo=png)
        await update.message.reply_text(text)


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = _symbol_arg(context)
    if not query:
        await update.message.reply_text(
            "بخشی از اسم ارز را وارد کنید؛ مثال: /search sol یا /search pepe"
        )
        return
    try:
        results = await asyncio.to_thread(market.search_symbols, query)
    except MarketError as exc:
        await update.message.reply_text(str(exc))
        return
    if not results:
        await update.message.reply_text(
            f"ارزی با «{query}» در جفت‌های USDT بایننس پیدا نشد. "
            "اسم کوتاه‌تری را امتحان کنید؛ مثال: /search sol"
        )
        return
    lines = [f"🔍 نتیجه‌ی جست‌وجوی «{query}» ({len(results)} ارز):", ""]
    lines += [f"• {info.base_asset} ({info.symbol})" for info in results]
    lines += [
        "",
        "برای تحلیل با استراتژی: /strategy SOL",
        "برای قیمت: /price SOL — برای افزودن به واچ‌لیست: /add SOL",
    ]
    await update.message.reply_text("\n".join(lines))


async def _scan_symbols(
    update: Update, symbols: list[str], title: str
) -> None:
    await update.message.reply_text("در حال اسکن استراتژی روی ارزها… ⏳")
    decisions: list[strategy.StrategyDecision] = []
    errors: list[str] = []
    for symbol in symbols:
        try:
            decision, _direction, _movement, _candles = await asyncio.to_thread(
                strategy.fetch_strategy, symbol
            )
        except MarketError as exc:
            errors.append(f"{symbol}: {exc}")
            continue
        except Exception:  # noqa: BLE001 - one bad coin must not kill the scan
            logger.exception("scan failed for %s", symbol)
            errors.append(f"{symbol}: خطای غیرمنتظره")
            continue
        decisions.append(decision)
    await update.message.reply_text(strategy.format_scan(decisions, errors, title))


async def scan_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    symbols = storage.list_watchlist(update.effective_user.id, DATABASE_PATH)
    if symbols:
        await _scan_symbols(update, symbols, "🔎 اسکن استراتژی روی واچ‌لیست شخصی شما:")
    else:
        await _scan_symbols(
            update,
            DEFAULT_WATCHLIST,
            "🔎 اسکن استراتژی روی ارزهای اصلی (واچ‌لیست شخصی شما خالی است؛ "
            "با /add ارز اضافه کنید):",
        )


async def _watchlist_summary(update: Update, symbols: list[str], title: str) -> None:
    await update.message.reply_text("در حال بررسی واچ‌لیست… ⏳")
    lines = [title]
    for symbol in symbols:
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


async def watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _watchlist_summary(update, DEFAULT_WATCHLIST, "👀 خلاصه‌ی واچ‌لیست:")


async def add_symbol(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    symbol = _symbol_arg(context)
    if not symbol:
        await update.message.reply_text("نماد را وارد کنید؛ مثال: /add BTC")
        return
    try:
        normalized = market.normalize_symbol(symbol)
        exists = await asyncio.to_thread(market.symbol_exists, normalized)
    except MarketError as exc:
        await update.message.reply_text(str(exc))
        return
    if not exists:
        await update.message.reply_text(
            f"ارز «{symbol}» در جفت‌های USDT بایننس پیدا نشد. "
            f"با دستور /search {symbol} اسم درستش را پیدا کنید."
        )
        return
    added = storage.add_to_watchlist(update.effective_user.id, normalized, DATABASE_PATH)
    if added:
        await update.message.reply_text(
            f"✅ {normalized} به واچ‌لیست شخصی شما اضافه شد.\n"
            "از حالا در /scan و /mywatchlist بررسی می‌شود؛ "
            f"تحلیل کاملش با /strategy {normalized.removesuffix('USDT')}"
        )
    else:
        await update.message.reply_text(f"{normalized} از قبل در واچ‌لیست شخصی شما هست.")


async def remove_symbol(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    symbol = _symbol_arg(context)
    if not symbol:
        await update.message.reply_text("نماد را وارد کنید؛ مثال: /remove BTC")
        return
    normalized = market.normalize_symbol(symbol)
    removed = storage.remove_from_watchlist(update.effective_user.id, normalized, DATABASE_PATH)
    if removed:
        await update.message.reply_text(f"🗑 {normalized} از واچ‌لیست شخصی شما حذف شد.")
    else:
        await update.message.reply_text(f"{normalized} در واچ‌لیست شخصی شما نیست.")


async def my_watchlist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    symbols = storage.list_watchlist(update.effective_user.id, DATABASE_PATH)
    if not symbols:
        await update.message.reply_text(
            "واچ‌لیست شخصی شما خالی است. با دستور /add BTC اولین نماد را اضافه کنید؛ "
            "برای پیدا کردن ارز هم /search sol را امتحان کنید."
        )
        return
    await _scan_symbols(update, symbols, "⭐ تصمیم استراتژی برای واچ‌لیست شخصی شما:")


async def create_alert(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args or len(context.args) < 2:
        await update.message.reply_text("مثال: /alert BTC 100000")
        return
    symbol, raw_price = context.args[0], context.args[1].replace(",", "")
    try:
        target = float(raw_price)
        if target <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("قیمت هدف باید یک عدد مثبت باشد؛ مثال: /alert BTC 100000")
        return
    try:
        ticker = await asyncio.to_thread(market.get_ticker, symbol)
    except MarketError as exc:
        await update.message.reply_text(str(exc))
        return
    direction = storage.infer_direction(ticker.price, target)
    alert = storage.create_alert(
        update.effective_user.id, update.effective_chat.id,
        ticker.symbol, target, direction, DATABASE_PATH,
    )
    word = "بالاتر از" if direction == "above" else "پایین‌تر از"
    await update.message.reply_text(
        f"🔔 هشدار شماره‌ی {alert.id} ثبت شد: وقتی قیمت {ticker.symbol} {word} "
        f"{target:,.4f} دلار شود خبرتان می‌کنم.\nقیمت فعلی: {ticker.price:,.4f} دلار"
    )


async def list_alerts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    alerts = storage.list_alerts(update.effective_user.id, DATABASE_PATH)
    if not alerts:
        await update.message.reply_text(
            "هشدار فعالی ندارید. با دستور /alert BTC 100000 یک هشدار بسازید."
        )
        return
    lines = ["🔔 هشدارهای فعال شما:"]
    for alert in alerts:
        word = "بالاتر از" if alert.direction == "above" else "پایین‌تر از"
        lines.append(f"• شماره‌ی {alert.id}: {alert.symbol} {word} {alert.target_price:,.4f} دلار")
    lines.append("\nبرای حذف: /delalert <شماره>")
    await update.message.reply_text("\n".join(lines))


async def delete_alert(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("شماره‌ی هشدار را وارد کنید؛ مثال: /delalert 3")
        return
    deleted = storage.delete_alert(
        update.effective_user.id, int(context.args[0]), DATABASE_PATH
    )
    if deleted:
        await update.message.reply_text("🗑 هشدار حذف شد.")
    else:
        await update.message.reply_text("چنین هشداری برای شما پیدا نشد؛ فهرست را با /alerts ببینید.")


async def history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    entries = storage.list_history(update.effective_user.id, 10, DATABASE_PATH)
    if not entries:
        await update.message.reply_text(
            "هنوز تحلیلی ثبت نشده است. با دستور /signal BTC شروع کنید."
        )
        return
    lines = ["🕘 آخرین تحلیل‌های شما:"]
    for entry in entries:
        icon = {"صعودی": "🟢", "نزولی": "🔴", "خنثی": "🟡"}.get(entry.bias, "⚪")
        date = entry.created_at[:16].replace("T", " ")
        lines.append(
            f"{icon} {entry.symbol}: {entry.bias} (امتیاز {entry.score:+d}) | "
            f"قیمت {entry.price:,.4f} دلار | {date} UTC"
        )
    lines += ["", signals.DISCLAIMER]
    await update.message.reply_text("\n".join(lines))


async def check_alerts(context: ContextTypes.DEFAULT_TYPE) -> None:
    """JobQueue task: fire each alert once when its price condition is met."""
    alerts = storage.list_all_alerts(DATABASE_PATH)
    if not alerts:
        return
    try:
        prices = await asyncio.to_thread(
            market.get_prices, [alert.symbol for alert in alerts]
        )
    except MarketError:
        logger.warning("alert check: could not fetch prices")
        return
    for alert in storage.select_triggered(alerts, prices):
        word = "بالاتر از" if alert.direction == "above" else "پایین‌تر از"
        try:
            await context.bot.send_message(
                chat_id=alert.chat_id,
                text=(
                    f"🔔 هشدار قیمت {alert.symbol}\n"
                    f"قیمت به {prices[alert.symbol]:,.4f} دلار رسید و {word} "
                    f"هدف شما ({alert.target_price:,.4f} دلار) شد.\n\n"
                    f"{signals.DISCLAIMER}"
                ),
            )
        except Exception:  # noqa: BLE001 - keep checking other alerts
            logger.exception("could not send alert %s", alert.id)
            continue
        storage.delete_alert(alert.user_id, alert.id, DATABASE_PATH)



def _daily_report_text() -> str:
    lines = ["🗞 گزارش روزانه‌ی بازار", ""]
    for symbol in DEFAULT_WATCHLIST:
        try:
            ticker = market.get_ticker(symbol)
            analysis = _fetch_analysis(symbol)
        except MarketError as exc:
            lines.append(f"• {symbol}: {exc}")
            continue
        icon = {"صعودی": "🟢", "نزولی": "🔴", "خنثی": "🟡"}[analysis.bias]
        lines.append(
            f"{icon} {ticker.symbol}: {analysis.bias} | قیمت {ticker.price:,.2f} دلار | "
            f"تغییر ۲۴ ساعته {ticker.change_24h_pct:+.2f}٪ | RSI چهارساعته {analysis.rsi_4h:.0f}"
        )
    lines += ["", signals.DISCLAIMER]
    return "\n".join(lines)


async def daily_report(context: ContextTypes.DEFAULT_TYPE) -> None:
    """JobQueue task: send the daily market summary if REPORT_CHAT_ID is set."""
    if not REPORT_CHAT_ID:
        return
    try:
        text = await asyncio.to_thread(_daily_report_text)
        await context.bot.send_message(chat_id=REPORT_CHAT_ID, text=text)
    except Exception:  # noqa: BLE001 - a failed report must not kill the bot
        logger.exception("daily report failed")
