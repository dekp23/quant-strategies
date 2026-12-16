---
name: bollerslev-variance-risk-premium
description: The variance risk premium regression of Bollerslev, Tauchen and Zhou on free VIX and SPY data, plus a simple rule built on it. Use when the user asks for VIX versus realised volatility, the volatility risk premium or whether implied volatility is rich.
---

# bollerslev-variance-risk-premium

## Who runs it

Tim Bollerslev, George Tauchen and Hao Zhou (academic; Duke and the Federal Reserve Board).

## In their own words

> "the difference between implied and realized variances, or the variance risk premium"
> Bollerslev, Tauchen, Zhou, [Expected Stock Returns and Variance Risk Premia](https://www.federalreserve.gov/econres/feds/expected-stock-returns-and-variance-risk-premia.htm)

## The rules

1. VRP = implied variance - realised variance. The paper uses model-free implied variance and intraday realised variance. Here: implied = (VIX / 100)^2, realised = 21-day realised variance of SPY, annualised.
2. The paper regresses future S&P 500 returns on the lagged VRP. The script repeats that with non-overlapping 21- and 63-day windows and prints slope, t-stat and R2.
3. The trading rule is ours, not the paper's: every h days (21 by default) fit the regression on past data only; hold SPY when the predicted excess return is positive, otherwise cash.

## Data

yfinance ^VIX and SPY; Ken French monthly RF.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/bollerslev-variance-risk-premium/strategy.py
```

## Read the output

Regression table, backtest against SPY buy and hold, then today's VIX, implied and realised variance, VRP, the predicted excess return and the position.

## Pass test

The script prints one `VERDICT` line and writes `strategies/out/bollerslev-variance-risk-premium_verdict.json`. The test uses only the years after the source was published (2009), net of costs, trading one day after the signal. PASS needs a t-stat of 2 or more on the alpha of the rule against holding SPY and at least 3 years. Copy the verdict, do not replace it with a judgement.

## Known limits

- The trading rule was made up in this repo. The paper only has the regression.
- VIX squared and daily returns are rough stand-ins for the paper's intraday data.

## Source

Bollerslev, Tauchen, Zhou, "Expected Stock Returns and Variance Risk Premia", Review of Financial Studies 22(11), 2009. https://econpapers.repec.org/RePEc:oup:rfinst:v:22:y:2009:i:11:p:4463-4492
