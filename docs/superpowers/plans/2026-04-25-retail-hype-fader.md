# Retail Hype Fader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local Flask dashboard that tracks extreme Reddit retail stock hype via ApeWisdom + Finnhub and generates contrarian BUY/SELL signals with SQLite history and a Bloomberg-dark UI.

**Architecture:** Python Flask backend with three modules (hype.py for scoring logic, db.py for SQLite persistence, app.py for routes), serving a single-page Bloomberg-dark HTML frontend that polls /api/hype and /api/backtest. ApeWisdom provides free trending tickers; Finnhub enriches with sentiment and price data via FINNHUB_API_KEY env var.

**Tech Stack:** Python 3.10+, Flask, requests, flask-cors, SQLite3 (stdlib), Chart.js (CDN), vanilla JS

---

## File Map

| File | Responsibility |
|------|---------------|
| `app.py` | Flask app factory, route definitions, serves static HTML |
| `hype.py` | ApeWisdom fetch, Finnhub enrich, Hype Score calc, signal logic |
| `db.py` | SQLite init, signal insert, signal query (last 3 fades + backfill) |
| `requirements.txt` | flask, requests, flask-cors |
| `README.md` | Setup instructions, key acquisition, run command |
| `static/index.html` | Bloomberg-dark UI, Chart.js, table, banner, Wall Street toggle |
| `tests/test_hype.py` | Unit tests for score calc and signal logic |
| `tests/test_db.py` | Unit tests for DB insert/query |
| `retail_hype.db` | Auto-created SQLite file (gitignored) |

---

### Task 1: Project Scaffold

**Files:**
- Create: `requirements.txt`
- Create: `.gitignore`
- Create: `tests/__init__.py`

- [ ] **Step 1: Create requirements.txt**

```text
flask==3.0.3
requests==2.31.0
flask-cors==4.0.1
pytest==8.2.0
```

- [ ] **Step 2: Create .gitignore**

```text
retail_hype.db
__pycache__/
*.pyc
.env
venv/
.venv/
```

- [ ] **Step 3: Create empty tests/__init__.py**

```bash
touch tests/__init__.py
```

- [ ] **Step 4: Install deps**

```bash
pip install -r requirements.txt
```

Expected: All packages install without error.

- [ ] **Step 5: Commit**

```bash
git init
git add requirements.txt .gitignore tests/__init__.py
git commit -m "feat: scaffold RetHype project"
```

---

### Task 2: Hype Score Logic (TDD)

**Files:**
- Create: `hype.py`
- Create: `tests/test_hype.py`

The Hype Score formula:
```
rank_score    = (21 - rank) / 20 * 100   # rank 1 → 100, rank 20 → 5
mention_ratio = reddit_positive / (reddit_positive + reddit_negative + 1)
hype_score    = rank_score * 0.6 + mention_ratio * 100 * 0.4
signal:
  hype_score > 85 AND mention_ratio > 0.7  → "FADE"
  hype_score < 15 AND mention_ratio < 0.3  → "DIP_BUY"
  else                                      → "NO_EDGE"
```

- [ ] **Step 1: Write failing tests**

Create `tests/test_hype.py`:

```python
import pytest
from hype import compute_hype_score, compute_signal


def test_rank_1_max_score():
    # rank 1 with all positive sentiment → max hype
    score = compute_hype_score(rank=1, reddit_positive=100, reddit_negative=0)
    assert score > 85


def test_rank_20_low_score():
    # rank 20 with all negative sentiment → low hype
    score = compute_hype_score(rank=20, reddit_positive=0, reddit_negative=100)
    assert score < 15


def test_score_range():
    score = compute_hype_score(rank=10, reddit_positive=50, reddit_negative=50)
    assert 0 <= score <= 100


def test_signal_fade():
    # high score + high positive ratio → FADE
    signal = compute_signal(hype_score=90, mention_ratio=0.8)
    assert signal == "FADE"


def test_signal_dip_buy():
    # low score + low positive ratio → DIP_BUY
    signal = compute_signal(hype_score=10, mention_ratio=0.2)
    assert signal == "DIP_BUY"


def test_signal_no_edge():
    # middle score → NO_EDGE
    signal = compute_signal(hype_score=50, mention_ratio=0.5)
    assert signal == "NO_EDGE"


def test_zero_mentions_no_crash():
    # division-by-zero guard: reddit_pos=0, reddit_neg=0
    score = compute_hype_score(rank=5, reddit_positive=0, reddit_negative=0)
    assert 0 <= score <= 100
```

