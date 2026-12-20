"""Entrypoint: run the Telegram crypto analysis bot (polling)."""

from __future__ import annotations

import logging

from telegram.ext import ApplicationBuilder, CommandHandler

from app import handlers
from app.config import require_token

logging.basicConfig(
    format="%(asctime)s %(name)s %(levelname)s %(message)s", level=logging.INFO
)


def main() -> None:
    application = ApplicationBuilder().token(require_token()).build()
    application.add_handler(CommandHandler("start", handlers.start))
    application.add_handler(CommandHandler("help", handlers.help_command))
    application.add_handler(CommandHandler("price", handlers.price))
    application.add_handler(CommandHandler("signal", handlers.signal))
    application.add_handler(CommandHandler("watchlist", handlers.watchlist))
    application.run_polling()


if __name__ == "__main__":
    main()
