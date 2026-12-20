"""Structured market analysis (educational, not a buy/sell instruction)."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import indicators
from .market import Candle

DISCLAIMER = (
    "⚠️ این تحلیل صرفاً آموزشی است و توصیه‌ی مالی یا سیگنال خرید/فروش نیست. "
    "هیچ سودی تضمین نمی‌شود؛ تصمیم و مدیریت ریسک با خودتان است."
)


@dataclass
class Analysis:
    symbol: str
    price: float
    bias: str  # صعودی / نزولی / خنثی
    score: int
    reasons: list[str] = field(default_factory=list)
    support: float = 0.0
    resistance: float = 0.0
    rsi_1h: float = 0.0
    rsi_4h: float = 0.0


def _timeframe_score(candles: list[Candle], label: str, reasons: list[str]) -> int:
    closes = [c.close for c in candles]
    price = closes[-1]
    ema20 = indicators.ema(closes, 20)
    ema50 = indicators.ema(closes, 50)
    rsi_value = indicators.rsi(closes, 14)
    macd_hist = indicators.macd(closes)["histogram"]

    score = 0
    if ema20 > ema50:
        score += 1
        reasons.append(f"در تایم‌فریم {label}، EMA20 بالاتر از EMA50 است (روند کوتاه‌مدت صعودی).")
    elif ema20 < ema50:
        score -= 1
        reasons.append(f"در تایم‌فریم {label}، EMA20 پایین‌تر از EMA50 است (روند کوتاه‌مدت نزولی).")

    if price > ema50:
        score += 1
        reasons.append(f"قیمت در تایم‌فریم {label} بالای EMA50 قرار دارد.")
    elif price < ema50:
        score -= 1
        reasons.append(f"قیمت در تایم‌فریم {label} زیر EMA50 قرار دارد.")

    if macd_hist > 0:
        score += 1
        reasons.append(f"هیستوگرام MACD در تایم‌فریم {label} مثبت است (مومنتوم صعودی).")
    elif macd_hist < 0:
        score -= 1
        reasons.append(f"هیستوگرام MACD در تایم‌فریم {label} منفی است (مومنتوم نزولی).")

    if rsi_value >= 70:
        reasons.append(f"RSI در تایم‌فریم {label} برابر {rsi_value:.0f} است؛ ناحیه‌ی اشباع خرید، احتیاط لازم است.")
    elif rsi_value <= 30:
        reasons.append(f"RSI در تایم‌فریم {label} برابر {rsi_value:.0f} است؛ ناحیه‌ی اشباع فروش.")
    else:
        reasons.append(f"RSI در تایم‌فریم {label} برابر {rsi_value:.0f} است (ناحیه‌ی میانی).")
    return score


def analyze(symbol: str, candles_1h: list[Candle], candles_4h: list[Candle]) -> Analysis:
    reasons: list[str] = []
    score = _timeframe_score(candles_4h, "۴ ساعته", reasons)
    score += _timeframe_score(candles_1h, "۱ ساعته", reasons)

    if score >= 3:
        bias = "صعودی"
    elif score <= -3:
        bias = "نزولی"
    else:
        bias = "خنثی"

    resistance, support = indicators.swing_high_low(
        [c.high for c in candles_4h], [c.low for c in candles_4h], lookback=50
    )
    return Analysis(
        symbol=symbol,
        price=candles_1h[-1].close,
        bias=bias,
        score=score,
        reasons=reasons,
        support=support,
        resistance=resistance,
        rsi_1h=indicators.rsi([c.close for c in candles_1h], 14),
        rsi_4h=indicators.rsi([c.close for c in candles_4h], 14),
    )


def _fmt(value: float) -> str:
    if value >= 1000:
        return f"{value:,.0f}"
    if value >= 1:
        return f"{value:,.2f}"
    return f"{value:.6f}"


def format_analysis(analysis: Analysis) -> str:
    icon = {"صعودی": "🟢", "نزولی": "🔴", "خنثی": "🟡"}[analysis.bias]
    lines = [
        f"📊 تحلیل {analysis.symbol}",
        f"قیمت فعلی: {_fmt(analysis.price)} دلار",
        f"{icon} سوگیری روند: {analysis.bias} (امتیاز {analysis.score:+d} از ۶)",
        "",
        "دلایل:",
        *[f"• {reason}" for reason in analysis.reasons],
        "",
        "سطوح کلیدی (۴ ساعته):",
        f"• مقاومت نزدیک: {_fmt(analysis.resistance)} دلار",
        f"• حمایت نزدیک: {_fmt(analysis.support)} دلار",
        "",
        "مدیریت ریسک: پیش از هر تصمیمی، حد ضرر و حجم معامله را بر اساس "
        "تحمل ریسک خودتان مشخص کنید و از اهرم بالا پرهیز کنید.",
        "",
        DISCLAIMER,
    ]
    return "\n".join(lines)
