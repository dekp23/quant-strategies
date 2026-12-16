# quant-strategies (corrected fork)

A paper-trading research desk you can run from a terminal or through an AI agent: 17 strategy rules with costs and a fixed pass test, 13 bots on public data, a lab for testing your own ideas, and tools that size futures and keep a paper account.

This is a fork of [Carm1ne6/quant-strategies](https://github.com/Carm1ne6/quant-strategies) (MIT). The original had claims that its code did not back up and several errors in the numbers. [AUDIT.md](AUDIT.md) lists what was wrong, what changed and what is still open.

**It does not trade.** There is no broker connection, no order code and nothing that watches the market during the day. Nothing here is investment advice.

## What to expect

Most strategies will be killed. The pass test looks only at the years after each source was published, after costs, with every signal traded one day late. Published edges usually shrink after publication, and a small ETF or large-cap universe shrinks them further. An empty paper book is a normal result.

In the first full live run, on 16 December 2026, **no strategy passed**. The numbers are in [AUDIT.md](AUDIT.md#first-live-run-16-december-2026).

The numbers come from free data and simplified universes. They tell you whether an idea deserves more work. They do not tell you that it makes money.

## Quick start

```bash
git clone https://github.com/dekp23/quant-strategies && cd quant-strategies
python -m pip install -r strategies/requirements.txt -r bots/requirements.txt
python strategies/aqr-tsmom/strategy.py
python bots/macro-regime/bot.py
python strategies/paper-book/strategy.py      # after the strategies, on the same day
```

On Windows you can also double-click `live_check.cmd`. It sets up Python packages, runs the tests, then runs every bot and strategy once.

The two SEC bots need a real contact, as the SEC asks: `export SEC_USER_AGENT="Your Name you@your-domain.com"`.

**Claude Code:**

```text
/plugin marketplace add dekp23/quant-strategies
/plugin install quant-strategies@quant-strategies
```

**Codex:** `./astra/setup.sh`, then `./astra/night.sh` for an unattended run or `./astra/desk.sh` to talk to it. On Windows use the `.ps1` files.

**OpenAI API:** `python astra/agent.py`. Use `--dry-run` to run every bot and strategy without a key, or `--dry-run --quick` for one of each.

Output goes to `strategies/out/`, `bots/out/` and `out/astra/<date>/`. Set `QS_HOME` to put the first two somewhere else.

## Strategies

Each prints a backtest table, a `VERDICT` line and today's positions. "Published" is the year after which the test starts.

| Strategy | Source | Published | Tested against |
|---|---|--:|---|
| [aqr-tsmom](strategies/aqr-tsmom/SKILL.md) | Moskowitz, Ooi, Pedersen (AQR) | 2012 | zero |
| [aqr-century-trend](strategies/aqr-century-trend/SKILL.md) | Hurst, Ooi, Pedersen (AQR) | 2017 | zero |
| [aqr-betting-against-beta](strategies/aqr-betting-against-beta/SKILL.md) | Frazzini, Pedersen (AQR) | 2014 | zero |
| [aqr-momentum-rank](strategies/aqr-momentum-rank/SKILL.md) | Asness, Moskowitz, Pedersen (AQR) | 2013 | zero |
| [aqr-carry-currency](strategies/aqr-carry-currency/SKILL.md) | Koijen, Moskowitz, Pedersen, Vrugt | 2018 | zero |
| [bridgewater-all-weather](strategies/bridgewater-all-weather/SKILL.md) | Bridgewater for the structure, this repo for the weights | 2012 | 60/40 |
| [turtle-trading](strategies/turtle-trading/SKILL.md) | Dennis and Eckhardt's rules | 2003 | zero |
| [pairs-trading-gatev](strategies/pairs-trading-gatev/SKILL.md) | Gatev, Goetzmann, Rouwenhorst | 2006 | zero |
| [avellaneda-lee-stat-arb](strategies/avellaneda-lee-stat-arb/SKILL.md) | Avellaneda, Lee | 2010 | zero |
| [fama-french-factors](strategies/fama-french-factors/SKILL.md) | Fama, French | 1993 | zero, on ETF pairs |
| [bollerslev-variance-risk-premium](strategies/bollerslev-variance-risk-premium/SKILL.md) | Bollerslev, Tauchen, Zhou for the regression, this repo for the rule | 2009 | holding SPY |
| [thorp-kelly-sizing](strategies/thorp-kelly-sizing/SKILL.md) | Thorp | 2006 | equal weight |
| [commodity-momentum](strategies/commodity-momentum/SKILL.md) | Miffre, Rallis | 2007 | zero |
| [crypto-trend](strategies/crypto-trend/SKILL.md) | Liu, Tsyvinski for the effect, this repo for the rule | 2021 | holding the coins |
| [top-mix](strategies/top-mix/SKILL.md) | This repo, on two papers: a $500 mix of the strongest coins and commodities, with a paper trial | 2021 | holding all of them |
| [worldquant-101-alphas](strategies/worldquant-101-alphas/SKILL.md) | Kakushadze, 86 of 101 formulas | 2016 | a signal scan, no pass test |
| [almgren-chriss-execution](strategies/almgren-chriss-execution/SKILL.md) | Almgren, Chriss | 2000 | an execution tool, no pass test |

Six of these come from fund firms (AQR and Bridgewater). The others are academic papers, the Turtle rules, Thorp, and formulas published with WorldQuant's permission.

### The pass test

PASS needs all of these:

1. at least 3 years of returns after publication
2. costs included, and each close-based signal traded at the next day's close
3. a t-stat of 2 or more on the excess return, or on the alpha when the strategy is long-only

With 17 tests, pure noise shows at least one PASS about one time in three. Treat a lone, narrow PASS as a reason to dig, not to trade.

## Tools

| Tool | What it does |
|---|---|
| [idea-lab](strategies/idea-lab/SKILL.md) | Tests a rule of your own. The last years stay locked, every attempt is logged, and the final test runs once |
| [futures-sizing](strategies/futures-sizing/SKILL.md) | How many futures contracts fit an account, and the smallest account for one contract |
| [paper-book](strategies/paper-book/SKILL.md) | Turns the strategies that passed into one unlevered book |
| [paper-journal](strategies/paper-journal/SKILL.md) | A paper account with stops, a loss limit and a benchmark |

From an idea to a record that means something:

```bash
python strategies/idea-lab/strategy.py --name gold-trend --rule trend --universe GLD,SLV --why "funds rebalance slowly"
python strategies/idea-lab/strategy.py --name gold-trend --open-holdout      # once, when you are done changing it
python strategies/paper-journal/strategy.py init --capital 10000
python strategies/paper-journal/strategy.py follow                           # after paper-book, then mark once a day
```

### Futures and commodities

Free continuous futures prices such as `CL=F` jump when the contract rolls, so a backtest on them invents profits. Everything here tests on ETFs that hold real futures, shows the cost of rolling with `futures-curve`, and converts the result to contracts with `futures-sizing`.

## Bots

| Bot | What it shows | Source |
|---|---|---|
| [sec-13f-tracker](bots/sec-13f-tracker/SKILL.md) | Changes in the long stock holdings of 11 funds | SEC EDGAR |
| [insider-buys](bots/insider-buys/SKILL.md) | Open-market insider purchases | SEC Form 4 |
| [cftc-hedge-fund-positioning](bots/cftc-hedge-fund-positioning/SKILL.md) | Leveraged funds in 8 futures markets | CFTC |
| [cftc-commodity-positioning](bots/cftc-commodity-positioning/SKILL.md) | Managed money in 18 commodities | CFTC |
| [futures-curve](bots/futures-curve/SKILL.md) | Contango, backwardation and the yearly cost of rolling | Yahoo Finance |
| [macro-regime](bots/macro-regime/SKILL.md) | Yield curve, credit, Sahm rule, inflation, rates | FRED |
| [vix-term-structure](bots/vix-term-structure/SKILL.md) | The VIX curve and its percentiles | Cboe |
| [short-volume](bots/short-volume/SKILL.md) | Daily short volume against its average | FINRA |
| [factor-monitor](bots/factor-monitor/SKILL.md) | Recent returns of the classic factors | Ken French, AQR |
| [crypto-funding-oi](bots/crypto-funding-oi/SKILL.md) | Perpetual funding and open interest (Binance and Bybit do not serve the US) | Binance, Bybit or OKX |
| [crypto-carry-monitor](bots/crypto-carry-monitor/SKILL.md) | What long coin, short perpetual has paid, against T-bills | Kraken Futures, FRED |
| [options-positioning](bots/options-positioning/SKILL.md) | Put/call ratios, big strikes, skew | Yahoo Finance |
| [earnings-calendar-drift](bots/earnings-calendar-drift/SKILL.md) | Next reports and the last reaction | Yahoo Finance |

13F data is at least 45 days old when a fund files at the deadline, and shows long US positions only. Yahoo data is unofficial and can be wrong or missing.

## Desk guides

The 10 folders in `skills/` are instructions for an agent, **not code**. They describe how to use outside tools, such as [qlib](https://github.com/microsoft/qlib), [gs-quant](https://github.com/goldmansachs/gs-quant) and [ArcticDB](https://github.com/man-group/ArcticDB), that you install yourself. Firm names in the skill names say who wrote the underlying tool or who the method is about. None of those firms is connected to this repo. [head-of-desk](skills/head-of-desk/SKILL.md) is the one to start with.

## Tests

```bash
python -m pip install pytest
python -m pytest -q
```

The tests run offline on synthetic prices. They check the accounting against known answers, that no strategy uses future prices, that noise does not pass, that a planted trend does, and that the documents match the code.

## License

MIT, as in the original. The formulas in `strategies/worldquant-101-alphas/_formulas.py` are the paper's, and WorldQuant keeps its rights in them: the MIT license does not cover that file's formulas.
