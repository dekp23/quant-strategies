---
name: idea-lab
description: Tests a trading idea of the user's own on any Yahoo ticker with locked years, a log of every attempt and a bar that rises with each idea opened. Use when the user says "test my idea", "backtest this", "does this rule work", "what if I buy when", or describes a trading rule on stocks, ETFs, commodities or crypto.
---

# idea-lab

Turns a sentence into a test that is hard to fool. The last 30% of each market's history (at least 3 years) is locked. Training never shows it. It can be opened once.

## Work in this order

1. Ask for the idea in one sentence, and why it should work: who is on the losing side, and why do they keep doing it. Pass that as `--why`.
2. Map it to one rule. If none fits, say so. Do not bend the idea to fit.
3. Train. Read the five checks. Change settings only for a reason, and few times: every run is counted.
4. Open the holdout only when the user says it is final. Say first that it works once.
5. PASS: paper trade it. KILL: the idea is finished. Do not adjust it and try again.

Show the user every number, also the bad ones. Never open the holdout on your own.

## Rules

| `--rule` | Long when | Out, or short |
|---|---|---|
| `trend` | return over `--lookback` days is positive | negative |
| `ma-cross` | `--lookback` average above the `--slow` average | below |
| `breakout` | close above the `--lookback` high | below the half-length low |
| `reversion` | `--z` deviations below the `--lookback` average | back at the average |
| `rank` | top third of at least 6 markets | bottom third |

`--side long` means long or cash, and is tested against holding the markets. `--side both` also goes short, and is tested against zero. Sizes are by inverse volatility, total exposure at most 1x.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/idea-lab/strategy.py --name gold-trend --rule trend --universe GLD,SLV --lookback 120 --why "funds rebalance slowly"
python strategies/idea-lab/strategy.py --name gold-trend --open-holdout
python strategies/idea-lab/strategy.py
```

The last line, without arguments, shows the ledger and writes today's positions of ideas that passed, so `paper-book` can use them.

## Read the output

Training prints five checks: t-stat, Sharpe at double cost, neighbouring look-backs, both halves of the history, and the best result that luck alone would give after this many trials. Opening prints `VERDICT idea-<name>`. The first idea needs t of 2, the second 2.24, the tenth 2.81: the chance of a lucky PASS is shared.

## Known limits

- The ledger is `research/ideas.json` in `QS_HOME`, else in `strategies/`, else in `~/.quant-strategies` for an installed plugin. Deleting it removes the protection.
- In a chat on claude.ai or in the app the workspace is temporary, so the file is gone in the next chat. Run this in Claude Code or Codex on one computer, or set `QS_HOME` to a folder that stays.
- The lock holds per ticker. USO and BNO are nearly the same market: opening one spoils the other, and the tool cannot see that.
- Mixing markets that were first tried at different times shortens the test: it starts at the latest of their locks.
- The user may already know what the locked years looked like. Then they are not really unseen. Say so.
- Futures tickers such as CL=F are refused: continuous prices jump when the contract rolls. Use the ETF that holds the futures.
- Entries and exits are at daily closes. No intraday rules, options or order books.
