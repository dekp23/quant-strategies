---
name: thorp-kelly-sizing
description: Kelly criterion sizing from Edward Thorp, a discrete bet calculator plus a fractional-Kelly allocation across ETFs from their own trailing year. Use when the user asks how much to bet or size, Kelly fraction or optimal leverage.
---

# thorp-kelly-sizing

## Who runs it

Edward O. Thorp.

## In their own words

> "the optimal fraction of current capital which should be wagered on each play"
> Thorp, [The Kelly Criterion in Blackjack, Sports Betting, and the Stock Market](https://www.Gwern.net/doc/statistics/decision/2006-thorp.pdf)

## The rules

1. Discrete bet with win probability p, q = 1 - p and net odds b: f* = (b x p - q) / b. Try `--bet 0.55,1`.
2. Stock approximation: f* = (m - r) / s^2, with m the expected return, r the risk-free rate and s the volatility. For uncorrelated securities each asset gets its own f*.
3. The paper notes that bets are generally reduced in practice, so the backtest uses a fraction of full Kelly (0.5 by default).
4. Our choices: m and s from the trailing 252 days, long only, total exposure capped at 1x (`--max-lev`; the house rule is no leverage), monthly rebalance, cash earns the risk-free rate.

## Data

yfinance adjusted prices of SPY, QQQ, TLT, GLD, IEF; Ken French monthly RF.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/thorp-kelly-sizing/strategy.py --bet 0.55,1
```

## Read the output

The discrete Kelly fraction, a backtest table against equal weight, then each asset's full Kelly size and the fractional weight today.

## Pass test

The script prints one `VERDICT` line and writes `strategies/out/thorp-kelly-sizing_verdict.json`. The test uses only the years after the source was published (2006), net of costs, trading one day after the signal. PASS needs a t-stat of 2 or more on the alpha of the allocation against equal weight and at least 3 years. Copy the verdict, do not replace it with a judgement.

## Known limits

- It sizes its own five ETFs from their trailing year. It does not size other strategies.
- One year of returns is a very noisy estimate of the mean, and Kelly bets are very sensitive to the mean.

## Source

Thorp, "The Kelly Criterion in Blackjack, Sports Betting, and the Stock Market", 2006. https://www.Gwern.net/doc/statistics/decision/2006-thorp.pdf
