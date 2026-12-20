"""Daily-range / 1h-direction / 15m-entry strategy (educational analysis).

Strategy rules
--------------
1. Daily range: the previous *completed* daily candle defines the floor
   (its low, کف) and the ceiling (its high, سقف). The current price is
   located inside that range as a percentage.
2. 1h direction (جهت مارکت): scored from four components, each -1/0/+1:
   EMA20 vs EMA50 gap, price vs EMA50, EMA20 slope over the last 5 bars,
   and swing structure over the last 24 bars (higher highs + higher lows
   vs lower highs + lower lows). Score >= +3 is صعودی (bullish),
   <= -3 is نزولی (bearish); anything in between — flat/entangled EMAs or
   price oscillating around EMA50 — is رنج (range).
3. 15m movement: scored the same way from swing structure over the last
   8 bars, price vs EMA20, EMA20 slope over 4 bars, and net move over the
   last 4 bars. Score >= +3 means moving toward the ceiling, <= -3 toward
   the floor, otherwise neutral.
4. Decision — never trade against the recognised 1h direction:
   - 1h bullish: BUY toward the ceiling only when 15m moves toward the
     ceiling; a 15m move toward the floor is a pullback -> wait, no sell.
   - 1h bearish: SELL toward the floor only when 15m moves toward the
     floor; a 15m move toward the ceiling -> wait, no buy.
   - 1h range: follow the 15m movement toward the boundary it heads to
     (buy toward ceiling / sell toward floor); neutral 15m -> wait.
   - Breakout: if price is already above the ceiling or below the floor,
     do not chase; wait for a retest of the broken level.
   - No room: if less than 15% of the daily range remains to the target
     boundary, wait instead of entering at the boundary.

This produces analysis with a target and an invalidation level; it is not
a guaranteed signal or financial advice.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import indicators, market
from .market import Candle
from .signals import DISCLAIMER, _fmt

BULLISH = "صعودی"
BEARISH = "نزولی"
RANGE = "رنج"

TOWARD_CEILING = "به سمت سقف"
TOWARD_FLOOR = "به سمت کف"
NEUTRAL = "خنثی"

BUY = "بای به سمت سقف"
SELL = "سل به سمت کف"
WAIT = "صبر"

# Minimum share of the daily range that must remain to the target.
MIN_ROOM_PCT = 15.0


@dataclass
class DirectionResult:
    direction: str  # صعودی / رنج / نزولی
    score: int
    reasons: list[str] = field(default_factory=list)


@dataclass
class MovementResult:
    movement: str  # به سمت سقف / به سمت کف / خنثی
    score: int
    reasons: list[str] = field(default_factory=list)
    swing_high: float = 0.0
    swing_low: float = 0.0


@dataclass
class StrategyDecision:
    symbol: str
    price: float
    floor: float
    ceiling: float
    position_pct: float  # 0 = at floor, 100 = at ceiling
    direction_1h: str
    movement_15m: str
    action: str  # بای به سمت سقف / سل به سمت کف / صبر
    target: float | None = None
    invalidation: float | None = None
    breakout: bool = False
    reasons: list[str] = field(default_factory=list)


def _swing_structure(candles: list[Candle], lookback: int) -> int:
    """+1 for higher highs/lows, -1 for lower highs/lows, else 0."""
    window = candles[-lookback:]
    half = len(window) // 2
    first, second = window[:half], window[half:]
    higher = max(c.high for c in second) > max(c.high for c in first) and \
        min(c.low for c in second) > min(c.low for c in first)
    lower = max(c.high for c in second) < max(c.high for c in first) and \
        min(c.low for c in second) < min(c.low for c in first)
    if higher:
        return 1
    if lower:
        return -1
    return 0


def classify_1h(candles: list[Candle]) -> DirectionResult:
    """Classify the 1h market direction: صعودی / رنج / نزولی (see module doc)."""
    if len(candles) < 60:
        raise ValueError("need at least 60 hourly candles")
    closes = [c.close for c in candles]
    price = closes[-1]
    ema20_series = indicators.ema_series(closes, 20)
    ema50 = indicators.ema(closes, 50)
    ema20 = ema20_series[-1]
    gap_pct = (ema20 - ema50) / ema50 * 100
    price_vs_pct = (price - ema50) / ema50 * 100
    slope_pct = (ema20_series[-1] - ema20_series[-6]) / ema20_series[-6] * 100
    structure = _swing_structure(candles, 24)

    score = 0
    reasons: list[str] = []
    if gap_pct > 0.1:
        score += 1
        reasons.append("EMA20 بالای EMA50 است.")
    elif gap_pct < -0.1:
        score -= 1
        reasons.append("EMA20 پایین EMA50 است.")
    else:
        reasons.append("EMA20 و EMA50 درهم‌تنیده‌اند (نشانه‌ی رنج).")

    if price_vs_pct > 0.1:
        score += 1
        reasons.append("قیمت بالای EMA50 یک‌ساعته است.")
    elif price_vs_pct < -0.1:
        score -= 1
        reasons.append("قیمت زیر EMA50 یک‌ساعته است.")
    else:
        reasons.append("قیمت دور EMA50 یک‌ساعته نوسان می‌کند.")

    if slope_pct > 0.05:
        score += 1
        reasons.append("شیب EMA20 یک‌ساعته صعودی است.")
    elif slope_pct < -0.05:
        score -= 1
        reasons.append("شیب EMA20 یک‌ساعته نزولی است.")
    else:
        reasons.append("EMA20 یک‌ساعته تقریباً صاف است.")

    if structure > 0:
        score += 1
        reasons.append("ساختار سوئینگ ۲۴ ساعت اخیر سقف و کف بالاتر دارد.")
    elif structure < 0:
        score -= 1
        reasons.append("ساختار سوئینگ ۲۴ ساعت اخیر سقف و کف پایین‌تر دارد.")
    else:
        reasons.append("ساختار سوئینگ جهت مشخصی ندارد.")

    if score >= 3:
        direction = BULLISH
    elif score <= -3:
        direction = BEARISH
    else:
        direction = RANGE
    return DirectionResult(direction=direction, score=score, reasons=reasons)


def movement_15m(candles: list[Candle]) -> MovementResult:
    """Short-term 15m movement: toward ceiling / toward floor / neutral."""
    if len(candles) < 30:
        raise ValueError("need at least 30 fifteen-minute candles")
    closes = [c.close for c in candles]
    price = closes[-1]
    ema20_series = indicators.ema_series(closes, 20)
    ema20 = ema20_series[-1]
    slope_pct = (ema20_series[-1] - ema20_series[-5]) / ema20_series[-5] * 100
    net_pct = (closes[-1] - closes[-5]) / closes[-5] * 100
    structure = _swing_structure(candles, 8)

    score = 0
    reasons: list[str] = []
    if structure > 0:
        score += 1
        reasons.append("در ۱۵ دقیقه سقف و کف بالاتر ساخته می‌شود.")
    elif structure < 0:
        score -= 1
        reasons.append("در ۱۵ دقیقه سقف و کف پایین‌تر ساخته می‌شود.")

    if price > ema20:
        score += 1
        reasons.append("قیمت بالای EMA20 پانزده‌دقیقه‌ای است.")
    elif price < ema20:
        score -= 1
        reasons.append("قیمت زیر EMA20 پانزده‌دقیقه‌ای است.")

    if slope_pct > 0.02:
        score += 1
        reasons.append("شیب EMA20 پانزده‌دقیقه‌ای رو به بالا است.")
    elif slope_pct < -0.02:
        score -= 1
        reasons.append("شیب EMA20 پانزده‌دقیقه‌ای رو به پایین است.")

    if net_pct > 0.05:
        score += 1
        reasons.append("حرکت خالص یک ساعت اخیر مثبت است.")
    elif net_pct < -0.05:
        score -= 1
        reasons.append("حرکت خالص یک ساعت اخیر منفی است.")

    if score >= 3:
        movement = TOWARD_CEILING
    elif score <= -3:
        movement = TOWARD_FLOOR
    else:
        movement = NEUTRAL
        reasons.append("حرکت ۱۵ دقیقه جهت مشخصی ندارد.")
    return MovementResult(
        movement=movement,
        score=score,
        reasons=reasons,
        swing_high=max(c.high for c in candles[-8:]),
        swing_low=min(c.low for c in candles[-8:]),
    )


def decide(
    symbol: str,
    price: float,
    floor: float,
    ceiling: float,
    direction_1h: str,
    movement: str,
    swing_high: float | None = None,
    swing_low: float | None = None,
) -> StrategyDecision:
    """Apply the never-against-the-1h-direction decision matrix."""
    if ceiling <= floor:
        raise ValueError("ceiling must be above floor")
    range_size = ceiling - floor
    position_pct = (price - floor) / range_size * 100
    midpoint = (floor + ceiling) / 2
    decision = StrategyDecision(
        symbol=symbol,
        price=price,
        floor=floor,
        ceiling=ceiling,
        position_pct=position_pct,
        direction_1h=direction_1h,
        movement_15m=movement,
        action=WAIT,
    )

    # Breakout: do not chase, wait for a retest of the broken boundary.
    if price > ceiling or price < floor:
        decision.breakout = True
        broken = ceiling if price > ceiling else floor
        side = "بالای سقف" if price > ceiling else "زیر کف"
        decision.invalidation = broken
        decision.reasons.append(
            f"قیمت {side} روزانه شکسته است؛ دنبال‌کردن حرکت پرریسک است، "
            "برای ورود صبر کنید تا سطح شکسته‌شده دوباره تست شود (ری‌تست)."
        )
        return decision

    def buy() -> StrategyDecision:
        if 100 - position_pct < MIN_ROOM_PCT:
            decision.reasons.append(
                "قیمت خیلی نزدیک سقف روزانه است و فضای کافی تا هدف نمانده؛ صبر کنید."
            )
            return decision
        decision.action = BUY
        decision.target = ceiling
        if swing_low is not None and floor < swing_low < price:
            decision.invalidation = swing_low
        elif midpoint < price:
            decision.invalidation = midpoint
        else:
            decision.invalidation = floor
        decision.reasons.append(
            "جهت ۱ ساعته و حرکت ۱۵ دقیقه هم‌جهت‌اند؛ ستاپ بای به سمت سقف روزانه."
        )
        return decision

    def sell() -> StrategyDecision:
        if position_pct < MIN_ROOM_PCT:
            decision.reasons.append(
                "قیمت خیلی نزدیک کف روزانه است و فضای کافی تا هدف نمانده؛ صبر کنید."
            )
            return decision
        decision.action = SELL
        decision.target = floor
        if swing_high is not None and price < swing_high < ceiling:
            decision.invalidation = swing_high
        elif price < midpoint:
            decision.invalidation = midpoint
        else:
            decision.invalidation = ceiling
        decision.reasons.append(
            "جهت ۱ ساعته و حرکت ۱۵ دقیقه هم‌جهت‌اند؛ ستاپ سل به سمت کف روزانه."
        )
        return decision

    if direction_1h == BULLISH:
        if movement == TOWARD_CEILING:
            return buy()
        decision.reasons.append(
            "جهت ۱ ساعته صعودی است ولی حرکت ۱۵ دقیقه هم‌جهت نیست؛ "
            "این پولبک است و بر خلاف جهت مارکت سل نمی‌زنیم؛ صبر کنید."
        )
        return decision
    if direction_1h == BEARISH:
        if movement == TOWARD_FLOOR:
            return sell()
        decision.reasons.append(
            "جهت ۱ ساعته نزولی است ولی حرکت ۱۵ دقیقه هم‌جهت نیست؛ "
            "بر خلاف جهت مارکت بای نمی‌زنیم؛ صبر کنید."
        )
        return decision
    # Range: follow the 15m movement toward the boundary it heads to.
    if movement == TOWARD_CEILING:
        return buy()
    if movement == TOWARD_FLOOR:
        return sell()
    decision.reasons.append(
        "بازار ۱ ساعته رنج است و حرکت ۱۵ دقیقه جهت مشخصی ندارد؛ صبر کنید."
    )
    return decision


def analyze_strategy(
    symbol: str,
    daily: list[Candle],
    hourly: list[Candle],
    fifteen: list[Candle],
) -> tuple[StrategyDecision, DirectionResult, MovementResult]:
    """Full strategy read from daily / 1h / 15m candle lists."""
    if len(daily) < 2:
        raise ValueError("need at least 2 daily candles")
    previous_day = daily[-2]  # last completed daily candle
    direction = classify_1h(hourly)
    movement = movement_15m(fifteen)
    decision = decide(
        symbol=symbol,
        price=fifteen[-1].close,
        floor=previous_day.low,
        ceiling=previous_day.high,
        direction_1h=direction.direction,
        movement=movement.movement,
        swing_high=movement.swing_high,
        swing_low=movement.swing_low,
    )
    return decision, direction, movement


def fetch_strategy(
    raw_symbol: str,
) -> tuple[StrategyDecision, DirectionResult, MovementResult, list[Candle]]:
    """Fetch 1d/1h/15m candles from Binance and run the strategy.

    Also returns the 15m candles so the handler can render a chart.
    """
    symbol = market.normalize_symbol(raw_symbol)
    daily = market.get_klines(symbol, "1d", limit=90)
    hourly = market.get_klines(symbol, "1h", limit=200)
    fifteen = market.get_klines(symbol, "15m", limit=200)
    decision, direction, movement = analyze_strategy(symbol, daily, hourly, fifteen)
    return decision, direction, movement, fifteen


def _range_bar(position_pct: float, cells: int = 10) -> str:
    filled = max(0, min(cells, round(position_pct / 100 * cells)))
    return "▓" * filled + "░" * (cells - filled)


def _position_label(decision: StrategyDecision) -> str:
    if decision.breakout:
        return "بیرون رنج روزانه"
    if decision.position_pct < 33:
        return "نزدیک کف"
    if decision.position_pct > 66:
        return "نزدیک سقف"
    return "میانه‌ی رنج"


def _summary(decision: StrategyDecision) -> str:
    """One plain-language sentence explaining the decision."""
    if decision.breakout:
        side = "سقف" if decision.price > decision.ceiling else "کف"
        return (
            f"قیمت {side} روزانه را شکسته است؛ دنبالش نمی‌کنیم و "
            "برای ری‌تست سطح شکسته‌شده صبر می‌کنیم."
        )
    if decision.action == BUY:
        if decision.direction_1h == BULLISH:
            return (
                "جهت ۱ ساعته صعودی است و حرکت ۱۵ دقیقه هم به سمت سقف است؛ "
                "ستاپ بای هم‌جهت با مارکت."
            )
        return (
            "مارکت ۱ ساعته رنج است و حرکت ۱۵ دقیقه به سمت سقف می‌رود؛ "
            "ستاپ بای تا سقف روزانه."
        )
    if decision.action == SELL:
        if decision.direction_1h == BEARISH:
            return (
                "جهت ۱ ساعته نزولی است و حرکت ۱۵ دقیقه هم به سمت کف است؛ "
                "ستاپ سل هم‌جهت با مارکت."
            )
        return (
            "مارکت ۱ ساعته رنج است و حرکت ۱۵ دقیقه به سمت کف می‌رود؛ "
            "ستاپ سل تا کف روزانه."
        )
    # WAIT cases: reuse the decision reason, it is already plain Persian.
    if decision.reasons:
        return decision.reasons[0]
    return "شرایط ورود فراهم نیست؛ صبر می‌کنیم."


def format_strategy(
    decision: StrategyDecision,
    direction: DirectionResult,
    movement: MovementResult,
) -> str:
    icon = {BUY: "🟢", SELL: "🔴", WAIT: "🟡"}[decision.action]
    lines = [
        f"{icon} {decision.symbol} — {decision.action}",
        _summary(decision),
        "",
        f"قیمت فعلی: {_fmt(decision.price)} دلار",
        f"سقف روزانه: {_fmt(decision.ceiling)} دلار",
        f"کف روزانه: {_fmt(decision.floor)} دلار",
        f"موقعیت در رنج: {_range_bar(decision.position_pct)} "
        f"{decision.position_pct:.0f}٪ ({_position_label(decision)})",
    ]
    if decision.action in (BUY, SELL) and decision.target is not None:
        lines.append(f"هدف: {_fmt(decision.target)} دلار")
        if decision.invalidation is not None:
            lines.append(f"ابطال ستاپ: {_fmt(decision.invalidation)} دلار")
    elif decision.breakout and decision.invalidation is not None:
        lines.append(f"سطح ری‌تست: {_fmt(decision.invalidation)} دلار")
    lines += [
        "",
        f"روزانه: رنج بین {_fmt(decision.floor)} و {_fmt(decision.ceiling)} دلار",
        f"۱ ساعته: {decision.direction_1h} (امتیاز {direction.score:+d} از ۴)",
        f"۱۵ دقیقه: {decision.movement_15m} (امتیاز {movement.score:+d} از ۴)",
        "",
        "چرا؟",
    ]
    reasons: list[str] = []
    for reason in direction.reasons[:2] + movement.reasons[:2]:
        if reason not in reasons:
            reasons.append(reason)
    lines += [f"• {reason}" for reason in reasons[:4]]
    lines += [
        "",
        "ریسک: حد ضرر و حجم را از قبل مشخص کنید و خلاف جهت مارکت وارد نشوید.",
        DISCLAIMER,
    ]
    return "\n".join(lines)


def format_scan(
    decisions: list[StrategyDecision],
    errors: list[str] | None = None,
    title: str = "🔎 اسکن استراتژی سقف/کف روزانه:",
) -> str:
    """Compact one-line-per-coin summary; buy/sell first, wait last."""
    order = {BUY: 0, SELL: 1, WAIT: 2}
    icons = {BUY: "🟢", SELL: "🔴", WAIT: "🟡"}
    lines = [title, ""]
    for decision in sorted(decisions, key=lambda d: (order[d.action], d.symbol)):
        base = decision.symbol.removesuffix("USDT")
        line = (
            f"{icons[decision.action]} {base} — {decision.action} | "
            f"قیمت {_fmt(decision.price)} دلار | "
            f"موقعیت در رنج {decision.position_pct:.0f}٪"
        )
        if decision.action in (BUY, SELL) and decision.target is not None:
            line += f" | هدف {_fmt(decision.target)} دلار"
        lines.append(line)
    for error in errors or []:
        lines.append(f"⚪ {error}")
    lines += [
        "",
        "برای تحلیل کامل هر ارز: /strategy BTC",
        DISCLAIMER,
    ]
    return "\n".join(lines)
