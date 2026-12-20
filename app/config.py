"""Configuration loaded from environment / .env file."""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

DEFAULT_WATCHLIST = ["BTC", "ETH", "BNB", "SOL"]

DATABASE_PATH = os.getenv("DATABASE_PATH", "bot.db")


def require_token() -> str:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN تنظیم نشده است. فایل .env.example را به .env کپی کنید "
            "و توکن ربات را از BotFather در آن قرار دهید."
        )
    return TELEGRAM_BOT_TOKEN