- [ ] **Step 2: Run tests, verify they fail**

```bash
pytest tests/test_hype.py -v
```

Expected: `ImportError: No module named 'hype'`

- [ ] **Step 3: Implement hype.py**

Create `hype.py`:

```python
import os
import time
import requests

APEWISDOM_URL = "https://apewisdom.io/api/v1.0/filter/all-stocks/page/1"
FINNHUB_BASE = "https://finnhub.io/api/v1"
FINNHUB_KEY = os.environ.get("FINNHUB_API_KEY", "")


def compute_hype_score(rank: int, reddit_positive: int, reddit_negative: int) -> float:
    """
    Hype Score combines two signals:
      1. rank_score: how trending the ticker is on WSB (rank 1 = most trending)
      2. mention_ratio: fraction of social mentions that are positive

    Weights: 60% rank, 40% sentiment — rank is the stronger signal for momentum.
    """
    rank_score = (21 - rank) / 20 * 100
    mention_ratio = reddit_positive / (reddit_positive + reddit_negative + 1)
    hype_score = rank_score * 0.6 + mention_ratio * 100 * 0.4
    return round(min(max(hype_score, 0), 100), 2)


def compute_signal(hype_score: float, mention_ratio: float) -> str:
    """
    Contrarian signal logic:
    - FADE: retail is EXTREMELY bullish → contrarian SELL signal
    - DIP_BUY: retail is EXTREMELY bearish → contrarian BUY signal
    - NO_EDGE: not extreme enough to trade against
    """
    if hype_score > 85 and mention_ratio > 0.7:
        return "FADE"
    if hype_score < 15 and mention_ratio < 0.3:
        return "DIP_BUY"
    return "NO_EDGE"


def fetch_apewisdom() -> list[dict]:
    """Fetch top 20 trending stocks from ApeWisdom. No API key required."""
    resp = requests.get(APEWISDOM_URL, timeout=10)
    resp.raise_for_status()
    results = resp.json().get("results", [])
    return results[:20]


def fetch_finnhub_sentiment(symbol: str) -> dict:
    """
    Fetch Reddit + Twitter social sentiment from Finnhub.
    Returns dict with keys: reddit_mention, reddit_positive, reddit_negative.
    Falls back to zeros if API key missing or request fails.
    """
    if not FINNHUB_KEY:
        return {"reddit_mention": 0, "reddit_positive": 0, "reddit_negative": 0}
    try:
        url = f"{FINNHUB_BASE}/stock/social-sentiment"
        resp = requests.get(url, params={"symbol": symbol, "token": FINNHUB_KEY}, timeout=8)
        resp.raise_for_status()
        data = resp.json()
        reddit = data.get("reddit", [])
        if reddit:
            latest = reddit[-1]
            return {
                "reddit_mention": latest.get("mention", 0),
                "reddit_positive": latest.get("positiveScore", 0) * 100,
                "reddit_negative": latest.get("negativeScore", 0) * 100,
            }
    except Exception:
        pass
    return {"reddit_mention": 0, "reddit_positive": 0, "reddit_negative": 0}


def fetch_finnhub_price(symbol: str) -> float:
    """Fetch current price from Finnhub quote endpoint. Returns 0.0 on failure."""
    if not FINNHUB_KEY:
        return 0.0
    try:
        url = f"{FINNHUB_BASE}/quote"
        resp = requests.get(url, params={"symbol": symbol, "token": FINNHUB_KEY}, timeout=8)
        resp.raise_for_status()
        return resp.json().get("c", 0.0)
    except Exception:
        return 0.0


def build_hype_list() -> list[dict]:
    """
    Main pipeline:
    1. Get top 20 tickers from ApeWisdom
    2. Enrich each with Finnhub sentiment + price (1s delay to respect 60 req/min rate limit)
    3. Compute Hype Score and contrarian signal
    Returns list of enriched ticker dicts ready for API response and DB storage.
    """
    tickers = fetch_apewisdom()
    results = []
    for item in tickers:
        symbol = item.get("ticker", "")
        rank = item.get("rank", 20)
        ape_mentions = item.get("mentions", 0)

        sentiment = fetch_finnhub_sentiment(symbol)
        price = fetch_finnhub_price(symbol)

        # Rate limit guard: Finnhub free tier = 60 req/min; 2 calls per ticker
        time.sleep(1)

        reddit_pos = sentiment["reddit_positive"]
        reddit_neg = sentiment["reddit_negative"]
        mention_ratio = reddit_pos / (reddit_pos + reddit_neg + 1)

        score = compute_hype_score(rank, reddit_pos, reddit_neg)
        signal = compute_signal(score, mention_ratio)

        results.append({
            "ticker": symbol,
            "rank": rank,
            "ape_mentions": ape_mentions,
            "reddit_positive": round(reddit_pos, 2),
            "reddit_negative": round(reddit_neg, 2),
            "mention_ratio": round(mention_ratio, 4),
            "hype_score": score,
            "signal": signal,
            "price": price,
        })
    return results


def fetch_price_history(symbol: str, days: int = 5) -> list[float]:
    """
    Fetch last N daily closing prices from Finnhub candles.
    Used by /api/backtest to check if fade signals were correct.
    Returns list of close prices, oldest first.
    """
    if not FINNHUB_KEY:
        return []
    import time as _time
    to_ts = int(_time.time())
    from_ts = to_ts - days * 86400 * 2  # 2x buffer for weekends
    try:
        url = f"{FINNHUB_BASE}/stock/candle"
        resp = requests.get(url, params={
            "symbol": symbol,
            "resolution": "D",
            "from": from_ts,
            "to": to_ts,
            "token": FINNHUB_KEY,
        }, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        closes = data.get("c", [])
        return closes[-days:] if len(closes) >= days else closes
    except Exception:
        return []
```

