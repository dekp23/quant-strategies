---
name: commodity-momentum
description: Monthly momentum across twelve commodities, long the strongest third and short the weakest third, on ETFs that hold and roll real futures. Use when the user asks for a "commodity strategy", "commodity momentum", or which commodities are strongest and weakest.
---

# commodity-momentum

## Who found it

Joelle Miffre and Georgios Rallis, "Momentum strategies in commodity futures markets", Journal of Banking and Finance 2007. They test momentum over 1 to 12 months on commodity futures.

## The rules

1. At each month end rank the commodities by their return over the last 12 months (`--lookback`).
2. Buy the top third and short the bottom third, equal weights, 50% long and 50% short.
3. Needs at least six commodities with a full history.

Substitutions: 12 single-commodity ETFs instead of futures, thirds instead of fifths because there are only 12.

## Data

yfinance adjusted prices of USO, UGA, UNG, GLD, SLV, PPLT, PALL, CPER, CORN, SOYB, WEAT, CANE. The ETFs roll real futures, so roll costs are in the returns. Continuous futures such as CL=F are not used: they jump at every roll.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/commodity-momentum/strategy.py
python strategies/futures-sizing/strategy.py --from-strategy commodity-momentum --account 50000
```

## Pass test

One `VERDICT` line and `strategies/out/commodity-momentum_verdict.json`. Years after 2007 only, net of 10 bps costs, traded one day late. PASS needs a t-stat of 2 or more on the mean return. Copy the verdict, do not replace it with a judgement.

## Known limits

- Twelve markets are few, and oil and gasoline or gold and silver move together.
- Some of these ETFs are small, hard to borrow and wide to trade. No borrow fee is charged.
- The ETFs started between 2004 and 2011, so early years have fewer commodities.

## Source

Miffre, Rallis, Journal of Banking and Finance 31 (2007) 1863-1886. https://doi.org/10.1016/j.jbankfin.2006.12.005
