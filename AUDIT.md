# Audit of Carm1ne6/quant-strategies

Audited: commit `0338f66` ("2.1.0", 12 December 2026). Every item was checked against the code. Items marked **ran** were reproduced by running it.

## Wrong numbers

| # | Where | Problem | Change |
|--:|---|---|---|
| 1 | `_lib/bt.py` `metrics` | A loss on the first day did not count in the maximum drawdown: a 50% first-day loss showed 0%. **ran** | The starting capital is the first peak |
| 2 | `_lib/bt.py` `show` | "Sharpe" was on total returns for some strategies and on excess returns for others, so the rows could not be compared | Always in excess of cash |
| 3 | `aqr-tsmom`, `aqr-century-trend`, `turtle-trading`, `avellaneda-lee-stat-arb` | Leveraged or non-neutral positions paid no cost of cash | Returns are in excess of the risk-free rate, or cash earns and pays it |
| 4 | all close-based strategies except pairs | The signal was computed from a close and traded at that same close | `--lag-days`, default 1. `--lag-days 0` gives the old timing |
| 5 | `pairs-trading-gatev` | The forced close on the last day was undone by the one-day delay, so pairs ran into the next period. **ran** | Closed on the last day. A period still running is no longer closed at the end of the data |
| 6 | `pairs-trading-gatev` | The positions file showed new pairs formed today, not the pairs the backtest held | The file has the backtest's pairs, the new pairs are a labelled preview |
| 7 | `bridgewater-all-weather` | The equal-risk solver returned NaN when sleeves were negatively correlated enough. **ran** | A solver that converges for any valid covariance |
| 8 | `aqr-carry-currency` | A month's average rate was treated as known at that month's end, before FRED has it. Interest was accrued on 252 days over about 260 FX days a year | One month later, and actual days / 365 |
| 9 | `_lib/data.py` | During US trading hours today's unfinished bar was used as a close | Dropped until 16:15 New York time |
| 10 | `_lib/data.py` | Tickers without data disappeared silently | A printed warning, also for stale prices |
| 11 | `turtle-trading` | A trade stopped out on its entry day was not counted | Counted when the close is through the stop. The true range seed also used 21 days, not 20 |
| 12 | `almgren-chriss-execution` | The paper defines the half-life as 1/kappa. The document said so, the code printed ln 2/kappa | Prints 1/kappa, with a note on what it means |
| 13 | `sec-13f-tracker` | A stock split read as a huge purchase by every holder. Funds on different quarters were mixed in the consensus | Splits adjusted and named (see item 37), only the newest quarter compared |
| 14 | `crypto-funding-oi` | Annualised every rate as if funding were paid every 8 hours | Uses the contract's own period when the exchange gives it |
| 15 | `macro-regime` | Printed a "5-year percentile" for the high-yield spread, but FRED only serves 3 years of it since April 2026 | Prints the history really used |

## Claims the code did not back up

| # | Claim | Fact |
|--:|---|---|
| 16 | "An idea needs ... a test on years it never saw"; `night.md` told the agent to look up each strategy's pass test | No strategy printed such a test and no SKILL.md had one, so by its own rules nothing could ever pass. Now `bt.verdict` does it in code |
| 17 | "No leverage" and "0.5% risk per trade" | Trend strategies had a leverage cap of 6x or more, Kelly and the Turtles 2x, and a Turtle unit risks about 2%. Defaults are now 1x for Kelly and the Turtles, and `paper_weight` applies both limits to every strategy that writes weights |
| 18 | "`thorp-kelly-sizing`" sizes the paper book | It only sizes its own five ETFs. `paper-book` is new and builds the book |
| 19 | "34 skills ... every one of them runs" | 24 had code. 10 are instructions for outside tools |
| 20 | `agent.py --dry-run`: "every step on real data" | It ran 2 of 24 scripts. Now it runs all of them |
| 21 | The agent "runs them all" | The API agent has no tool that could run the 10 desk skills |
| 22 | "14 strategies the funds published themselves" | 6 come from fund firms |
| 23 | "10 desks on the firms' own GitHub repos" | 7. Two others run on the author's own repo and on independent projects, and one is the coordinator. The folder tree then said "10 desks + head of desk", which is 11 |
| 24 | "The winning code" of contests | By the README's own table: one 1st place, one 2nd prize, then 7th, 9th and 15th, and one without a place. Section removed |
| 25 | Alpha scan of 86 formulas with no warning | About 4 look significant by chance. A t-stat and a corrected bar were added |