- [ ] **Step 4: Run tests, verify they pass**

```bash
pytest tests/test_hype.py -v
```

Expected: All 7 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add hype.py tests/test_hype.py
git commit -m "feat: add hype score logic with tests"
```

---

### Task 3: SQLite Signal Storage (TDD)

**Files:**
- Create: `db.py`
- Create: `tests/test_db.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_db.py`:

```python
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
```

- [ ] **Step 2: Run tests, verify they fail**

```bash
pytest tests/test_db.py -v
```

Expected: `ImportError: No module named 'db'`

- [ ] **Step 3: Implement db.py**

Create `db.py`:

```python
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
        """SELECT id, ticker, date, hype_score, sentiment, price_at_signal, price_5d_later
           FROM signals
           WHERE signal = 'FADE'
           ORDER BY id DESC
           LIMIT ?""",
        (n,),
    )
    return [dict(row) for row in cursor.fetchall()]


def update_price_5d(conn: sqlite3.Connection, row_id: int, price_5d: float) -> None:
    """Backfill price_5d_later once 5 trading days have elapsed."""
    conn.execute(
        "UPDATE signals SET price_5d_later = ? WHERE id = ?",
        (price_5d, row_id),
    )
    conn.commit()
```

- [ ] **Step 4: Run tests, verify they pass**

```bash
pytest tests/test_db.py -v
```

Expected: All 5 tests PASS.

- [ ] **Step 5: Run all tests**

```bash
pytest tests/ -v
```

Expected: All 12 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add db.py tests/test_db.py
git commit -m "feat: add SQLite signal storage with tests"
```

---

### Task 4: Flask Backend

**Files:**
- Create: `app.py`

- [ ] **Step 1: Create app.py**

```python
import os
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

import hype
import db as database

app = Flask(__name__, static_folder="static")
CORS(app)

# Initialize DB on startup
_conn = database.get_connection()
database.init_db(_conn)


@app.route("/")
def index():
    """Serve the single-page Bloomberg UI."""
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/hype")
def get_hype():
    """
    Main endpoint. Returns top 20 tickers with hype scores and signals.
    Also persists any FADE or DIP_BUY signals to SQLite for history tracking.
    """
    tickers = hype.build_hype_list()

    for item in tickers:
        if item["signal"] in ("FADE", "DIP_BUY"):
            database.insert_signal(
                _conn,
                ticker=item["ticker"],
                hype_score=item["hype_score"],
                sentiment=item["mention_ratio"],
                signal=item["signal"],
                price=item["price"],
            )

    # Attach last 3 fade signals for the history panel
    fade_history = database.get_last_fade_signals(_conn, n=3)

    return jsonify({
        "tickers": tickers,
        "fade_history": fade_history,
    })


@app.route("/api/backtest")
def backtest():
    """
    Returns last 5 daily closes and simple forward return for a symbol.
    Forward return = (last_close - first_close) / first_close * 100
    A negative return after a FADE signal = signal was correct.
    """
    symbol = request.args.get("symbol", "").upper()
    if not symbol:
        return jsonify({"error": "symbol required"}), 400

    closes = hype.fetch_price_history(symbol, days=5)
    if len(closes) < 2:
        return jsonify({"symbol": symbol, "closes": closes, "forward_return_pct": None})

    forward_return = (closes[-1] - closes[0]) / closes[0] * 100

    return jsonify({
        "symbol": symbol,
        "closes": closes,
        "forward_return_pct": round(forward_return, 2),
        "fade_correct": forward_return < 0,  # True = price fell = FADE was right
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"RetHype running at http://localhost:{port}")
    print(f"FINNHUB_API_KEY: {'SET' if os.environ.get('FINNHUB_API_KEY') else 'NOT SET — Finnhub data disabled'}")
    app.run(debug=True, port=port)
```

