"""Entrypoint: run the Telegram crypto analysis bot (polling)."""

from __future__ import annotations

import logging
from datetime import time, timezone

from telegram.ext import ApplicationBuilder, CommandHandler

from app import handlers, storage
from app.config import REPORT_CHAT_ID, REPORT_HOUR_UTC, require_token

logging.basicConfig(
    format="%(asctime)s %(name)s %(levelname)s %(message)s", level=logging.INFO
)


def main() -> None:
    application = ApplicationBuilder().token(require_token()).build()
    application.add_handler(CommandHandler("start", handlers.start))
    application.add_handler(CommandHandler("help", handlers.help_command))
    application.add_handler(CommandHandler("price", handlers.price))
    application.add_handler(CommandHandler("signal", handlers.signal))
    application.add_handler(CommandHandler("strategy", handlers.strategy_command))
    application.add_handler(CommandHandler("watchlist", handlers.watchlist))
    application.add_handler(CommandHandler("add", handlers.add_symbol))
    application.add_handler(CommandHandler("remove", handlers.remove_symbol))
    application.add_handler(CommandHandler("mywatchlist", handlers.my_watchlist))
    application.add_handler(CommandHandler("alert", handlers.create_alert))
    application.add_handler(CommandHandler("alerts", handlers.list_alerts))
    application.add_handler(CommandHandler("delalert", handlers.delete_alert))
    application.add_handler(CommandHandler("history", handlers.history))
    application.add_handler(CommandHandler("search", handlers.search_command))
    application.add_handler(CommandHandler("scan", handlers.scan_command))
    storage.init_db()
    if application.job_queue is not None:
        application.job_queue.run_repeating(handlers.check_alerts, interval=60, first=10)
        if REPORT_CHAT_ID and REPORT_HOUR_UTC is not None:
            application.job_queue.run_daily(
                handlers.daily_report,
                time=time(hour=REPORT_HOUR_UTC, tzinfo=timezone.utc),
            )
    application.run_polling()


if __name__ == "__main__":
    main()
