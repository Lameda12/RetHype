import os
from flask import Flask, jsonify, request, send_from_directory, g
from flask_cors import CORS

import hype
import db as database

app = Flask(__name__, static_folder=os.path.join(os.path.dirname(__file__), "static"))
CORS(app)

# Ensure DB schema exists (safe to call multiple times)
with database.get_connection() as _init_conn:
    database.init_db(_init_conn)


def get_db():
    """Return a per-request SQLite connection stored on Flask's g object."""
    if "db" not in g:
        g.db = database.get_connection()
    return g.db


@app.teardown_appcontext
def close_db(exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/hype")
def get_hype():
    """
    Returns top 20 tickers with hype scores and signals.
    Persists FADE/DIP_BUY signals to SQLite for history tracking.
    """
    conn = get_db()
    tickers = hype.build_hype_list()

    for item in tickers:
        if item["signal"] in ("FADE", "DIP_BUY"):
            database.insert_signal(
                conn,
                ticker=item["ticker"],
                hype_score=item["hype_score"],
                sentiment=item["mention_ratio"],
                signal=item["signal"],
                price=item["price"],
            )

    fade_history = database.get_last_fade_signals(conn, n=3)

    return jsonify({
        "tickers": tickers,
        "fade_history": fade_history,
    })


@app.route("/api/backtest")
def backtest():
    """
    Returns last 5 daily closes and forward return for a symbol.
    Negative return after FADE = signal was correct.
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
        "fade_correct": forward_return < 0,
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"RetHype running at http://localhost:{port}")
    print(f"FINNHUB_API_KEY: {'SET' if os.environ.get('FINNHUB_API_KEY') else 'NOT SET — Finnhub data disabled'}")
    app.run(debug=True, port=port)
