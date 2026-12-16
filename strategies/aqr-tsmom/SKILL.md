---
name: aqr-tsmom
description: AQR's time series momentum on ETF stand-ins for futures, long what rose over 12 months and short what fell, each sized to 40 percent volatility. Use when the user asks for trend following, managed-futures style momentum or vol-targeted signals.
---

# aqr-tsmom

## Who runs it

AQR Capital Management. Tobias Moskowitz, Yao Hua Ooi and Lasse Heje Pedersen.

## In their own words

> "We document significant 'time series momentum' in equity index, currency, commodity, and bond futures for each of the 58 liquid instruments we consider."
> Moskowitz, Ooi, Pedersen, [Time Series Momentum](https://w4.stern.nyu.edu/facdir/lpederse/papers/TimeSeriesMomentum.pdf)

## The rules

1. For each instrument, look at its return in excess of cash over the past 12 months.
2. Positive: go long. Negative: go short.
3. Size each position to 40% annualised volatility: weight = 40% / sigma, where sigma comes from exponentially weighted daily returns with a centre of mass of 60 days (annualised with 261 days).
4. Average over the instruments that exist at that date (each gets 1/S of capital).
5. Rebalance and hold one month.

Substitutions: 16 ETFs stand in for the 58 futures; returns are ETF returns minus the risk-free rate, which charges leverage the cost of cash; leverage per instrument is capped at 10x (`--max-lev`).

## Data

yfinance adjusted prices of SPY, EFA, EEM, IWM, TLT, IEF, GLD, SLV, USO, UNG, DBA, FXE, FXY, FXB, FXA, FXC; Ken French monthly RF. No key needed.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/aqr-tsmom/strategy.py
```

## Read the output

A table (CAGR, volatility, Sharpe, max drawdown, turnover) against an equal-weight long-only basket, then today's weight per ETF. Negative weight means short. `strategies/out/aqr-tsmom_positions.csv` holds the same list.

## Pass test

The script prints one `VERDICT` line and writes `strategies/out/aqr-tsmom_verdict.json`. The test uses only the years after the source was published (2012), net of costs, trading one day after the signal. PASS needs a t-stat of 2 or more on the mean excess return and at least 3 years. Copy the verdict, do not replace it with a judgement.

## Known limits

- 16 ETFs are not 58 futures: fewer independent bets, and commodity ETFs lose money rolling contracts.
- The 40% volatility target means leverage. The output prints the gross exposure; `paper_weight` in the csv is the same book capped at 1x.

## Source

Moskowitz, Ooi, Pedersen, "Time Series Momentum", Journal of Financial Economics 104 (2012) 228-250. https://www.aqr.com/library/journal-articles/time-series-momentum
