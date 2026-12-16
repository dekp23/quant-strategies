---
name: avellaneda-lee-stat-arb
description: The s-score statistical arbitrage of Avellaneda and Lee, sector-ETF-hedged residual mean reversion on 65 large US stocks. Use when the user asks for stat arb, residual reversion, Ornstein-Uhlenbeck signals or a market-neutral equity book.
---

# avellaneda-lee-stat-arb

## Who runs it

Marco Avellaneda and Jeong-Hyun Lee, NYU Courant.

## In their own words

> "we consider the residuals, or idiosyncratic components of stock returns, and model them as a mean-reverting process"
> Avellaneda, Lee, [Statistical Arbitrage in the U.S. Equities Market](https://math.nyu.edu/~avellane/AvellanedaLeeStatArb071108.pdf)

## The rules

1. Per stock, on a 60-day window, regress returns on its sector ETF: R = b0 + b x R_etf + e.
2. Cumulate the residuals: X_k = sum of e up to k.
3. Fit X(n+1) = a + b X(n) + zeta. Then kappa = -ln(b) x 252, m = a / (1 - b), sigma_eq = sqrt(var(zeta) / (1 - b^2)), s = (X - m) / sigma_eq, with m centred by subtracting the cross-sectional mean of m.
4. Trade only if kappa > 252/30 = 8.4 (0 < b < 0.9672).
5. Buy to open if s < -1.25. Sell to open if s > +1.25. Close shorts if s < +0.75. Close longs if s > -0.50.
6. Opening a long = buy $1 of the stock and sell beta dollars of the sector ETF; the reverse for a short.
7. Our choices: each stock gets 1/N of capital, no borrow fee, returns in excess of cash, ETF-only version (no PCA eigenportfolios).

## Data

yfinance adjusted prices of the stocks and the SPDR sector ETFs XLK, XLY, XLP, XLV, XLF, XLE, XLI, XLB, XLU.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/avellaneda-lee-stat-arb/strategy.py
```

## Read the output

Backtest table, then every open position today with its s-score, beta to the ETF and side.

## Pass test

The script prints one `VERDICT` line and writes `strategies/out/avellaneda-lee-stat-arb_verdict.json`. The test uses only the years after the source was published (2010), net of costs, trading one day after the signal. PASS needs a t-stat of 2 or more on the mean excess return and at least 3 years. Copy the verdict, do not replace it with a judgement.

## Known limits

- Turnover is very high: check the result with a higher `--cost-bps` before believing it.
- Survivor-biased stock list, no borrow fee.

## Source

Avellaneda, Lee, "Statistical Arbitrage in the U.S. Equities Market", Quantitative Finance 10(7), 2010. https://math.nyu.edu/~avellane/AvellanedaLeeStatArb071108.pdf
