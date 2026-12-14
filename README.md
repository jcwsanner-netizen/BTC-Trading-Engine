# BTC Trading Engine

Home Assistant OS app for BTC/EUR signal analysis and **paper trading only**.

## Current version: 0.1.3 (pre-installation)

- Reads public BTC/EUR OHLC data from Kraken.
- Checks closed 4-hour and daily candles every five minutes by default.
- Calculates EMA20/EMA50/EMA200, RSI14 and MACD.
- Runs a simple long-only signal model.
- Simulates buys and sells in a local SQLite database.
- Models configurable simulated fees and spread.
- Exposes a read-only local status API on port 8099 for the companion integration.
- Does not connect to Coinmerce and cannot submit real orders.

This is an experimental first version, not a validated trading strategy. The default stop-loss and take-profit values are test parameters, not proven optimal settings. Paper results do not guarantee live results.

The configured starting balance defaults to **EUR 28.93**, the agreed starting value for this pilot. Historical results from the earlier Coinmerce position are kept separate.

## Important: private repository installation

The Home Assistant App Store cannot clone a private GitHub repository unless the Supervisor itself has suitable GitHub credentials. A GitHub token created for ChatGPT or Private HACS is **not automatically available** to the Supervisor.

For this private repository, use the Home Assistant **Local apps** folder instead. This avoids making the repository public and avoids placing a GitHub token inside Home Assistant app configuration.

### Recommended installation from a Windows laptop

1. On the Windows laptop, install Git for Windows or GitHub Desktop and sign in to GitHub.
2. Clone the private repository `jcwsanner-netizen/BTC-Trading-Engine` to the laptop.
3. On Home Assistant OS, install/start the official **Samba share** app if it is not already available.
4. From Windows File Explorer, open the Home Assistant network share using the hostname or IP shown in **Settings → System → Network**.
5. Open the `local_apps` share/folder.
6. Copy only the repository's `btc_trading_engine` folder into `local_apps`. The resulting path must be:
   `local_apps/btc_trading_engine/config.yaml`
7. In Home Assistant, open **Settings → Apps → Install app**, then use the menu to check for updates. The app should appear under **Local apps**.
8. Select **BTC Trading Engine**, install it, and keep `paper_trading_enabled` set to `true`.
9. Start the app and inspect its log.

Do not copy the repository's `custom_components` folder into `local_apps`. That folder is the separate Home Assistant integration and belongs in HACS; it is not the app itself.

### Alternative: Terminal & SSH

Home Assistant's Terminal & SSH app can access the local apps directory at `/local_apps`. If Git is available in that terminal, the repository can be cloned there using an authenticated Git method. Do not paste a personal access token into chat, screenshots, YAML, or a command that will remain in shell history.

## App settings

| Setting | Default |
|---|---:|
| Starting paper balance | EUR 28.93 |
| Poll interval | 300 seconds |
| Simulated fee | 0.25% per trade |
| Estimated spread | 0.10% per trade |
| Stop-loss test parameter | 4% |
| Take-profit test parameter | 8% |
| Paper trading | Enabled |

Fees and spread are provisional assumptions and must be checked against the actual venue before any future live-trading evaluation.

## Companion integration (Private HACS)

The repository also contains a custom integration in `custom_components/btc_trading_engine`. It reads the app's local, read-only HTTP status endpoint and creates Home Assistant sensors.

Install the repository as an **Integration** through Private HACS, restart Home Assistant, then add **BTC Trading Engine** under **Settings → Devices & services → Add integration**.

When prompted, enter the Home Assistant host name or LAN IP address and port `8099`. The app publishes this port on the Home Assistant host. Keep it restricted to your trusted LAN with your network firewall.

The endpoint is read-only and does not accept trading commands or expose exchange credentials.

## Data and persistence

The app stores its SQLite database and paper position state in its persistent `/data` directory. Back up Home Assistant before installation and before major updates.

## Next development steps

1. Validate the strategy with a proper backtest, including fees/spread and buy-and-hold comparison.
2. Improve signal and order simulation logic.
3. Add a dashboard and signal notifications.
4. Only after extensive paper testing, evaluate whether exchange connectivity is appropriate. No live trading is included in this project.

## Architecture

The app is isolated in its own Home Assistant container. It uses outbound HTTPS to Kraken's public market-data endpoint and exposes a read-only status endpoint to the companion integration. It does not need access to Home Assistant climate, Zigbee, MQTT, or other existing automations.
