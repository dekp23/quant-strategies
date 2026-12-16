---
name: futures-sizing
description: Calculates how many futures contracts fit an account from the volatility, the stop and the risk limit, and the smallest account that can hold one contract, for micro and full-size futures. Use when the user asks "how many contracts", "can I trade futures with $5,000", "position size for MES", or wants strategy weights turned into contracts.
---

# futures-sizing

## The rules

1. N is the 20-day average true range. The stop is 2 N away (`--stop-n`).
2. Contracts = account x risk% / (stop distance x dollars per point), rounded down. Default risk is 0.5%.
3. The total contract value may not exceed the account (`--max-gross 1`). Raising it is leverage: ask the user first.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/futures-sizing/strategy.py --account 25000
python strategies/futures-sizing/strategy.py --account 25000 --contracts MES,MCL,MGC,MBT --risk-pct 1 --max-gross 2
python strategies/futures-sizing/strategy.py --account 50000 --from-strategy commodity-momentum
```

## Read the output

`contracts` is the answer for this account, often 0. `min_account` is the smallest account for one contract inside both limits, and `limited_by` names the limit that stops it. With `--from-strategy` the last table shows how much of the strategy survives rounding to whole contracts. Below 70%, the ETFs follow the strategy better than futures do.

## Known limits

- It prints `VERDICT futures-sizing: NOT A STRATEGY`. It sizes a trade, it does not say whether to take it.
- A gap through the stop loses more than planned. In futures the loss can be larger than the account.
- Margin is not shown: the broker sets it and changes it. Low margin is not a reason for a bigger size.
- Contract sizes are from December 2026 pages. Check the exchange before trading. Prices are the last finished close of Yahoo's front month. When Yahoo switches to the next contract the gap counts as movement, so N is a little too high for about 20 days.
