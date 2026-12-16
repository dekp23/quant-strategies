---
name: top-mix
description: Puts a small account, $500 by default, in the strongest coins and commodities, with a full test suite (blind-pick test, costs, delay, one-year range) and a paper trial of seven accounts side by side, with a plain SPY and T-bill mix and the Permanent Portfolio among them. Use when the user asks to "put $500 in crypto and commodities", "test a mix of top performers", "which coins and commodities are strongest", "SPY and T-bill mix", "find a better mix", or "how is my $500 trial doing".
---

# top-mix

## The rules

1. At each month end rank ten coins by their last month and twelve commodity ETFs by their last 12 months.
2. Hold the best 2 coins and the best 3 commodities, weighted by inverse volatility, so a wild market gets less money.
3. A second version keeps the share of a pick in cash when its past return is negative.

The effects come from papers on commodity momentum (Miffre and Rallis, 2007) and crypto momentum (Liu and Tsyvinski, 2021). The combination is ours. Nobody can project top performers reliably: these are recent winners, and the suite tests whether that helps.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r strategies/requirements.txt
python strategies/top-mix/strategy.py
python strategies/top-mix/strategy.py trial --capital 500
python strategies/top-mix/strategy.py spy-bills --spy-share 60
python strategies/top-mix/strategy.py mixes
```

On Windows, double-click `top_mix.cmd`: it runs the suite and starts or checks the trial.

## The test suite

It prints, for 2022 to today: the result of each start year, 2,000 portfolios with blind picks, seven checks, the spread of one-year outcomes, and today's picks in dollars.

## SPY and T-bills

`spy-bills` shows five splits since 2000 with their worst falls. It is the plain alternative to beat. Show the table, do not choose the split for the user.

## Known mixes

`mixes` compares six known recipes with half SPY, half T-bills since 2007: 60/40 US and world, SPY with Treasuries, the Permanent Portfolio, the public version of All Weather, and SPY with a 10-month trend rule. The list was fixed before any result was seen. Do not add mixes until one wins: every extra try raises the bar, and the bar is in the code. On 16 December 2026 none was proven better.

## The paper trial

`trial` starts seven paper accounts with the same capital: top picks, top picks or cash, everything in the list, SPY, T-bills, the Permanent Portfolio, and a fixed split of SPY and T-bills (`--spy-share`, 50 by default, fixed once the account exists). The same command later checks them, and trades once after each month end. Prices are the newest on Yahoo. It cannot be restarted.

## Pass test

Two `VERDICT` lines, `top-mix` and `top-mix-cash`. Years after 2021 only, net of costs, traded one day late. PASS needs a t-stat of 2.24 or more on the alpha against holding everything. The bar is above 2 because two versions are tested. Copy the verdict, do not replace it with a judgement.

## Rules for the agent

- Say that the trial is paper. Never tell the user to fund it because it is ahead.
- Show the blind-pick result and the chance of a loss next to any gain.
- Before about a year of trial, say that the result is luck in both directions.

## Known limits

- The coins are the ten largest on 1 January 2022 without stablecoins, Terra included. That keeps the test honest. It also means that newer coins are not in the trial.
- Five years of history, with one crypto crash and one recovery, are few.
- Coins cost 0.9% per trade by default, the entry rate at Coinbase Advanced in December 2026. Change `--coin-bps` to the real one.
- Small amounts need fractional ETF shares. Taxes and spreads are not counted in the trial.
- The trial file is `paper/top-mix.json` in `QS_HOME`, else in `strategies/`, else in `~/.quant-strategies` for an installed plugin. In a chat on claude.ai or in the app the workspace is temporary: run the trial on one computer.

## Source

Miffre, Rallis, Journal of Banking and Finance 31 (2007). Liu, Tsyvinski, Review of Financial Studies 34(6), 2021. Coin list: https://coinmarketcap.com/historical/20220101
