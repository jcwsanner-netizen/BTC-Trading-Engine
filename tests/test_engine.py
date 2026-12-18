import json
import tempfile
import time
import unittest
from pathlib import Path

from btc_trading_engine import app


def candles(count=200, interval_minutes=240):
    end = int(time.time()) - interval_minutes * 60
    start = end - (count - 1) * interval_minutes * 60
    return [
        {
            "time": start + index * interval_minutes * 60,
            "open": 100.0 + index,
            "high": 101.0 + index,
            "low": 99.0 + index,
            "close": 100.0 + index,
            "volume": 1.0,
        }
        for index in range(count)
    ]


class EngineTests(unittest.TestCase):
    def test_candle_validation_accepts_complete_sequence(self):
        app.validate_candles(candles(), 240)

    def test_candle_validation_rejects_duplicate_timestamp(self):
        data = candles()
        data[50]["time"] = data[49]["time"]
        with self.assertRaisesRegex(RuntimeError, "duplicate"):
            app.validate_candles(data, 240)

    def test_candle_validation_rejects_missing_candle(self):
        data = candles()
        for item in data[50:]:
            item["time"] += 240 * 60
        with self.assertRaisesRegex(RuntimeError, "missing"):
            app.validate_candles(data, 240)

    def test_indicators_and_regime_filters(self):
        data = candles(240)
        result = app.indicators(data)
        self.assertIsNotNone(result["ema200"])
        self.assertIsNotNone(result["rsi14"])
        filters = app.evaluate_filters(
            {
                "close": 110,
                "ema20": 110,
                "ema50": 100,
                "ema200": 90,
                "rsi14": 60,
                "macd": 2,
                "macd_signal": 1,
            },
            {"close": 120, "ema50": 110, "ema200": 100},
            {"cash_eur": 100, "btc": 0},
        )
        self.assertEqual(filters["regime"], "bullish")
        self.assertTrue(filters["entry_confirmed"])
        diagnostics = app.filter_diagnostics(
            filters, "BUY", "BUY bevestigd"
        )
        self.assertEqual(diagnostics["reason_code"], "buy_confirmed")

    def test_bearish_regime_blocks_buy(self):
        four_hour = {
            "close": 80, "ema20": 90, "ema50": 100, "ema200": 110,
            "rsi14": 35, "macd": -2, "macd_signal": -1,
        }
        daily = {"close": 90, "ema50": 100, "ema200": 110}
        filters = app.evaluate_filters(four_hour, daily, {"cash_eur": 100, "btc": 0})
        self.assertEqual(filters["regime"], "bearish")
        signal, reason = app.decide(
            four_hour, daily, {"cash_eur": 100, "btc": 0},
            {"stop_loss_percent": 4, "take_profit_percent": 8},
        )
        self.assertEqual(signal, "HOLD")
        self.assertIn("geen nieuwe long", reason)

    def test_neutral_regime_blocks_buy(self):
        four_hour = {
            "close": 105, "ema20": 101, "ema50": 100, "ema200": 99,
            "rsi14": 55, "macd": 1, "macd_signal": 0.5,
        }
        daily = {"close": 100, "ema50": 99, "ema200": 100}
        filters = app.evaluate_filters(four_hour, daily, {"cash_eur": 100, "btc": 0})
        self.assertEqual(filters["regime"], "neutral")
        signal, reason = app.decide(
            four_hour, daily, {"cash_eur": 100, "btc": 0},
            {"stop_loss_percent": 4, "take_profit_percent": 8},
        )
        self.assertEqual(signal, "HOLD")
        self.assertIn("regime neutraal", reason)

    def test_regime_change_sells_open_position(self):
        old_entry = app.account_entry_price
        app.account_entry_price = lambda: 100.0
        try:
            signal, reason = app.decide(
                {"close": 90, "ema20": 90, "ema50": 100, "ema200": 110,
                 "rsi14": 35, "macd": -2, "macd_signal": -1},
                {"close": 90, "ema50": 100, "ema200": 110},
                {"cash_eur": 0, "btc": 1},
                {"stop_loss_percent": 4, "take_profit_percent": 8},
            )
        finally:
            app.account_entry_price = old_entry
        self.assertEqual(signal, "SELL")
        self.assertIn("stop-loss", reason)

    def test_portfolio_reset_is_one_time_and_starts_at_100(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old_db = app.DB_FILE
            old_position = Path("/data/position.json")
            app.DB_FILE = root / "trading.db"
            try:
                options = {
                    "starting_balance_eur": 100, "starting_cash_eur": 100,
                    "starting_btc": 0, "starting_entry_price_eur": 0,
                    "portfolio_reset_id": "test-reset-v1",
                }
                conn = app.db_connect(options)
                self.assertEqual(tuple(conn.execute(
                    "SELECT cash_eur, btc, initial_eur FROM account"
                ).fetchone()), (100.0, 0.0, 100.0))
                conn.close()
                conn = app.db_connect(options)
                self.assertEqual(conn.execute(
                    "SELECT COUNT(*) FROM metadata WHERE key='portfolio_reset_id'"
                ).fetchone()[0], 1)
            finally:
                app.DB_FILE = old_db

    def test_paper_buy_sell_and_duplicate_buy_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old_db = app.DB_FILE
            old_save_entry = app.save_entry_price
            old_clear_entry = app.clear_entry_price
            try:
                app.DB_FILE = root / "trading.db"
                app.save_entry_price = lambda price, opened_at=None: None
                app.clear_entry_price = lambda: None
                options = {
                    "starting_balance_eur": 100,
                    "starting_cash_eur": 100,
                    "starting_btc": 0,
                    "starting_entry_price_eur": 0,
                }
                conn = app.db_connect(options)
                trade_options = {
                    "trading_fee_percent": 0.25,
                    "estimated_spread_percent": 0.10,
                }
                app.execute_paper_trade(conn, "BUY", 100, "test", trade_options)
                app.execute_paper_trade(conn, "BUY", 100, "duplicate", trade_options)
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0], 1
                )
                app.execute_paper_trade(conn, "SELL", 110, "test", trade_options)
                cash, btc = conn.execute(
                    "SELECT cash_eur, btc FROM account"
                ).fetchone()
                self.assertGreater(cash, 0)
                self.assertEqual(btc, 0)
            finally:
                app.DB_FILE = old_db
                app.save_entry_price = old_save_entry
                app.clear_entry_price = old_clear_entry

    def test_analysis_error_marks_status_degraded(self):
        with tempfile.TemporaryDirectory() as directory:
            old_status = app.STATUS_FILE
            old_latest = dict(app.LATEST_STATUS)
            try:
                app.STATUS_FILE = Path(directory) / "status.json"
                app.LATEST_STATUS.clear()
                app.LATEST_STATUS.update(
                    {"last_successful_analysis_at": app.utc_now(), "signal": "HOLD"}
                )
                app.mark_analysis_error(RuntimeError("test timeout"))
                self.assertEqual(app.LATEST_STATUS["engine_status"], "degraded")
                self.assertFalse(app.LATEST_STATUS["data_valid"])
                self.assertEqual(app.LATEST_STATUS["last_error"], "test timeout")
            finally:
                app.STATUS_FILE = old_status
                app.LATEST_STATUS.clear()
                app.LATEST_STATUS.update(old_latest)


if __name__ == "__main__":
    unittest.main()
