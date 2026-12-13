# BTC Trading Engine

Home Assistant app for BTC/EUR market monitoring and **paper trading only**.

## Current status: v0.1.0

- Reads public BTC/EUR OHLC data from Kraken.
- Checks closed 4-hour and daily candles every five minutes by default.
- Calculates EMA20/EMA50/EMA200, RSI14 and MACD.
- Runs a simple long-only signal model.
- Simulates buys and sells in a local SQLite database.
- Includes configurable simulated trading fees, spread, stop-loss and take-profit.
- Does not connect to Coinmerce and cannot submit real orders.

## Important

This is an experimental first version, not a validated trading strategy. The default stop-loss and take-profit values are test parameters, not proven optimal settings. Paper results do not guarantee live results. Do not connect exchange credentials or enable real trading.

The configured starting balance defaults to **EUR 28.93**, the agreed starting value for this pilot. Historical results from the earlier Coinmerce position are kept separate.

## Install

1. In Home Assistant, open **Settings → Apps → App store**.
2. Open the menu and choose **Repositories**.
3. Add: `https://github.com/jcwsanner-netizen/BTC-Trading-Engine`
4. Find **BTC Trading Engine**, install it, and open its Configuration tab.
5. Keep `paper_trading_enabled` set to `true`.
6. Start the app and inspect its log.

The repository is private. Home Assistant must be able to access it through a supported GitHub authentication/repository setup. If the repository does not appear, use the app store's repository error details to diagnose access.

## Initial settings

| Setting | Default |
|---|---:|
| Starting paper balance | EUR 28.93 |
| Poll interval | 300 seconds |
| Simulated fee | 0.25% per trade |
| Estimated spread | 0.10% per trade |
| Stop-loss test parameter | 4% |
| Take-profit test parameter | 8% |

Fees and spread are provisional assumptions and must be checked against the actual venue before any future live-trading evaluation.

## Data and persistence

The app stores its SQLite database and paper position state in its persistent `/data` directory. Removing/reinstalling the app should not normally remove that persistent data, but back it up before major changes.

## Planned next steps

1. Add a proper backtest with historical fee/spread modelling and buy-and-hold comparison.
2. Add Home Assistant MQTT Discovery sensors and a dashboard.
3. Add signal notifications.
4. Validate and improve strategy rules before considering any exchange integration.

## Development

The app is deliberately isolated from Home Assistant's climate, Zigbee and MQTT configuration in this first release. It uses outbound HTTPS to Kraken's public market-data endpoint only.