- [ ] **Step 2: Smoke test the server starts**

```bash
python app.py
```

Expected output:
```
RetHype running at http://localhost:5000
FINNHUB_API_KEY: NOT SET — Finnhub data disabled (or SET if key is exported)
* Running on http://127.0.0.1:5000
```

Stop with Ctrl+C.

- [ ] **Step 3: Commit**

```bash
git add app.py
git commit -m "feat: add Flask backend with /api/hype and /api/backtest"
```

---

### Task 5: Bloomberg-Dark Frontend

**Files:**
- Create: `static/index.html`

- [ ] **Step 1: Create static/index.html**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>RetHype — Retail Hype Fader</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.2/dist/chart.umd.min.js"></script>
  <style>
    /* Bloomberg-dark palette */
    :root {
      --bg:       #0a0a0a;
      --surface:  #141414;
      --border:   #2a2a2a;
      --amber:    #f5a623;
      --red:      #e53e3e;
      --green:    #38a169;
      --yellow:   #ecc94b;
      --text:     #e2e8f0;
      --muted:    #718096;
      --font:     'Courier New', Courier, monospace;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      background: var(--bg);
      color: var(--text);
      font-family: var(--font);
      font-size: 13px;
    }

    /* Top nav bar */
    .nav {
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 10px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .nav-title { color: var(--amber); font-size: 16px; font-weight: bold; letter-spacing: 2px; }
    .nav-sub { color: var(--muted); font-size: 11px; }

    /* Live signal banner */
    #banner {
      padding: 12px 20px;
      font-size: 14px;
      font-weight: bold;
      border-bottom: 1px solid var(--border);
      min-height: 42px;
      display: flex;
      align-items: center;
      gap: 16px;
    }
    .banner-fade   { background: rgba(229,62,62,0.15); color: var(--red); }
    .banner-buy    { background: rgba(56,161,105,0.15); color: var(--green); }
    .banner-none   { background: rgba(236,201,75,0.1);  color: var(--yellow); }

    /* Main layout */
    .main { display: grid; grid-template-columns: 1fr 340px; gap: 0; height: calc(100vh - 90px); }
    .left  { overflow-y: auto; border-right: 1px solid var(--border); }
    .right { overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 16px; }

    /* Table */
    table { width: 100%; border-collapse: collapse; }
    thead { position: sticky; top: 0; background: var(--surface); z-index: 1; }
    th {
      padding: 10px 12px;
      text-align: left;
      color: var(--amber);
      font-size: 11px;
      letter-spacing: 1px;
      border-bottom: 1px solid var(--border);
    }
    td {
      padding: 9px 12px;
      border-bottom: 1px solid var(--border);
      font-size: 12px;
    }
    tr:hover td { background: rgba(255,255,255,0.03); }

    /* Signal badges */
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 3px;
      font-size: 11px;
      font-weight: bold;
      letter-spacing: 1px;
    }
    .badge-FADE    { background: rgba(229,62,62,0.2);   color: var(--red);    border: 1px solid var(--red); }
    .badge-DIP_BUY { background: rgba(56,161,105,0.2);  color: var(--green);  border: 1px solid var(--green); }
    .badge-NO_EDGE { background: rgba(236,201,75,0.1);  color: var(--yellow); border: 1px solid var(--yellow); }

    /* Hype score bar */
    .score-bar {
      display: flex; align-items: center; gap: 8px;
    }
    .bar-bg {
      flex: 1; height: 6px; background: var(--border); border-radius: 3px; overflow: hidden;
    }
    .bar-fill { height: 100%; border-radius: 3px; transition: width 0.3s; }

    /* Panels on right */
    .panel {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 4px;
      padding: 14px;
    }
    .panel-title {
      color: var(--amber);
      font-size: 11px;
      letter-spacing: 1px;
      margin-bottom: 12px;
      text-transform: uppercase;
    }

    /* Wall Street toggle */
    .toggle-row {
      display: flex; align-items: center; gap: 10px; margin-bottom: 12px;
    }
    .toggle {
      position: relative; width: 36px; height: 20px;
    }
    .toggle input { opacity: 0; width: 0; height: 0; }
    .slider {
      position: absolute; cursor: pointer; inset: 0;
      background: var(--border); border-radius: 20px; transition: 0.3s;
    }
    .slider:before {
      content: ''; position: absolute;
      height: 14px; width: 14px; left: 3px; bottom: 3px;
      background: white; border-radius: 50%; transition: 0.3s;
    }
    input:checked + .slider { background: var(--amber); }
    input:checked + .slider:before { transform: translateX(16px); }

    /* Fade history */
    .fade-row {
      display: flex; justify-content: space-between; align-items: center;
      padding: 8px 0; border-bottom: 1px solid var(--border); font-size: 12px;
    }
    .fade-row:last-child { border-bottom: none; }
    .correct   { color: var(--green); }
    .incorrect { color: var(--red); }
    .pending   { color: var(--muted); }

    /* Loading / error states */
    .loading { color: var(--muted); text-align: center; padding: 40px; }
    .error   { color: var(--red); padding: 20px; }

    /* Refresh button */
    .btn {
      background: var(--amber); color: #000; border: none;
      padding: 6px 14px; border-radius: 3px; cursor: pointer;
      font-family: var(--font); font-size: 12px; font-weight: bold;
    }
    .btn:hover { opacity: 0.85; }
    .btn:disabled { opacity: 0.4; cursor: not-allowed; }
  </style>
