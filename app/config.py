"""Configuration loaded from environment / .env file."""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

DEFAULT_WATCHLIST = ["BTC", "ETH", "BNB", "SOL"]

DATABASE_PATH = os.getenv("DATABASE_PATH", "bot.db")

# Optional daily market report: set REPORT_CHAT_ID (chat or channel id) and
# optionally REPORT_HOUR_UTC (0-23, default 6). Unset chat id disables it.
REPORT_CHAT_ID = os.getenv("REPORT_CHAT_ID", "").strip()


def _report_hour() -> int | None:
    raw = os.getenv("REPORT_HOUR_UTC", "6").strip()
    try:
        hour = int(raw)
    except ValueError:
        return None
    return hour if 0 <= hour <= 23 else None


REPORT_HOUR_UTC = _report_hour()


def require_token() -> str:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN تنظیم نشده است. فایل .env.example را به .env کپی کنید "
            "و توکن ربات را از BotFather در آن قرار دهید."
        )
    return TELEGRAM_BOT_TOKEN
