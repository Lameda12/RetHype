# RetHype — Retail Hype Fader Dashboard

Contrarian BUY/SELL signals from WSB retail crowd behavior.

## Data Sources

- **ApeWisdom** (no key): WSB trending tickers, mention counts, rank
- **Finnhub** (free key): Social sentiment, current price, historical candles

## Setup

### 1. Get Finnhub API Key (free, instant)

https://finnhub.io/register — sign up, copy key.

### 2. Install

```bash
pip install -r requirements.txt
```

### 3. Set key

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
| 🔴 FADE | Hype Score > 85 AND pos ratio > 70% | Retail euphoria → contrarian SELL |
| 🟢 DIP BUY | Hype Score < 15 AND pos ratio < 30% | Retail panic → contrarian BUY |
| 🟡 NO EDGE | All other cases | No extreme to trade against |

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

No Finnhub key → sentiment and price show zeros, app still runs on ApeWisdom rank only.

---

## Status

### Done ✅
- ApeWisdom fetch — top 20 WSB trending tickers, no key required
- Finnhub enrichment — social sentiment + current price per ticker
- Hype Score engine — rank + sentiment weighted formula
- Contrarian signal logic — FADE / DIP BUY / NO EDGE
- SQLite signal history — persists every extreme signal with timestamp and entry price
- Flask backend — `/api/hype` and `/api/backtest` endpoints
- Bloomberg-dark UI — table with hype bars, color-coded signal badges, live banner
- Chart — top 5 hype scores as bars, color-coded by signal threshold
- Wall Street Mode toggle — overlays SPY 5-day return on chart
- 5-day backtest panel — per-ticker price history + forward return verdict
- Last 3 Fade Signals panel — shows whether each fade signal was correct
- 12/12 unit tests passing

### Left / Nice to Have 🔲
- Auto-refresh every 30s (currently manual ↻ button only)
- Hype score delta chart — two fetches 30s apart showing momentum shift
- `price_5d_later` backfill — currently NULL until manually triggered; need a scheduler or cron to backfill after 5 trading days
- Favicon (currently 404)
- Production WSGI (gunicorn) — Flask dev server only right now
- Deploy to Fly.io / Railway for always-on access
