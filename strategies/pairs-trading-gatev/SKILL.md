---
name: pairs-trading-gatev
description: The distance-method pairs trading rule of Gatev, Goetzmann and Rouwenhorst on 65 large US stocks, closest pairs by normalised price distance, traded on a 2 standard deviation spread. Use when the user asks for pairs trading, relative value or spread reversion.
---

# pairs-trading-gatev

## Who runs it

Evan Gatev, William Goetzmann and K. Geert Rouwenhorst, Yale.

## In their own words

> "Find two stocks whose prices have moved together historically. When the spread between them widens, short the winner and buy the loser."
> Gatev, Goetzmann, Rouwenhorst, [Pairs Trading](https://www.nber.org/system/files/working_papers/w7032/w7032.pdf)

## The rules

1. Formation period 12 months, trading period 6 months, rolling every 6 months.
2. Drop any stock with a no-trade day in the formation period.
3. Build a cumulative total-return index per stock, normalised to 1.
4. For every pair, the distance is the sum of squared differences of the two normalised series. Keep the closest pairs (20 by default, `--pairs 5` for 5). `--same-sector` limits pairs to one sector.
5. Trade from the day after formation. Open when the spread exceeds 2 formation standard deviations: short the higher index, long the lower, $1 each. Close at the next crossing; if none, close on the last day of the trading period.
6. Our additions: each signal is traded one day later, capital is split evenly across the period's pairs, legs are held at constant weight while open.

## Data

yfinance adjusted prices (dividends reinvested) and volume.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/pairs-trading-gatev/strategy.py
```

## Read the output

Backtest table, then the pairs the backtest holds now (also in the csv), then a preview of what a new period formed today would trade.

## Pass test

The script prints one `VERDICT` line and writes `strategies/out/pairs-trading-gatev_verdict.json`. The test uses only the years after the source was published (2006), net of costs, trading one day after the signal. PASS needs a t-stat of 2 or more on the mean excess return and at least 3 years. Copy the verdict, do not replace it with a judgement.

## Known limits

- Survivor-biased stock list, and no borrow fee on the shorts.
- The positions are those of the running 6-month period. The preview table is for a period that would start today.

## Source

Gatev, Goetzmann, Rouwenhorst, "Pairs Trading: Performance of a Relative-Value Arbitrage Rule", NBER Working Paper 7032 (Review of Financial Studies 2006). https://www.nber.org/papers/w7032