</head>
<body>

<div class="nav">
  <div>
    <div class="nav-title">RETHYPE // RETAIL HYPE FADER</div>
    <div class="nav-sub">Contrarian signals from WSB crowd behavior</div>
  </div>
  <div style="display:flex;gap:10px;align-items:center;">
    <span id="last-updated" style="color:var(--muted);font-size:11px;"></span>
    <button class="btn" id="refresh-btn" onclick="loadData()">↻ REFRESH</button>
  </div>
</div>

<div id="banner" class="banner-none">
  <span id="banner-text">⏳ Loading signals...</span>
</div>

<div class="main">
  <!-- LEFT: Main table -->
  <div class="left">
    <div id="table-container" class="loading">Fetching ApeWisdom + Finnhub data...</div>
  </div>

  <!-- RIGHT: Charts + panels -->
  <div class="right">
    <!-- Chart panel -->
    <div class="panel">
      <div class="panel-title">HYPE SCORE TRACKER — TOP 5</div>
      <div class="toggle-row">
        <label class="toggle">
          <input type="checkbox" id="ws-toggle" onchange="toggleWallStreet()" />
          <span class="slider"></span>
        </label>
        <span style="font-size:11px;color:var(--muted);">WALL STREET MODE (SPY overlay)</span>
      </div>
      <canvas id="hype-chart" height="220"></canvas>
    </div>

    <!-- Last 3 Fade Signals -->
    <div class="panel">
      <div class="panel-title">LAST 3 FADE SIGNALS</div>
      <div id="fade-history">
        <div style="color:var(--muted);font-size:12px;">Loading history...</div>
      </div>
    </div>

    <!-- Backtest panel -->
    <div class="panel">
      <div class="panel-title">5-DAY BACKTEST</div>
      <div style="display:flex;gap:8px;margin-bottom:10px;">
        <input id="bt-symbol" type="text" placeholder="GME" style="
          background:var(--bg); border:1px solid var(--border);
          color:var(--text); padding:5px 8px; font-family:var(--font);
          font-size:12px; border-radius:3px; width:80px; text-transform:uppercase;
        " />
        <button class="btn" onclick="runBacktest()">RUN</button>
      </div>
      <div id="bt-result" style="font-size:12px;color:var(--muted);">Enter ticker and run.</div>
    </div>
  </div>
</div>

<script>
// ─── State ───────────────────────────────────────────────────────────────────
let chartInstance = null;
let previousScores = {};   // ticker → hype_score, used to compute delta between polls
let wsMode = false;
let spyReturn = null;       // SPY daily % change for Wall Street overlay

