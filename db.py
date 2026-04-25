import sqlite3
from datetime import date


DB_PATH = "retail_hype.db"


def get_connection(path: str = DB_PATH) -> sqlite3.Connection:
    """Return a SQLite connection with row_factory for dict-like access."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """
    Create signals table if it doesn't exist.
    price_5d_later is NULL until backfilled after 5 trading days.
    """
    conn.execute("""
        CREATE TABLE IF NOT EXISTS signals (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker          TEXT    NOT NULL,
            date            TEXT    NOT NULL,
            hype_score      REAL    NOT NULL,
            sentiment       REAL    NOT NULL,
            signal          TEXT    NOT NULL,
            price_at_signal REAL,
            price_5d_later  REAL
        )
    """)
    conn.commit()


def insert_signal(
    conn: sqlite3.Connection,
    ticker: str,
    hype_score: float,
    sentiment: float,
    signal: str,
    price: float,
) -> int:
    """Insert a new signal row. Returns the new row id."""
    cursor = conn.execute(
        """INSERT INTO signals (ticker, date, hype_score, sentiment, signal, price_at_signal)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (ticker, date.today().isoformat(), hype_score, sentiment, signal, price),
    )
    conn.commit()
    return cursor.lastrowid


def get_last_fade_signals(conn: sqlite3.Connection, n: int = 3) -> list[dict]:
    """
    Return the last N FADE signals ordered by most recent first.
    Used by frontend to display 'Last 3 Fade Signals' panel.
    """
    cursor = conn.execute(
        """SELECT id, ticker, date, hype_score, sentiment, signal, price_at_signal, price_5d_later
           FROM signals
           WHERE signal = 'FADE'
           ORDER BY id DESC
           LIMIT ?""",
        (n,),
    )
    cols = [d[0] for d in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]


def update_price_5d(conn: sqlite3.Connection, row_id: int, price_5d: float) -> None:
    """Backfill price_5d_later once 5 trading days have elapsed."""
    conn.execute(
        "UPDATE signals SET price_5d_later = ? WHERE id = ?",
        (price_5d, row_id),
    )
    conn.commit()
