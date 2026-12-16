---
name: paper-book
description: Combines today's strategy positions into one paper book, using only strategies whose verdict is PASS, with no leverage and a risk cap per position. Use when the user asks "what should the paper account hold", "build the paper book", "size the book", or after a night run, once the strategies have finished.
---

# paper-book

## The rules

1. Read every `strategies/out/<slug>_verdict.json` written on the run date. Only PASS counts. KILL and INSUFFICIENT never get a position.
2. Take `paper_weight` from the strategy's positions csv. It is the strategy's own weight after two limits: total exposure at most 1x, and a 2-sigma day costs at most 0.5% of capital per position. The whole strategy is scaled down together, so its hedges keep their ratio.
3. Divide by the number of strategies that passed and add the legs up per instrument. The rest is cash.
4. If nothing passed, print `PAPER BOOK: no trades`. That is a normal result.

## Run

Run the strategies first, on the same date.

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python strategies/paper-book/strategy.py --capital 10000
```

## Read the output

The verdicts of the day, then one row per instrument: total weight, the part from each strategy, and dollars. Negative means short. `strategies/out/paper-book.csv` holds the same book.

## Known limits

- The 2-sigma day is an estimate from 60 days of returns, not a stop. A gap can lose more.
- `turtle-trading`, `pairs-trading-gatev` and `fama-french-factors` write no weights. If one passes, the output says so and its share stays in cash.
- Equal capital per strategy ignores that some are nearly the same bet, such as `aqr-tsmom` and `aqr-century-trend`.
- Paper only. It places no order.
