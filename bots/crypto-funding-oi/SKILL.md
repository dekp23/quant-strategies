---
name: crypto-funding-oi
description: Pulls perpetual swap funding rates and open interest for BTC, ETH, SOL and the top 20 USDT perps by volume through ccxt public endpoints and lists funding extremes. Use when the user asks for "funding rates", "open interest", crowded crypto longs or shorts, or perp positioning.
---

# Crypto funding and open interest

## What it pulls

Public (no key) market data of a USDT-margined perpetual swap exchange through [ccxt](https://github.com/ccxt/ccxt): tries Binance USDT-M futures (`https://fapi.binance.com`), then Bybit, then OKX, and uses the first that answers. Tickers, funding rates and open interest.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r bots/requirements.txt
python bots/crypto-funding-oi/bot.py
python bots/crypto-funding-oi/bot.py --exchange okx --top 30
```

Binance and OKX list stock, index and commodity perps too, they are skipped unless you pass `--include-tradfi`. Writes `bots/out/crypto-funding-oi_<date>.csv`.

## Read the report

- **funding_pct**: rate for one funding period of **period_h** hours (8, 4 or 1; a `?` means the exchange did not say and 8 is assumed). Positive means longs pay shorts. **annualized_pct** is that rate times 24 / period_h times 365.
- **open_interest**: value of open contracts in dollars. **oi_to_volume**: open interest divided by 24h volume.
- Extremes table: most negative and most positive funding among every USDT perp with at least $20M daily volume.

## Schedule

Every 8 hours, at 00:05, 08:05 and 16:05 UTC, just after funding is paid.

## How the desk uses it

`market-maker` leans against crowded funding and `head-of-desk` flags a coin where funding and open interest are both at the extreme.
