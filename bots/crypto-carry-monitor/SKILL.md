---
name: crypto-carry-monitor
description: Shows what holding Bitcoin, Ether or Solana and shorting the perpetual future has paid in funding after costs, compared with T-bills. Use when the user asks about "crypto carry", "cash and carry", "funding arbitrage", "basis trade", or a market-neutral crypto yield.
---

# crypto-carry-monitor

## What it pulls

Hourly funding rates of PF_XBTUSD, PF_ETHUSD and PF_SOLUSD from the [Kraken Futures API](https://docs.kraken.com/api-reference/historical-funding-rates/historical-funding-rates), and the 3-month T-bill from FRED. Free, no key. The API only keeps about a year.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r bots/requirements.txt
python bots/crypto-carry-monitor/bot.py
python bots/crypto-carry-monitor/bot.py --coins BTC --cost-bps 120
```

Writes `bots/out/crypto-carry-monitor_<date>.csv`.

## Read the report

- **last_7d, last_30d, last_90d, all_yearly**: funding received by the short side, as a yearly rate.
- **kept_after_cost**: the yearly rate over the whole period after one round trip. The default of 80 bps covers four trades: check your own fees.
- **worst_30d**: the worst month. **hours_negative**: how often the short side had to pay.
- The last lines say whether it beat T-bills.

## Schedule

Weekly.

## How the desk uses it

Information only. One year of data cannot pass the 3-year rule, so it has no verdict. The BIS paper "Crypto carry" (Working Paper 1087) explains why the yield exists: few can supply the other side, because the exchange can fail, and a rally can liquidate the short while the coin sits elsewhere. A US resident may not be allowed to trade every perpetual.
