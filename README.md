# BTC Trading Engine

Home Assistant OS app for BTC/EUR signal analysis and **paper trading only**.

## Current version: 0.1.8

Kraken public BTC/EUR market data, 4-hour and daily closed candles, EMA20/EMA50/EMA200, RSI14 and MACD. Long-only paper trading with simulated fees and spread. Read-only status API on host port 8100. No Coinmerce connection and no real orders.

Experimental strategy; parameters are not validated and paper results do not guarantee live results.

The status API also exposes structured filter diagnostics, candle open/close
timestamps, data validity, data age, and a degraded status with the last
analysis error when a cycle cannot be completed. Existing `closed_*_candle_at`
fields remain as candle-open timestamps for compatibility; use the corresponding
`*_closed_at` fields for actual close times.

## Install and update

Add this public repository in Home Assistant under **Settings → Apps → App Store menu → Repositories**:
https://github.com/jcwsanner-netizen/BTC-Trading-Engine

Supervisor manages updates. Refresh the repository and install the offered app version. A Local apps copy is not linked to GitHub.

## Paper starting position (0.1.6)

New measurement period from the Coinmerce snapshot supplied on 2026-12-16:
- BTC: 0.00065007
- Cash: EUR 0.00
- Starting equity: EUR 26.15
- Reference price: EUR 40,226.44 per BTC (EUR 26.15 divided by 0.00065007 BTC)
- Stop-loss: 4%; take-profit: 8%
- Paper trading enabled

The Coinmerce GAK of EUR 81,687.03 is historical acquisition-cost information and is not used as the new strategy reference price.

### Safe migration from 0.1.5

Version 0.1.5 immediately simulated a stop-loss sale after seeding the BTC position. Version 0.1.6 recognizes only that specific recovery state: approximately EUR 25.96 cash, zero BTC, EUR 28.93 initial equity, and exactly one SELL trade. It backs up the SQLite database and position file before resetting the active paper account to the new Coinmerce snapshot. The previous simulated sale remains in the backup; it is removed from the active measurement period. This one-time recovery uses the approved snapshot values directly, even if Supervisor retains older app options.

Other accounts are not automatically reset.

## Companion HACS integration

The separate BTC Trading Engine Integration reads the app's read-only API. Configure it with the Home Assistant LAN IP and port 8100. The API does not accept trading commands or expose exchange credentials.

## Data

SQLite and position state are stored in the persistent /data directory. Do not uninstall the app or delete its data to update it. Back up Home Assistant before major updates.
