---
name: aqr-carry-currency
description: The currency block of the Carry paper, long high-yielding and short low-yielding currencies against the dollar, rank-weighted, using free FRED interest rates. Use when the user asks for an FX carry trade or a rates-differential signal.
---

# aqr-carry-currency

## Who runs it

AQR Capital Management and academic co-authors. Ralph Koijen, Tobias Moskowitz, Lasse Heje Pedersen and Evert Vrugt.

## In their own words

> "A security's expected return can be decomposed into its "carry" and its expected price appreciation"
> Koijen, Moskowitz, Pedersen, Vrugt, [Carry](https://w4.stern.nyu.edu/facdir/lpederse/papers/Carry.pdf)

## The rules

1. Carry of a currency = its 3-month interest rate minus the US 3-month rate (the interest rate differential).
2. Each month end, weight = z x (rank of carry - (N+1)/2), with z scaling the portfolio to $1 long and $1 short.
3. Rebalance monthly. Return = spot move + interest differential earned.

Only currency carry is run: commodity and bond carry need futures term structure, which free data does not have. The rules were read from a preliminary version; the paper was published in 2018.

## Data

yfinance spot rates for nine currencies against USD; FRED 3-month interbank rates (IR3TIB01xxM156N). Some FRED series lag by months: in December 2026 the euro and sterling series still ended in January. The script prints the last observation per currency and drops a currency whose rate is about three months overdue.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/aqr-carry-currency/strategy.py
```

## Read the output

Backtest table against an equal-weight long-foreign-currency basket, the last FRED observation date per currency, and today's weight and carry per currency.

## Pass test

The script prints one `VERDICT` line and writes `strategies/out/aqr-carry-currency_verdict.json`. The test uses only the years after the source was published (2018), net of costs, trading one day after the signal. PASS needs a t-stat of 2 or more on the mean excess return and at least 3 years. Copy the verdict, do not replace it with a judgement.

## Known limits

- Interbank rates are used one month late, because FRED publishes them after the month ends.
- Retail FX financing is worse than the interbank difference used here. Carry loses suddenly in crises.

## Source

Koijen, Moskowitz, Pedersen, Vrugt, "Carry", Journal of Financial Economics 127(2), 2018. https://w4.stern.nyu.edu/facdir/lpederse/papers/Carry.pdf
