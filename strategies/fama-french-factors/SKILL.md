---
name: fama-french-factors
description: Rebuilds the Fama-French SMB and HML factors from Kenneth French's portfolios, trades the same idea with ETFs, and measures your tickers' size and value tilts. Use when the user asks for factor exposure, value or size tilt or Fama-French regressions.
---

# fama-french-factors

## Who runs it

Eugene Fama and Kenneth French; the factors are published in Kenneth French's data library.

## In their own words

> "the average return on the three small portfolios minus the average return on the three big portfolios"
> [Kenneth R. French Data Library, Fama/French factors](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_factors.html)

## The rules

1. Six value-weight portfolios sorted on size and book-to-market.
2. SMB = 1/3 (small value + small neutral + small growth) - 1/3 (big value + big neutral + big growth).
3. HML = 1/2 (small value + big value) - 1/2 (small growth + big growth).
4. The script checks the rebuilt factors against the published ones, then trades IWM minus IVV (size) and IWD minus IWF (value), $0.5 long and $0.5 short, monthly, with costs. These ETF pairs are our proxy.
5. Loadings: regress each ticker's monthly excess return on Mkt-RF, SMB, HML over the last 60 months.

## Data

Ken French library zips (6_Portfolios_2x3, F-F_Research_Data_Factors); yfinance prices for the ETFs and tickers.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/fama-french-factors/strategy.py --universe AAPL,JPM,XOM,IWD
```

## Read the output

A table of the library factors and the ETF versions, the correlation of rebuilt and published factors, then loadings per ticker: market beta, size_SMB (positive means small-cap tilt), value_HML (positive means value tilt), R2.

## Pass test

The script prints one `VERDICT` line and writes `strategies/out/fama-french-factors-size_verdict.json` and `fama-french-factors-value_verdict.json`. The test uses only the years after the source was published (1993), net of costs, trading one day after the signal. PASS needs a t-stat of 2 or more on the mean excess return and at least 3 years. Copy the verdict, do not replace it with a judgement.

## Known limits

- The test is run on the ETF pairs, not on the library factors, which nobody can trade without costs.
- The loadings table describes past exposure. It is not a signal.

## Source

Fama, French, "Common risk factors in the returns on stocks and bonds", Journal of Financial Economics 1993; construction notes at https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_factors.html
