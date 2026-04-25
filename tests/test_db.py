import sqlite3
import os
import pytest
from db import init_db, insert_signal, get_last_fade_signals, update_price_5d


TEST_DB = ":memory:"


def make_conn():
    conn = sqlite3.connect(TEST_DB)
    init_db(conn)
    return conn


def test_init_creates_table():
    conn = make_conn()
    cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='signals'")
    assert cursor.fetchone() is not None
    conn.close()


def test_insert_and_retrieve():
    conn = make_conn()
    insert_signal(conn, ticker="GME", hype_score=92.0, sentiment=0.85, signal="FADE", price=45.50)
    rows = get_last_fade_signals(conn, n=3)
    assert len(rows) == 1
    assert rows[0]["ticker"] == "GME"
    assert rows[0]["signal"] == "FADE"
    conn.close()


def test_get_last_fade_signals_limit():
    conn = make_conn()
    for i in range(5):
        insert_signal(conn, ticker=f"T{i}", hype_score=90.0, sentiment=0.8, signal="FADE", price=10.0)
    rows = get_last_fade_signals(conn, n=3)
    assert len(rows) == 3
    conn.close()


def test_update_price_5d():
    conn = make_conn()
    insert_signal(conn, ticker="AMC", hype_score=88.0, sentiment=0.75, signal="FADE", price=20.0)
    rows = get_last_fade_signals(conn, n=1)
    row_id = rows[0]["id"]
    update_price_5d(conn, row_id=row_id, price_5d=18.0)
    cursor = conn.execute("SELECT price_5d_later FROM signals WHERE id=?", (row_id,))
    assert cursor.fetchone()[0] == 18.0
    conn.close()


def test_no_fade_signals_returns_empty():
    conn = make_conn()
    insert_signal(conn, ticker="AAPL", hype_score=50.0, sentiment=0.5, signal="NO_EDGE", price=190.0)
    rows = get_last_fade_signals(conn, n=3)
    assert rows == []
    conn.close()