// ─── Data Loading ─────────────────────────────────────────────────────────────
async function loadData() {
  const btn = document.getElementById('refresh-btn');
  btn.disabled = true;
  btn.textContent = '⏳ LOADING...';

  try {
    const res = await fetch('/api/hype');
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    renderBanner(data.tickers);
    renderTable(data.tickers);
    renderChart(data.tickers.slice(0, 5));
    renderFadeHistory(data.fade_history);

    document.getElementById('last-updated').textContent =
      'Updated: ' + new Date().toLocaleTimeString();

    // Store scores for delta tracking (second poll in 30s shows delta)
    data.tickers.forEach(t => { previousScores[t.ticker] = t.hype_score; });

    if (wsMode) await loadSpyReturn();
  } catch (err) {
    document.getElementById('table-container').innerHTML =
      `<div class="error">Error: ${err.message}</div>`;
  }

  btn.disabled = false;
  btn.textContent = '↻ REFRESH';
}

// ─── Banner ───────────────────────────────────────────────────────────────────
function renderBanner(tickers) {
  const fades = tickers.filter(t => t.signal === 'FADE');
  const buys  = tickers.filter(t => t.signal === 'DIP_BUY');
  const banner = document.getElementById('banner');
  const text   = document.getElementById('banner-text');

  if (fades.length > 0) {
    const top = fades.sort((a, b) => b.hype_score - a.hype_score)[0];
    banner.className = 'banner-fade';
    text.textContent = `🔴 LIVE FADE: ${top.ticker} (Hype Score ${top.hype_score}) — Contrarian SELL signal`;
  } else if (buys.length > 0) {
    const top = buys.sort((a, b) => a.hype_score - b.hype_score)[0];
    banner.className = 'banner-buy';
    text.textContent = `🟢 DIP BUY: ${top.ticker} (Hype Score ${top.hype_score}) — Contrarian BUY signal`;
  } else {
    banner.className = 'banner-none';
    text.textContent = `🟡 NO EXTREME SIGNALS — Market sentiment within normal range`;
  }
}

// ─── Table ────────────────────────────────────────────────────────────────────
function renderTable(tickers) {
  const html = `
    <table>
      <thead>
        <tr>
          <th>#</th>
          <th>TICKER</th>
          <th>HYPE SCORE</th>
          <th>MENTIONS</th>
          <th>POS RATIO</th>
          <th>SIGNAL</th>
          <th>PRICE</th>
          <th>BACKTEST</th>
        </tr>
      </thead>
      <tbody>
        ${tickers.map((t, i) => {
          const barColor = t.hype_score > 85 ? 'var(--red)' :
                           t.hype_score < 15 ? 'var(--green)' : 'var(--amber)';
          const delta = previousScores[t.ticker] != null
            ? (t.hype_score - previousScores[t.ticker]).toFixed(1)
            : null;
          const deltaStr = delta != null
            ? ` <span style="color:${delta > 0 ? 'var(--red)' : 'var(--green)'};font-size:10px;">${delta > 0 ? '▲' : '▼'}${Math.abs(delta)}</span>`
            : '';

          return `
            <tr>
              <td style="color:var(--muted);">${t.rank}</td>
              <td style="color:var(--amber);font-weight:bold;">${t.ticker}</td>
              <td>
                <div class="score-bar">
                  <div class="bar-bg">
                    <div class="bar-fill" style="width:${t.hype_score}%;background:${barColor};"></div>
                  </div>
                  <span>${t.hype_score}${deltaStr}</span>
                </div>
              </td>
              <td>${t.ape_mentions.toLocaleString()}</td>
              <td>${(t.mention_ratio * 100).toFixed(0)}%</td>
              <td><span class="badge badge-${t.signal}">${t.signal.replace('_', ' ')}</span></td>
              <td>${t.price > 0 ? '$' + t.price.toFixed(2) : '—'}</td>
              <td>
                <button class="btn" style="padding:2px 8px;font-size:10px;"
                  onclick="runBacktestFor('${t.ticker}')">▶</button>
              </td>
            </tr>`;
        }).join('')}
      </tbody>
    </table>`;
  document.getElementById('table-container').innerHTML = html;
}

