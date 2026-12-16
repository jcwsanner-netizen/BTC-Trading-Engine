# BTC Trading Engine

Home Assistant OS app for BTC/EUR signal analysis and **paper trading only**.

## Current version: 0.1.5

- Reads public BTC/EUR market data from Kraken.
- Analyses closed 4-hour and daily candles every five minutes by default.
- Calculates EMA20/EMA50/EMA200, RSI14 and MACD.
- Simulates long-only buys and sells in a local SQLite database.
- Models configurable simulated fees and spread.
- Exposes a read-only status API on host port 8100.
- Does not connect to Coinmerce and cannot submit real orders.

This is an experimental strategy, not a validated trading system. Stop-loss and take-profit values are provisional test parameters. Paper results do not guarantee live results.

## Install from the Home Assistant App Store

This repository is public and has a Home Assistant app repository manifest (repository.yaml) at its root.

1. In Home Assistant, open **Settings → Apps**.
2. Open the App Store menu and choose **Repositories** (wording may vary by version).
3. Add this repository URL: https://github.com/jcwsanner-netizen/BTC-Trading-Engine
4. Refresh the repositories/App Store.
5. Find **BTC Trading Engine** from this repository and install it.
6. Keep paper_trading_enabled set to true, start the app, and check its log.

Add the repository root URL above, not the btc_trading_engine subfolder URL.

## Updates

When installed from this GitHub app repository, updates are managed by Home Assistant Supervisor:

1. A new release is committed to the main branch with an increased version value in btc_trading_engine/config.yaml.
2. Refresh/check the App Store repositories in Home Assistant.
3. Open BTC Trading Engine and install the offered update.

The app deliberately does not download or replace its own code. Supervisor manages the app image and update lifecycle.

**Local apps are different:** a folder copied into the Home Assistant local_apps directory is not linked to GitHub. Refreshing the App Store will not update that local copy. It must be updated manually or carefully migrated to the repository installation.

## Important: existing installation and paper-account data

The app stores its SQLite database and paper position state in its persistent /data directory. Do not uninstall the current app, delete its data, or remove its Local apps folder as part of switching installation sources until a full backup including app data has been made and verified.

If the current installation is listed under Local apps, first make a Home Assistant backup that includes the app data. Then confirm the repository version is visible in the App Store. Do not run two copies of the trading engine against the same API port. The safe migration procedure depends on the current installation source and whether Supervisor preserves its data directory; verify this before removing or replacing anything.

## Configured paper starting position

For a fresh database, the configured initial account is:
- Starting equity: EUR 28.93
- Starting cash: EUR 0.00
- Starting BTC: 0.00065007 BTC
- Simulated opening price: EUR 44,502.90
- Opening timestamp: 2026-12-13

The simulated opening price is derived from the agreed starting position value divided by the BTC quantity. It is not the Coinmerce average purchase price (GAK). Version 0.1.5 only migrates the untouched original default cash-only account when it has no paper trades, and makes a database backup first.

## App settings

| Setting | Default |
|---|---:|
| Starting equity | EUR 28.93 |
| Starting cash | EUR 0.00 |
| Starting BTC | 0.00065007 |
| Poll interval | 300 seconds |
| Simulated fee | 0.25% per trade |
| Estimated spread | 0.10% per trade |
| Stop-loss test parameter | 4% |
| Take-profit test parameter | 8% |
| Paper trading | Enabled |

Fees and spread are provisional assumptions and must be checked against the actual venue before any future live-trading evaluation.

## Companion integration (HACS)

The repository also contains a custom integration in custom_components/btc_trading_engine. It reads the app's local, read-only HTTP status endpoint and creates Home Assistant sensors.

Install the separate **BTC Trading Engine Integration** repository through HACS, restart Home Assistant, then add **BTC Trading Engine** under **Settings → Devices & services → Add integration**. Configure it with the Home Assistant host LAN IP and port 8100. Keep the endpoint restricted to your trusted LAN.

The endpoint is read-only and does not accept trading commands or expose exchange credentials.

## Data and architecture

The app stores its SQLite database and paper position state in its persistent /data directory. Back up Home Assistant before installation and major updates. The app runs in its own container, uses outbound HTTPS to Kraken public market data, and does not need access to climate, Zigbee, MQTT, or other Home Assistant automations.
