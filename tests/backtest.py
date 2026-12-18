"""Bounded, no-look-ahead comparison using Kraken's currently available history."""

import json
import math
from pathlib import Path

from btc_trading_engine import app


FEE = 0.0025
SPREAD = 0.001
START = 100.0


def execute(account, side, price):
    if side == "BUY" and account["btc"] == 0 and account["cash"] > 1:
        execution = price * (1 + SPREAD)
        fee = account["cash"] * FEE
        account["btc"] = (account["cash"] - fee) / execution
        account["cash"] = 0.0
        account["entry"] = execution
        return
    if side == "SELL" and account["btc"] > 0:
        execution = price * (1 - SPREAD)
        gross = account["btc"] * execution
        account["cash"] += gross - gross * FEE
        account["btc"] = 0.0
        account["entry"] = 0.0


def equity(account, price):
    return account["cash"] + account["btc"] * price


def metrics(account, prices, trades, cash_time, btc_time, regime_stats):
    values = account["values"]
    peak = values[0]
    drawdown = 0.0
    for value in values:
        peak = max(peak, value)
        drawdown = min(drawdown, value / peak - 1)
    returns = [
        values[index] / values[index - 1] - 1
        for index in range(1, len(values))
        if values[index - 1] > 0
    ]
    mean = sum(returns) / len(returns) if returns else 0
    variance = sum((item - mean) ** 2 for item in returns) / len(returns) if returns else 0
    sells = [item["pnl"] for item in trades if item["side"] == "SELL"]
    wins = [item for item in sells if item > 0]
    losses = [item for item in sells if item < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    return {
        "end_equity_eur": round(values[-1], 2),
        "net_return_percent": round((values[-1] / START - 1) * 100, 2),
        "max_drawdown_percent": round(drawdown * 100, 2),
        "sharpe_daily_approx": round((mean / math.sqrt(variance)) * math.sqrt(6 * 365), 3)
        if variance else 0.0,
        "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss else None,
        "buy_count": sum(item["side"] == "BUY" for item in trades),
        "sell_count": sum(item["side"] == "SELL" for item in trades),
        "win_rate_percent": round(len(wins) / len(sells) * 100, 2) if sells else 0.0,
        "average_win_eur": round(sum(wins) / len(wins), 2) if wins else 0.0,
        "average_loss_eur": round(sum(losses) / len(losses), 2) if losses else 0.0,
        "time_in_cash_percent": round(cash_time / len(prices) * 100, 2),
        "time_in_btc_percent": round(btc_time / len(prices) * 100, 2),
        "regime_samples": regime_stats,
    }


def run(strategy, four_hour, daily):
    account = {"cash": START, "btc": 0.0, "entry": 0.0, "values": []}
    trades = []
    cash_time = btc_time = 0
    regime_stats = {"bullish": 0, "bearish": 0, "neutral": 0}
    for index in range(200, len(four_hour)):
        current = four_hour[index]
        daily_closed = [
            item for item in daily
            if app.candle_close_timestamp(item, app.DAILY_INTERVAL_MINUTES)
            <= app.candle_close_timestamp(current, app.FOUR_HOUR_INTERVAL_MINUTES)
        ]
        if len(daily_closed) < 200:
            continue
        f = app.indicators(four_hour[: index + 1])
        d = app.indicators(daily_closed)
        regime, _ = app.determine_regime(f, d)
        regime_stats[regime] += 1
        before = equity(account, f["close"])
        if strategy == "regime_long_cash":
            filters = app.evaluate_filters(f, d, {"cash_eur": account["cash"], "btc": account["btc"]})
            if account["btc"] > 0:
                if f["close"] <= account["entry"] * (1 - 0.04):
                    signal = "SELL"
                elif f["close"] >= account["entry"] * (1 + 0.08):
                    signal = "SELL"
                elif regime == "bearish" or (
                    f["ema20"] < f["ema50"] and f["macd"] < f["macd_signal"]
                ):
                    signal = "SELL"
                else:
                    signal = "HOLD"
            else:
                signal = "BUY" if filters["entry_confirmed"] else "HOLD"
        elif account["btc"] > 0:
            signal = "SELL" if (
                f["close"] <= account["entry"] * 0.96
                or f["close"] >= account["entry"] * 1.08
                or (f["ema20"] < f["ema50"] and f["macd"] < f["macd_signal"])
            ) else "HOLD"
        else:
            signal = "BUY" if (
                d["close"] > d["ema200"] and d["ema50"] > d["ema200"]
                and f["ema20"] > f["ema50"] and f["macd"] > f["macd_signal"]
                and 50 <= f["rsi14"] <= 68
            ) else "HOLD"
        if signal in ("BUY", "SELL"):
            before_btc = account["btc"]
            execute(account, signal, f["close"])
            after = equity(account, f["close"])
            if signal == "SELL":
                trades.append({"side": "SELL", "pnl": after - before})
            else:
                trades.append({"side": "BUY", "pnl": 0.0})
        account["values"].append(equity(account, f["close"]))
        if account["btc"] > 0:
            btc_time += 1
        else:
            cash_time += 1
    return metrics(account, [item["close"] for item in four_hour[200:]], trades, cash_time, btc_time, regime_stats)


def main():
    four_hour = app.fetch_ohlc(app.FOUR_HOUR_INTERVAL_MINUTES)
    daily = app.fetch_ohlc(app.DAILY_INTERVAL_MINUTES)
    regime = run("regime_long_cash", four_hour, daily)
    legacy = run("legacy_long_only", four_hour, daily)
    first = four_hour[200]["close"]
    last = four_hour[-1]["close"]
    buy_price = first * (1 + SPREAD)
    btc = (START - START * FEE) / buy_price
    benchmark = {
        "end_equity_eur": round(btc * last * (1 - SPREAD) * (1 - FEE), 2),
        "net_return_percent": round((btc * last * (1 - SPREAD) * (1 - FEE) / START - 1) * 100, 2),
    }
    result = {
        "data": {"four_hour_candles": len(four_hour), "daily_candles": len(daily)},
        "regime_long_cash": regime,
        "legacy_long_only": legacy,
        "buy_and_hold": benchmark,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