// ─── Chart ────────────────────────────────────────────────────────────────────
function renderChart(top5) {
  const ctx = document.getElementById('hype-chart').getContext('2d');
  const labels = top5.map(t => t.ticker);
  const scores = top5.map(t => t.hype_score);
  const colors = scores.map(s =>
    s > 85 ? 'rgba(229,62,62,0.8)' :
    s < 15 ? 'rgba(56,161,105,0.8)' : 'rgba(245,166,35,0.8)'
  );

  const datasets = [{
    label: 'Hype Score',
    data: scores,
    backgroundColor: colors,
    borderColor: colors,
    borderWidth: 1,
  }];

  // Wall Street Mode: overlay SPY daily return as a line
  if (wsMode && spyReturn !== null) {
    datasets.push({
      label: 'SPY Day % (×10)',
      data: Array(top5.length).fill(spyReturn * 10), // scale for visibility
      type: 'line',
      borderColor: '#63b3ed',
      backgroundColor: 'transparent',
      borderDash: [4, 4],
      pointRadius: 0,
      borderWidth: 2,
    });
  }

  if (chartInstance) chartInstance.destroy();
  chartInstance = new Chart(ctx, {
    type: 'bar',
    data: { labels, datasets },
    options: {
      responsive: true,
      plugins: {
        legend: { labels: { color: '#e2e8f0', font: { family: 'Courier New', size: 11 } } },
      },
      scales: {
        x: { ticks: { color: '#e2e8f0' }, grid: { color: '#2a2a2a' } },
        y: {
          min: 0, max: 100,
          ticks: { color: '#e2e8f0' },
          grid: { color: '#2a2a2a' },
        },
      },
    },
  });
}

// ─── Wall Street Mode ─────────────────────────────────────────────────────────
function toggleWallStreet() {
  wsMode = document.getElementById('ws-toggle').checked;
  if (wsMode) {
    loadSpyReturn().then(() => {
      // Re-render chart with SPY overlay using current data
      fetch('/api/backtest?symbol=SPY')
        .then(r => r.json())
        .then(d => {
          if (d.forward_return_pct != null) spyReturn = d.forward_return_pct / 5;
          // Re-render chart — grab current ticker names from table
          const rows = document.querySelectorAll('tbody tr');
          const tickers = [...rows].slice(0, 5).map(r => ({
            ticker: r.cells[1].textContent,
            hype_score: parseFloat(r.cells[2].querySelector('span').textContent),
          }));
          renderChart(tickers);
        });
    });
  } else {
    spyReturn = null;
    const rows = document.querySelectorAll('tbody tr');
    const tickers = [...rows].slice(0, 5).map(r => ({
      ticker: r.cells[1].textContent,
      hype_score: parseFloat(r.cells[2].querySelector('span').textContent),
    }));
    renderChart(tickers);
  }
}

async function loadSpyReturn() {
  try {
    const res = await fetch('/api/backtest?symbol=SPY');
    const d = await res.json();
    if (d.forward_return_pct != null) spyReturn = d.forward_return_pct / 5;
  } catch (_) { spyReturn = null; }
}

// ─── Fade History ─────────────────────────────────────────────────────────────
function renderFadeHistory(history) {
  const el = document.getElementById('fade-history');
  if (!history || history.length === 0) {
    el.innerHTML = '<div style="color:var(--muted);font-size:12px;">No fade signals yet.</div>';
    return;
  }

  el.innerHTML = history.map(row => {
    let outcome = '';
    let cls = 'pending';
    if (row.price_5d_later && row.price_at_signal) {
      const ret = ((row.price_5d_later - row.price_at_signal) / row.price_at_signal * 100).toFixed(1);
      if (row.price_5d_later < row.price_at_signal) {
        cls = 'correct';
        outcome = `✓ -${Math.abs(ret)}% (CORRECT)`;
      } else {
        cls = 'incorrect';
        outcome = `✗ +${ret}% (WRONG)`;
      }
    } else {
      outcome = '⏳ Pending 5d';
    }

    return `
      <div class="fade-row">
        <div>
          <div style="font-weight:bold;color:var(--red);">${row.ticker}</div>
          <div style="color:var(--muted);font-size:11px;">${row.date} · Score ${row.hype_score}</div>
        </div>
        <div class="${cls}">${outcome}</div>
      </div>`;
  }).join('');
}

// ─── Backtest ─────────────────────────────────────────────────────────────────
function runBacktest() {
  const sym = document.getElementById('bt-symbol').value.trim().toUpperCase();
  runBacktestFor(sym);
}

