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
| 13 | `sec-13f-tracker` | A stock split read as a huge purchase by every holder. Funds on different quarters were mixed in the consensus | Likely splits adjusted and named, only the newest quarter compared |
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

## Still open

- **Not run on live data.** The audit had no access to the market data hosts. The strategies were tested on synthetic prices only. The bots' download and parsing code was read, not run: only the split, funding-period and SEC contact changes have tests.
- **Survivorship bias.** The 65 stocks are today's large caps. Free data cannot fix this. It flatters all five stock strategies.
- **The holdout is not pure.** The rules predate the test years, but the ETF lists, windows and defaults were chosen recently by people who knew the history.
- **No borrow fees** on shorts, no taxes, flat costs per trade.
- **No daily loss monitor.** The 2% limit is only a written rule.
- The desk guides were checked for consistency, not run.
