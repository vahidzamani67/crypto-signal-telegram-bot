"""SQLite storage: personal watchlists, price alerts, signal history."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

DEFAULT_DB_PATH = os.getenv("DATABASE_PATH", "bot.db")


@dataclass
class Alert:
    id: int
    user_id: int
    chat_id: int
    symbol: str
    target_price: float
    direction: str  # "above" | "below"
    created_at: str


@dataclass
class HistoryEntry:
    id: int
    user_id: int
    symbol: str
    bias: str
    score: int
    price: float
    created_at: str


def _connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS watchlist (
                user_id INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (user_id, symbol)
            );
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                target_price REAL NOT NULL,
                direction TEXT NOT NULL CHECK (direction IN ('above', 'below')),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS signal_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                bias TEXT NOT NULL,
                score INTEGER NOT NULL,
                price REAL NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- Personal watchlist -----------------------------------------------------

def add_to_watchlist(user_id: int, symbol: str, db_path: str = DEFAULT_DB_PATH) -> bool:
    """Returns True if added, False if it was already there."""
    init_db(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO watchlist (user_id, symbol, created_at) VALUES (?, ?, ?)",
            (user_id, symbol, _now()),
        )
        return cur.rowcount > 0


def remove_from_watchlist(user_id: int, symbol: str, db_path: str = DEFAULT_DB_PATH) -> bool:
    init_db(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM watchlist WHERE user_id = ? AND symbol = ?", (user_id, symbol)
        )
        return cur.rowcount > 0


def list_watchlist(user_id: int, db_path: str = DEFAULT_DB_PATH) -> list[str]:
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT symbol FROM watchlist WHERE user_id = ? ORDER BY created_at, symbol",
            (user_id,),
        ).fetchall()
    return [row["symbol"] for row in rows]


# --- Price alerts -----------------------------------------------------------

def infer_direction(current_price: float, target_price: float) -> str:
    return "above" if target_price >= current_price else "below"


def create_alert(
    user_id: int,
    chat_id: int,
    symbol: str,
    target_price: float,
    direction: str,
    db_path: str = DEFAULT_DB_PATH,
) -> Alert:
    init_db(db_path)
    created = _now()
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO alerts (user_id, chat_id, symbol, target_price, direction, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, chat_id, symbol, target_price, direction, created),
        )
        alert_id = cur.lastrowid
    return Alert(alert_id, user_id, chat_id, symbol, target_price, direction, created)


def _row_to_alert(row: sqlite3.Row) -> Alert:
    return Alert(
        id=row["id"],
        user_id=row["user_id"],
        chat_id=row["chat_id"],
        symbol=row["symbol"],
        target_price=row["target_price"],
        direction=row["direction"],
        created_at=row["created_at"],
    )


def list_alerts(user_id: int, db_path: str = DEFAULT_DB_PATH) -> list[Alert]:
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM alerts WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
    return [_row_to_alert(row) for row in rows]


def list_all_alerts(db_path: str = DEFAULT_DB_PATH) -> list[Alert]:
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM alerts ORDER BY id").fetchall()
    return [_row_to_alert(row) for row in rows]


def delete_alert(user_id: int, alert_id: int, db_path: str = DEFAULT_DB_PATH) -> bool:
    init_db(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM alerts WHERE id = ? AND user_id = ?", (alert_id, user_id)
        )
        return cur.rowcount > 0


def alert_triggered(alert: Alert, price: float) -> bool:
    if alert.direction == "above":
        return price >= alert.target_price
    return price <= alert.target_price


def select_triggered(alerts: list[Alert], prices: dict[str, float]) -> list[Alert]:
    return [
        alert
        for alert in alerts
        if alert.symbol in prices and alert_triggered(alert, prices[alert.symbol])
    ]


# --- Signal history ---------------------------------------------------------

def log_signal(
    user_id: int,
    symbol: str,
    bias: str,
    score: int,
    price: float,
    db_path: str = DEFAULT_DB_PATH,
) -> None:
    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO signal_history (user_id, symbol, bias, score, price, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, symbol, bias, score, price, _now()),
        )


def list_history(
    user_id: int, limit: int = 10, db_path: str = DEFAULT_DB_PATH
) -> list[HistoryEntry]:
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM signal_history WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [
        HistoryEntry(
            id=row["id"],
            user_id=row["user_id"],
            symbol=row["symbol"],
            bias=row["bias"],
            score=row["score"],
            price=row["price"],
            created_at=row["created_at"],
        )
        for row in rows
    ]
