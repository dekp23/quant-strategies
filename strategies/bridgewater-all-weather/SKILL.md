---
name: bridgewater-all-weather
description: Bridgewater's All Weather idea built from ETFs, the same risk in each of four growth and inflation environments. Use when the user asks for a risk parity or all-weather portfolio and what to hold today.
---

# bridgewater-all-weather

## Who runs it

Bridgewater Associates.

## In their own words

> "It is as simple as holding four different portfolios each with the same risk"
> Bridgewater Associates, [The All Weather Story](https://www.bridgewater.com/resources/all-weather-story.pdf)

## The rules

1. Four environments relative to expectations: growth rising, growth falling, inflation rising, inflation falling. Each gets the same share of risk, not the same share of capital.
2. Asset map (read from the paper's diagram): rising growth = equities, commodities, corporate credit, EM credit; falling growth = nominal bonds, inflation-linked bonds; rising inflation = inflation-linked bonds, commodities, EM credit; falling inflation = equities, nominal bonds.
3. Our choices, because the paper gives no weights, window or rebalance rule: inside an environment, inverse-volatility weights (one year of daily returns); across the four environment sleeves, equal risk contribution from their one-year covariance; monthly rebalance; unlevered by default (`--target-vol 0.10` levers it, financed at the risk-free rate).
4. ETF map: SPY equities, DBC commodities, LQD corporate credit, EMB EM credit, IEF and TLT nominal bonds, TIP inflation-linked bonds.

## Data

yfinance adjusted prices of SPY, DBC, LQD, EMB, IEF, TLT, TIP; Ken French monthly RF.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/bridgewater-all-weather/strategy.py
```

## Read the output

Table against a 60/40 SPY/IEF portfolio, then today's target weights and the capital share of each environment sleeve.

## Pass test

The script prints one `VERDICT` line and writes `strategies/out/bridgewater-all-weather_verdict.json`. The test uses only the years after the source was published (2012), net of costs, trading one day after the signal. PASS needs a t-stat of 2 or more on the alpha of the strategy against 60/40 SPY/IEF and at least 3 years. Copy the verdict, do not replace it with a judgement.

## Known limits

- The weights, windows and ETFs are choices made in this repo, after seeing the data. Only the four-environment structure is Bridgewater's.
- Unlevered it is mostly bonds, so it is exposed to rising rates.

## Source

Bridgewater Associates, "The All Weather Story", January 2012. https://www.bridgewater.com/resources/all-weather-story.pdf