function runBacktestFor(symbol) {
  document.getElementById('bt-symbol').value = symbol;
  document.getElementById('bt-result').textContent = 'Loading...';

  fetch(`/api/backtest?symbol=${symbol}`)
    .then(r => r.json())
    .then(d => {
      if (d.error) {
        document.getElementById('bt-result').innerHTML =
          `<span style="color:var(--red);">${d.error}</span>`;
        return;
      }

      const closes = d.closes.map(c => '$' + c.toFixed(2)).join(' → ');
      const ret = d.forward_return_pct;
      const color = ret === null ? 'var(--muted)' : ret < 0 ? 'var(--green)' : 'var(--red)';
      const verdict = ret === null ? 'N/A' :
        ret < 0 ? `${ret.toFixed(1)}% ✓ FADE CONFIRMED` : `+${ret.toFixed(1)}% ✗ FADE WRONG`;

      document.getElementById('bt-result').innerHTML = `
        <div style="margin-bottom:6px;color:var(--amber);">${symbol} — 5-Day Window</div>
        <div style="color:var(--muted);margin-bottom:8px;word-break:break-all;">${closes}</div>
        <div style="color:${color};font-weight:bold;">${verdict}</div>`;
    })
    .catch(err => {
      document.getElementById('bt-result').innerHTML =
        `<span style="color:var(--red);">Error: ${err.message}</span>`;
    });
}

// ─── Init ─────────────────────────────────────────────────────────────────────
loadData();
</script>
</body>
</html>
```

- [ ] **Step 2: Commit**

```bash
git add static/index.html
git commit -m "feat: add Bloomberg-dark frontend with chart, backtest, and Wall St mode"
```

---

### Task 6: README

**Files:**
- Create: `README.md`

- [ ] **Step 1: Create README.md**

```markdown
# RetHype — Retail Hype Fader Dashboard

Contrarian BUY/SELL signals from WSB retail crowd behavior.

## Data Sources

- **ApeWisdom** (no key needed): WSB trending tickers, mention counts, rank
- **Finnhub** (free key): Social sentiment, current price, historical candles

## Setup

### 1. Get Finnhub API Key (free, instant)

Go to https://finnhub.io/register — sign up, copy your key.

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Set environment variable

```bash
export FINNHUB_API_KEY='your_key_here'
```

### 4. Run

```bash
python app.py
```

Open http://localhost:5000

## Signal Logic

| Signal | Condition | Meaning |
|--------|-----------|---------|
| 🔴 FADE | Hype Score > 85 AND sentiment ratio > 70% | Retail euphoria → contrarian SELL |
| 🟢 DIP BUY | Hype Score < 15 AND sentiment ratio < 30% | Retail panic → contrarian BUY |
| 🟡 NO EDGE | All other cases | No extreme sentiment to trade against |

## Hype Score Formula

```
rank_score    = (21 - rank) / 20 × 100
mention_ratio = reddit_positive / (reddit_positive + reddit_negative + 1)
hype_score    = rank_score × 0.6 + mention_ratio × 100 × 0.4
```

## Tests

```bash
pytest tests/ -v
```

## Note

ApeWisdom runs without a key. Finnhub requires the env var — without it, sentiment
and price data will show zeros but the app still runs using ApeWisdom rank only.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add README with setup, signal logic, and formula"
```

---

### Task 7: End-to-End Smoke Test

- [ ] **Step 1: Run full test suite**

```bash
pytest tests/ -v
```

Expected: 12 tests PASS, 0 failures.

- [ ] **Step 2: Start server and verify API**

```bash
python app.py &
sleep 2
curl -s http://localhost:5000/api/hype | python3 -m json.tool | head -40
```

Expected: JSON with `tickers` array (20 items) and `fade_history` array.

- [ ] **Step 3: Verify backtest endpoint**

```bash
curl -s "http://localhost:5000/api/backtest?symbol=AAPL" | python3 -m json.tool
```

Expected: JSON with `symbol`, `closes`, `forward_return_pct`, `fade_correct`.

- [ ] **Step 4: Open in browser and verify UI**

Open http://localhost:5000 and confirm:
- Dark Bloomberg theme loads
- Top banner shows a signal (🔴/🟢/🟡)
- Table shows 20 rows with hype scores and badges
- Chart renders top 5 as bars
- Wall Street Mode toggle shows SPY overlay line when enabled
- Backtest panel responds to ticker input

- [ ] **Step 5: Kill dev server**

```bash
kill %1
```

- [ ] **Step 6: Final commit**

```bash
git add -A
git commit -m "feat: RetHype dashboard complete — hype fader with Bloomberg UI"
```
