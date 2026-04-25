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