## Broken or inconsistent

| # | Problem | Change |
|--:|---|---|
| 26 | Installed as a Claude Code plugin, every command failed: paths were relative to the repo, but the agent works in the user's project | Commands go to `${CLAUDE_PLUGIN_ROOT}` first |
| 27 | Error text named a flag, `--vwap-proxy`, that does not exist | Fixed |
| 28 | "Ten-sector map" | Nine |
| 29 | Marketplace version 2.0.0, release 2.1.0 | 3.0.0 |
| 30 | Bot files were dated in UTC, the agent's folder in local time: on a New York evening they differ by a day | One run date, `QS_RUN_DATE` |
| 31 | AGENTS.md told the agent to read csv files its own tool refused to open | Allowed, read only |
| 32 | AGENTS.md forbids inventing an SEC contact, but the code sent `admin@example.com` | The SEC bots stop without a real one |
| 33 | Every script the agent started received its API key | Secrets are removed from the environment |
| 34 | The model wrote the results memo unchecked | The verdict table in the memo is written by code |
| 35 | `matplotlib` was required and never used. No tests | Removed. Offline tests and a GitHub Actions workflow added |
| 36 | The 10 bot descriptions did not say when to use the skill | Triggers added |

Firm logos and the promotional banner were removed: they suggested a connection that does not exist.

## What was good

The formulas for the published rules are mostly faithful, substitutions are disclosed in each SKILL.md, survivorship bias is stated, no look-ahead was found beyond items 4, 8 and 9, no script can place an order, and the agent's file and argument checks were sound.

## First live run, 16 December 2026

Run on a Windows PC with real data: 24 of 25 scripts finished. It confirmed the data paths and found five more problems. The first one was introduced by this fork, not by the original.

| # | Where | Problem | Change |
|--:|---|---|---|
| 37 | `sec-13f-tracker` | The split detection added in item 13 guessed from share counts and prices. On real filings it flagged 231 stocks, nearly all of them wrongly: a 2-for-1 split (Monster) looks the same as a stock that fell while funds bought it (KLA, whose split was a quarter earlier) | A split needs evidence: Yahoo's split calendar, or a fund holding exactly the multiple, and a price that fits |
| 38 | `sec-13f-tracker` | Exxon Mobil got a new CUSIP and appeared as both one of the most sold and one of the most bought stocks | Old and new identifiers are joined when name and price match, otherwise left out and named |
| 39 | `crypto-funding-oi` | OKX answered with spot prices, so the bot found no perpetuals. Binance and Bybit do not serve the US | Asks for swaps, and says plainly when an exchange does not serve your location |
| 40 | `aqr-carry-currency` | FRED's euro and sterling rates ended in January 2026, and the January rate was still traded in December | A currency is dropped once its rate is about three months overdue |
| 41 | `insider-buys` | The header named two filing days, but the cap of 700 filings covered only the newest one | Cap 2,500, and the header names only the days that were read |

A second run the same day confirmed the fixes on live data: 23 splits adjusted, Exxon joined, OKX perpetuals read, all 1,437 insider filings of the two days opened. CrowdStrike, Monster, Amphenol and Willis Lease were checked against company announcements. It also showed four smaller faults, now fixed: a 5% stock dividend of another company was matched to Southern Co, OKX's stock and gold perpetuals were not filtered out, prices below 0.0001 printed as 0, and a second run on one day overwrote the first memo.

### Strategy results of that run

Net of 5 bps costs, one day of delay, only the years after publication. **Nothing passed, so the paper book is empty.**

