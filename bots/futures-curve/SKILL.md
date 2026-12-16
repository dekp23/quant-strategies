---
name: futures-curve
description: Shows the price of each delivery month for oil, gas, metals, grains, softs and CME crypto futures, contango or backwardation, and what rolling a position costs or pays per year. Use when the user asks about the "futures curve", "contango", "roll yield", why USO or UNG lags the oil or gas price, or the cost of holding a commodity.
---

# futures-curve

## What it pulls

Single futures contracts from Yahoo Finance through [yfinance](https://github.com/ranaroussi/yfinance), for example `CLG27.NYM`, for the next 14 months. Free, no key. Only closes of finished sessions are used, all of one day: while the market is open, near months show live prices and far months older ones.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r bots/requirements.txt
python bots/futures-curve/bot.py
python bots/futures-curve/bot.py --roots CL,NG,GC --detail CL
```

Writes `bots/out/futures-curve_<date>.csv`, and adds the day to `bots/out/futures-curve_prices_history.csv`, one line per contract. No free source keeps old curves, so a daily run builds a history worth having.

## Read the report

- **roll_year_pct**: what a long position earns (+) or loses (-) a year if the curve stays as it is, measured about a year out. A short position has the opposite sign.
- **roll_next_pct**: the same for the next delivery month alone. It jumps with seasons, so prefer the year.
- **Large steps**: neighbouring months more than 10% apart are named. Winter gas does that, and so does a wrong Yahoo price.
- **shape**: backwardation pays a long position, contango costs it. Gold is nearly always in contango by about the interest rate.

## Schedule

Daily, 22:00 UTC.

## How the desk uses it

Read it before holding a commodity for months. A trend that earns 10% in a market that costs 15% a year to hold is a loss. It is information, not a signal: the curve usually does move.
