#!/usr/bin/env python3
"""BTC/EUR signal monitor and paper trader. This app never submits real orders."""

import json
import logging
import threading
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OPTIONS_FILE = Path("/data/options.json")
DB_FILE = Path("/data/trading.db")
KRAKEN_OHLC_URL = "https://api.kraken.com/0/public/OHLC"
LOG = logging.getLogger("btc_trading_engine")
STATUS_FILE = Path("/data/status.json")
LATEST_STATUS = {}
STATUS_LOCK = threading.Lock()


class StatusHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/api/status":
            self.send_error(404)
            return
        with STATUS_LOCK:
            payload = json.dumps(LATEST_STATUS or {"state": "starting"}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, fmt, *args):
        LOG.debug("HTTP: " + fmt, *args)


def start_status_server():
    server = ThreadingHTTPServer(("0.0.0.0", 8099), StatusHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    LOG.info("Read-only status API listening on port 8099.")


def load_options():
    defaults = {
        "starting_balance_eur": 28.93,
        "starting_cash_eur": 0.0,
        "starting_btc": 0.00065007,
        "starting_entry_price_eur": 44502.90,
        "starting_position_opened_at": "2026-12-13T00:00:00+00:00",
        "poll_seconds": 300,
        "trading_fee_percent": 0.25,
        "estimated_spread_percent": 0.10,
        "stop_loss_percent": 4.0,
        "take_profit_percent": 8.0,
        "paper_trading_enabled": True,
    }
    try:
        with OPTIONS_FILE.open("r", encoding="utf-8") as handle:
            supplied = json.load(handle)
        defaults.update(supplied)
    except FileNotFoundError:
        LOG.warning("Options file not found; using built-in defaults.")
    return defaults


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def db_connect(options):
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS account (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            cash_eur REAL NOT NULL,
            btc REAL NOT NULL DEFAULT 0,
            initial_eur REAL NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            side TEXT NOT NULL,
            price REAL NOT NULL,
            btc REAL NOT NULL,
            fee_eur REAL NOT NULL,
            reason TEXT NOT NULL,
            cash_after REAL NOT NULL,
            btc_after REAL NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            price REAL NOT NULL,
            signal TEXT NOT NULL,
            reason TEXT NOT NULL,
            equity_eur REAL,
            cash_eur REAL,
            btc REAL
        )
    """)
    start_equity = float(options["starting_balance_eur"])
    start_cash = float(options.get("starting_cash_eur", 0.0))
    start_btc = float(options.get("starting_btc", 0.0))
    start_entry = float(options.get("starting_entry_price_eur", 0.0))
    row = conn.execute("SELECT * FROM account WHERE id=1").fetchone()

    def backup_existing_state():
        import shutil
        backup_dir = Path("/data/backups")
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_conn = sqlite3.connect(backup_dir / f"trading-before-btc-seed-{stamp}.db")
        try:
            conn.backup(backup_conn)
        finally:
            backup_conn.close()
        position_file = Path("/data/position.json")
        if position_file.exists():
            shutil.copy2(position_file, backup_dir / f"position-before-btc-seed-{stamp}.json")
        LOG.warning("Paper-account backup created in %s", backup_dir)

    if start_btc > 0 and start_entry <= 0:
        raise RuntimeError("starting_entry_price_eur must be positive when starting_btc is configured")

    if row is None:
        conn.execute(
            "INSERT INTO account(id,cash_eur,btc,initial_eur,updated_at) VALUES(1,?,?,?,?)",
            (start_cash, start_btc, start_equity, utc_now()),
        )
        if start_btc > 0:
            save_entry_price(start_entry, options.get("starting_position_opened_at") or utc_now())
        LOG.info("Initialized paper account with %.8f BTC and EUR %.2f cash.", start_btc, start_cash)
    elif (
        # Version 0.1.5 seeded the original €28.93 cash account, then the
        # first cycle immediately stop-sold the seeded BTC. Recognize only
        # that exact one-SELL migration outcome; preserve a full backup first.
        abs(float(row["cash_eur"]) - 25.96) < 0.10
        and abs(float(row["btc"])) < 0.0000000001
        and abs(float(row["initial_eur"]) - 28.93) < 0.000001
        and conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 1
        and conn.execute("SELECT side FROM trades ORDER BY id DESC LIMIT 1").fetchone()[0] == "SELL"
    ):
        backup_existing_state()
        # Use the exact snapshot approved for this one-time recovery. Supervisor may
        # retain older app options across upgrades, so do not rely on stale option values.
        recovery_cash = 0.0
        recovery_btc = 0.00065007
        recovery_equity = 26.15
        recovery_entry = 40226.44
        recovery_opened_at = "2026-12-16T18:43:00+01:00"
        conn.execute(
            "UPDATE account SET cash_eur=?, btc=?, initial_eur=?, updated_at=? WHERE id=1",
            (recovery_cash, recovery_btc, recovery_equity, utc_now()),
        )
        save_entry_price(recovery_entry, recovery_opened_at)
        # Reset the paper measurement period; the prior automatic SELL is preserved in the backup.
        conn.execute("DELETE FROM trades")
        conn.execute("DELETE FROM snapshots")
        LOG.warning(
            "Reset paper account from the version 0.1.5 initial stop-loss to the new Coinmerce snapshot: %.8f BTC, EUR %.2f equity.",
            recovery_btc, recovery_equity
        )
    elif (
        abs(float(row["cash_eur"]) - start_equity) < 0.000001
        and abs(float(row["btc"])) < 0.0000000001
        and abs(float(row["initial_eur"]) - start_equity) < 0.000001
        and conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0
    ):
        backup_existing_state()
        conn.execute(
            "UPDATE account SET cash_eur=?, btc=?, initial_eur=?, updated_at=? WHERE id=1",
            (start_cash, start_btc, start_equity, utc_now()),
        )
        if start_btc > 0:
            save_entry_price(start_entry, options.get("starting_position_opened_at") or utc_now())
        else:
            clear_entry_price()
        conn.execute("DELETE FROM snapshots")
        LOG.warning("Migrated untouched default paper account to configured BTC opening position.")
    conn.commit()
    return conn


def fetch_ohlc(interval):
    query = urllib.parse.urlencode({"pair": "XBTEUR", "interval": interval})
    request = urllib.request.Request(
        f"{KRAKEN_OHLC_URL}?{query}",
        headers={"User-Agent": "BTC-Trading-Engine/0.1.0"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if payload.get("error"):
        raise RuntimeError("Kraken API error: " + ", ".join(payload["error"]))
    result = payload["result"]
    pair_key = next(key for key in result if key != "last")
    candles = result[pair_key]
    # Kraken includes the currently forming candle as its final row; exclude it.
    if len(candles) > 1:
        candles = candles[:-1]
    return [
        {
            "time": int(row[0]),
            "open": float(row[1]),
            "high": float(row[2]),
            "low": float(row[3]),
            "close": float(row[4]),
            "volume": float(row[6]),
        }
        for row in candles
    ]


def ema(values, period):
    if len(values) < period:
        return None
    multiplier = 2.0 / (period + 1)
    value = sum(values[:period]) / period
    for item in values[period:]:
        value = (item - value) * multiplier + value
    return value


def rsi(values, period=14):
    if len(values) <= period:
        return None
    gains = []
    losses = []
    for previous, current in zip(values[:-1], values[1:]):
        change = current - previous
        gains.append(max(change, 0.0))
        losses.append(max(-change, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for gain, loss in zip(gains[period:], losses[period:]):
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
    if avg_loss == 0:
        return 100.0
    return 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))


def indicators(candles):
    closes = [c["close"] for c in candles]
    if len(closes) < 200:
        raise RuntimeError(f"Not enough closed candles for EMA200: {len(closes)}/200")
    fast = ema(closes, 20)
    medium = ema(closes, 50)
    slow = ema(closes, 200)
    macd_line = ema(closes, 12) - ema(closes, 26)
    # Signal-line approximation calculated from the MACD history.
    macd_history = []
    for end in range(35, len(closes) + 1):
        segment = closes[:end]
        macd_history.append(ema(segment, 12) - ema(segment, 26))
    macd_signal = ema(macd_history, 9) if len(macd_history) >= 9 else None
    return {
        "close": closes[-1],
        "ema20": fast,
        "ema50": medium,
        "ema200": slow,
        "rsi14": rsi(closes),
        "macd": macd_line,
        "macd_signal": macd_signal,
    }


def decide(four_hour, daily, account, options, last_candle_time):
    price = four_hour["close"]
    position = float(account["btc"])
    cash = float(account["cash_eur"])
    fee = float(options["trading_fee_percent"]) / 100.0
    spread = float(options["estimated_spread_percent"]) / 100.0
    stop = float(options["stop_loss_percent"]) / 100.0
    target = float(options["take_profit_percent"]) / 100.0

    if position > 0:
        entry = account_entry_price()
        # The entry price is stored separately in the state file.
        if entry and price <= entry * (1.0 - stop):
            return "SELL", "Stop-loss geraakt op basis van de ingestelde paper-drempel."
        if entry and price >= entry * (1.0 + target):
            return "SELL", "Winstdoel geraakt op basis van de ingestelde paper-drempel."
        if four_hour["ema20"] < four_hour["ema50"] and four_hour["macd"] < four_hour["macd_signal"]:
            return "SELL", "4-uurs momentum/trend is neerwaarts gedraaid."
        return "HOLD", "Positie open; geen verkoopsignaal."

    trend_ok = daily["close"] > daily["ema200"] and daily["ema50"] > daily["ema200"]
    momentum_ok = (
        four_hour["ema20"] > four_hour["ema50"]
        and four_hour["macd_signal"] is not None
        and four_hour["macd"] > four_hour["macd_signal"]
        and four_hour["rsi14"] is not None
        and 50 <= four_hour["rsi14"] <= 68
    )
    if trend_ok and momentum_ok and cash > 1:
        return "BUY", "Dagtrend positief en 4-uurs momentum bevestigd."
    return "HOLD", "Geen volledige combinatie van trend- en momentumfilters."


def account_entry_price():
    try:
        state = json.loads(Path("/data/position.json").read_text(encoding="utf-8"))
        return float(state.get("entry_price", 0))
    except (FileNotFoundError, ValueError, TypeError):
        return 0.0


def save_entry_price(price, opened_at=None):
    Path("/data/position.json").write_text(
        json.dumps({"entry_price": price, "opened_at": opened_at or utc_now()}, indent=2),
        encoding="utf-8",
    )


def clear_entry_price():
    try:
        Path("/data/position.json").unlink()
    except FileNotFoundError:
        pass


def execute_paper_trade(conn, side, price, reason, options):
    account = conn.execute("SELECT * FROM account WHERE id=1").fetchone()
    fee_rate = float(options["trading_fee_percent"]) / 100.0
    spread_rate = float(options["estimated_spread_percent"]) / 100.0
    if side == "BUY" and account["btc"] <= 0:
        execution_price = price * (1.0 + spread_rate)
        spend = float(account["cash_eur"])
        fee_eur = spend * fee_rate
        btc = max(0.0, (spend - fee_eur) / execution_price)
        cash = 0.0
        conn.execute(
            "UPDATE account SET cash_eur=?, btc=?, updated_at=? WHERE id=1",
            (cash, btc, utc_now()),
        )
        conn.execute(
            "INSERT INTO trades(timestamp,side,price,btc,fee_eur,reason,cash_after,btc_after) VALUES(?,?,?,?,?,?,?,?)",
            (utc_now(), side, execution_price, btc, fee_eur, reason, cash, btc),
        )
        save_entry_price(execution_price)
        LOG.warning("PAPER BUY: %.8f BTC at EUR %.2f; fee EUR %.4f", btc, execution_price, fee_eur)
    elif side == "SELL" and account["btc"] > 0:
        execution_price = price * (1.0 - spread_rate)
        gross = float(account["btc"]) * execution_price
        fee_eur = gross * fee_rate
        proceeds = gross - fee_eur
        cash = float(account["cash_eur"]) + proceeds
        conn.execute(
            "UPDATE account SET cash_eur=?, btc=0, updated_at=? WHERE id=1",
            (cash, utc_now()),
        )
        conn.execute(
            "INSERT INTO trades(timestamp,side,price,btc,fee_eur,reason,cash_after,btc_after) VALUES(?,?,?,?,?,?,?,?)",
            (utc_now(), side, execution_price, float(account["btc"]), fee_eur, reason, cash, 0.0),
        )
        clear_entry_price()
        LOG.warning("PAPER SELL: proceeds EUR %.2f; fee EUR %.4f", proceeds, fee_eur)
    conn.commit()


def run_cycle(conn, options):
    candles_4h = fetch_ohlc(240)
    candles_1d = fetch_ohlc(1440)
    ind_4h = indicators(candles_4h)
    ind_1d = indicators(candles_1d)
    account = conn.execute("SELECT * FROM account WHERE id=1").fetchone()
    signal, reason = decide(ind_4h, ind_1d, account, options, candles_4h[-1]["time"])
    price = ind_4h["close"]

    if options.get("paper_trading_enabled", True) and signal in ("BUY", "SELL"):
        execute_paper_trade(conn, signal, price, reason, options)

    account = conn.execute("SELECT * FROM account WHERE id=1").fetchone()
    equity = float(account["cash_eur"]) + float(account["btc"]) * price
    conn.execute(
        "INSERT INTO snapshots(timestamp,price,signal,reason,equity_eur,cash_eur,btc) VALUES(?,?,?,?,?,?,?)",
        (utc_now(), price, signal, reason, equity, account["cash_eur"], account["btc"]),
    )
    conn.commit()
    pnl = equity - float(account["initial_eur"])
    pnl_pct = (pnl / float(account["initial_eur"]) * 100.0) if account["initial_eur"] else 0
    daily_trend_ok = ind_1d["close"] > ind_1d["ema200"] and ind_1d["ema50"] > ind_1d["ema200"]
    four_hour_momentum_ok = (
        ind_4h["ema20"] > ind_4h["ema50"]
        and ind_4h["macd_signal"] is not None
        and ind_4h["macd"] > ind_4h["macd_signal"]
        and ind_4h["rsi14"] is not None
        and 50 <= ind_4h["rsi14"] <= 68
    )
    last_trade = conn.execute("SELECT timestamp,side,price,btc,fee_eur,reason FROM trades ORDER BY id DESC LIMIT 1").fetchone()
    last_signal = conn.execute("SELECT timestamp,signal,reason FROM snapshots WHERE signal IN ('BUY','SELL') ORDER BY id DESC LIMIT 1").fetchone()
    status = {
        "state": "running", "updated_at": utc_now(), "last_analysis_at": utc_now(),
        "pair": "BTC/EUR", "price_eur": round(price, 2), "signal": signal, "reason": reason,
        "signal_filters": {"daily_trend_ok": bool(daily_trend_ok), "four_hour_momentum_ok": bool(four_hour_momentum_ok),
                           "has_cash_for_buy": float(account["cash_eur"]) > 1, "has_btc_for_sell": float(account["btc"]) > 0},
        "four_hour": {"close": round(ind_4h["close"], 2), "ema20": round(ind_4h["ema20"], 2),
                      "ema50": round(ind_4h["ema50"], 2), "ema200": round(ind_4h["ema200"], 2),
                      "rsi14": round(ind_4h["rsi14"], 2) if ind_4h["rsi14"] is not None else None,
                      "macd": round(ind_4h["macd"], 4),
                      "macd_signal": round(ind_4h["macd_signal"], 4) if ind_4h["macd_signal"] is not None else None},
        "daily": {"close": round(ind_1d["close"], 2), "ema50": round(ind_1d["ema50"], 2),
                  "ema200": round(ind_1d["ema200"], 2), "trend_ok": bool(daily_trend_ok)},
        "last_signal_at": last_signal["timestamp"] if last_signal else None,
        "last_signal": last_signal["signal"] if last_signal else None,
        "last_signal_reason": last_signal["reason"] if last_signal else None,
        "last_trade": dict(last_trade) if last_trade else None,
        "cash_eur": round(float(account["cash_eur"]), 2), "btc": round(float(account["btc"]), 10),
        "equity_eur": round(equity, 2), "pnl_eur": round(pnl, 2), "pnl_percent": round(pnl_pct, 2),
        "paper_trading": bool(options.get("paper_trading_enabled", True)),
        "poll_seconds": max(60, int(options.get("poll_seconds", 300))),
        "closed_4h_candle_at": datetime.fromtimestamp(candles_4h[-1]["time"], timezone.utc).isoformat(),
        "closed_daily_candle_at": datetime.fromtimestamp(candles_1d[-1]["time"], timezone.utc).isoformat(),
    }
    with STATUS_LOCK:
        LATEST_STATUS.clear()
        LATEST_STATUS.update(status)
    STATUS_FILE.write_text(json.dumps(status, indent=2), encoding="utf-8")
    LOG.info(
        "BTC/EUR %.2f | signal=%s | RSI14=%.1f | EMA20=%.2f EMA50=%.2f EMA200=%.2f | equity=EUR %.2f | P/L=%+.2f (%+.2f%%) | %s",
        price, signal, ind_4h["rsi14"], ind_4h["ema20"], ind_4h["ema50"], ind_4h["ema200"],
        equity, pnl, pnl_pct, reason,
    )


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    LOG.info("Starting BTC Trading Engine v0.1.7 (PAPER TRADING ONLY).")
    options = load_options()
    conn = db_connect(options)
    start_status_server()
    while True:
        options = load_options()
        try:
            run_cycle(conn, options)
        except Exception as exc:
            LOG.exception("Analysis cycle failed: %s", exc)
        delay = max(60, int(options.get("poll_seconds", 300)))
        time.sleep(delay)


if __name__ == "__main__":
    main()
