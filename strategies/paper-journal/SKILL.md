---
name: paper-journal
description: Keeps a paper trading account with entries, stops, costs, loss limits and a monthly comparison with a benchmark. Use when the user says "paper trade this", "open a paper position", "how is my paper account doing", "log this trade", or after paper-book on a night run.
---

# paper-journal

A record that decides whether an idea deserves real money. It places no orders.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/paper-journal/strategy.py init --capital 10000
python strategies/paper-journal/strategy.py open GLD --side long --qty 2 --stop 330 --why "breakout to a new high"
python strategies/paper-journal/strategy.py close 1 --why "reason gone"
python strategies/paper-journal/strategy.py follow
python strategies/paper-journal/strategy.py mark
python strategies/paper-journal/strategy.py report
```

`open` takes a Yahoo ticker or a futures root such as MES, MCL or MGC. `follow` makes the account hold today's `paper-book.csv`. Run `mark` once after each close.

## The rules

1. Every manual trade needs a stop and a reason. A stop that would lose more than 0.5% of the account is refused, with the largest size that fits.
2. Total exposure at most 1x. `init --max-gross 2` allows more. That is leverage: ask the user first.
3. A loss of 2% or more between two marks locks the account. Only the user may type `unlock RESTART`.
4. It is too early to judge before 100 closed trades and half a year. Say so, also when the result is good.
5. A journal cannot be restarted. Do not delete it to hide a bad start.

## Read the output

`report` shows the account next to the benchmark (return and worst fall), open and closed trades, and how much evidence there is.

## Known limits

- Fills are at the last daily close or at `--price`. Stops are checked on closes: a real stop could fill earlier, or worse in a gap.
- Futures use Yahoo's front month. When the contract rolls the price jumps: close the trade before the roll and open it again after.
- Cash earns nothing, no borrow fee, no tax. Costs are `init --cost-bps` per side.
- The file is `paper/journal.json` in `QS_HOME`, else in `strategies/`, else in `~/.quant-strategies` for an installed plugin.
- In a chat on claude.ai or in the app the workspace is temporary, so the file is gone in the next chat. Run this in Claude Code or Codex on one computer, or set `QS_HOME` to a folder that stays.
- Dividends are not counted, on either side of the comparison. After a stock split close the trade by hand with `--price` in old terms.
