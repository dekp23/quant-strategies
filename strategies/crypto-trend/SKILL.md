---
name: crypto-trend
description: Weekly trend rule on Bitcoin and Ether, long or cash, from the time-series momentum finding of Liu and Tsyvinski, tested against simply holding the coins. Use when the user asks for a "crypto strategy", "Bitcoin trend", "crypto momentum", or whether to be in or out of BTC and ETH by a rule.
---

# crypto-trend

## Who found it

Yukun Liu and Aleh Tsyvinski, "Risks and Returns of Cryptocurrency", Review of Financial Studies 2021. They report strong time-series momentum: a coin's recent return helps predict its next weeks.

## The rules

1. Every Sunday look at each coin's return over 1, 2, 3 and 4 weeks.
2. Hold the share of these four that is positive: all four gives the full position, two give half, none gives cash.
3. Each coin gets an equal part of the capital. Long only, no leverage.

The paper reports the effect. This trading rule is ours.

## Data

yfinance BTC-USD and ETH-USD daily closes at midnight UTC, Ken French monthly RF.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/crypto-trend/strategy.py
python strategies/crypto-trend/strategy.py --cost-bps 60
```

## Pass test

One `VERDICT` line and `strategies/out/crypto-trend_verdict.json`. Years after 2021 only, net of costs, traded one day late. PASS needs a t-stat of 2 or more on the alpha against holding the same coins, and at least 3 years. Copy the verdict, do not replace it with a judgement.

## Known limits

- Bitcoin and Ether are the survivors. Adding today's other big coins makes the past look better, not the future.
- The default cost is 25 bps per side. Small accounts on US exchanges often pay more: check, and run it with the real number.
- Falling less than Bitcoin is not the same as an edge. Compare the alpha, not only the drawdown.
- No tax is included, and weekly trading creates many taxable sales.

## Source

Liu, Tsyvinski, Review of Financial Studies 34(6), 2021, 2689-2727. https://www.nber.org/papers/w24877
