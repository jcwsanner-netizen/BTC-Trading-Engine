# BTC Trading Engine

Home Assistant OS app for BTC/EUR signal analysis and **paper trading only**.

## Current version: 0.2.1

Kraken public BTC/EUR market data, 4-hour and daily closed candles, EMA20/EMA50/EMA200, RSI14 and MACD. Regime-dependent long/cash paper trading with simulated fees and spread. Read-only status API on host port 8100. No Coinmerce connection and no real orders.

Experimental strategy; parameters are not validated and paper results do not guarantee live results.

The status API also exposes structured filter diagnostics, candle open/close
timestamps, data validity, data age, and a degraded status with the last
analysis error when a cycle cannot be completed. Existing `closed_*_candle_at`
fields remain as candle-open timestamps for compatibility; use the corresponding
`*_closed_at` fields for actual close times.

## Regime strategy

- **Bullish:** daily close and EMA50 are above EMA200, with 4-hour EMA20 above
  EMA50 and MACD above its signal. A BUY additionally requires RSI14 between
  45 and 70.
- **Bearish:** daily close and EMA50 are below EMA200, or the daily trend is
  below EMA200 with confirmed 4-hour downside momentum. No new long is opened.
- **Neutral:** all other conditions. The engine stays in cash and avoids
  trading noise.

An open long exits on the existing 4% stop-loss, 8% take-profit, a bearish
regime, or confirmed 4-hour momentum reversal. There are no shorts or leverage.
Version 0.2.1 performs the approved one-time reset to a €100 cash-only paper
portfolio, records a reset marker in SQLite, and never reseeds it on restart.

## Install and update

Add this public repository in Home Assistant under **Settings → Apps → App Store menu → Repositories**:
https://github.com/jcwsanner-netizen/BTC-Trading-Engine

Supervisor manages updates. Refresh the repository and install the offered app version. A Local apps copy is not linked to GitHub.

## Paper portfolio

The approved 0.2.0 measurement period starts with €100.00 cash, 0 BTC, no
open position, no trades, and paper trading enabled. The one-time migration
backs up the previous SQLite database and position file under `/data/backups`,
deletes the active simulated trades/snapshots, and stores a reset marker so
restarts cannot add another €100.

## Companion HACS integration

The separate BTC Trading Engine Integration reads the app's read-only API. Configure it with the Home Assistant LAN IP and port 8100. The API does not accept trading commands or expose exchange credentials.

## Data

SQLite and position state are stored in the persistent /data directory. Do not uninstall the app or delete its data to update it. Back up Home Assistant before major updates.