| Strategy | From | Sharpe | t | Tested |
|---|---|--:|--:|---|
| aqr-tsmom | 2013 | 0.36 | 1.33 | against zero |
| aqr-carry-currency | 2019 | 0.25 | 0.73 | against zero |
| thorp-kelly-sizing | 2008 | 0.61 | 0.74 | alpha against equal weight |
| aqr-century-trend | 2018 | 0.16 | 0.47 | against zero |
| pairs-trading-gatev | 2012 | 0.14 | 0.54 | against zero |
| aqr-momentum-rank | 2014 | 0.09 | 0.32 | against zero |
| turtle-trading | 2009 | -0.05 | -0.21 | against zero |
| fama-french, size (ETFs) | 2005 | -0.09 | -0.42 | against zero |
| bollerslev-variance-risk-premium | 2010 | 0.68 | -0.64 | alpha against SPY |
| aqr-betting-against-beta | 2015 | -0.19 | -0.65 | against zero |
| fama-french, value (ETFs) | 2005 | -0.28 | -1.31 | against zero |
| bridgewater-all-weather | 2013 | 0.14 | -1.43 | alpha against 60/40 |
| avellaneda-lee-stat-arb | 2012 | -0.39 | -1.49 | against zero |

Of the 86 WorldQuant alphas, one had |t| of 2 or more, where chance gives about four. None cleared the corrected bar.

The result does not hang on the strict settings. With no costs and no delay, only `avellaneda-lee-stat-arb` passes (t 2.09), and it trades 33 times its capital a year: 5 bps of cost and one day of delay turn its t into -1.49.

This does not prove that the published strategies are dead. It says that these simplified versions, on 16 ETFs or 65 large stocks, show no reliable edge.

## Version 3.1, December 2026: futures, commodities and crypto

Added: `crypto-trend`, `commodity-momentum`, `idea-lab`, `futures-sizing`, `paper-journal`, `futures-curve`, `cftc-commodity-positioning`, `crypto-carry-monitor`. Shared code: a 365-day year for crypto, no unfinished crypto day, one calendar when crypto and stocks are mixed.

The table above is from before this version. First live run on 16 December 2026, all nine scripts finished. **Every new strategy failed the pass test**, so the paper book stays empty:

| Strategy | From | Sharpe | t | Tested |
|---|---|--:|--:|---|
| crypto-trend | 2022 | 0.36 | 1.04 | alpha against holding the coins |
| commodity-momentum | 2011 | 0.11 | 0.43 | against zero |
| top-mix (version 3.2) | 2022 | -0.01 | -0.60 | alpha against holding everything |
| top-mix-cash (version 3.2) | 2022 | 0.30 | 0.43 | alpha against holding everything |

`top-mix` passed none of its 7 checks: $500 became $488, behind T-bills ($610) and SPY ($772), and better than only 42% of blind picks. Its paper trial started on 16 December 2026.

The run showed one fault, now fixed: `futures-curve` ran while the market was open and compared live near months with older far months. On a day when gold fell 2% that made its yearly roll cost look larger than it was. It now uses the closes of one finished session and only contracts that traded.

**Known mixes.** `top-mix mixes` compares six known recipes with half SPY, half T-bills from August 2007 to 15 December 2026. None is proven better: the best t-stat is 2.17 (Permanent Portfolio) against a bar of 2.64, and every one had a lower return per risk than the plain mix in the second half.

**The risk-free rate was too coarse, now fixed.** Ken French's daily file rounds to 0.01% a day, so 2003, 2009 to 2017 and 2021 had a rate of zero. All strategies now use his monthly file. The affected strategies were run again on the saved prices of 16 December 2026: the tables on this page hold the corrected numbers, and no verdict changed.

## Still open

- **One live run.** It was on one day and one PC. The strategy numbers were not compared with an independent backtest, except that the momentum factor correlates 0.82 with Ken French's and the rebuilt Fama-French factors match the published ones.
- **Survivorship bias.** The 65 stocks are today's large caps. Free data cannot fix this. It flatters all five stock strategies.
- **The holdout is not pure.** The rules predate the test years, but the ETF lists, windows and defaults were chosen recently by people who knew the history.
- **No borrow fees** on shorts, no taxes, flat costs per trade.
- **The daily loss limit is checked once per run**, by `paper-journal mark`, on closing prices. Nothing watches it during the day.
- **`idea-lab` trusts its user.** Deleting the ledger, or testing the same market under another ticker, defeats the lock.
- The desk guides were checked for consistency, not run.
