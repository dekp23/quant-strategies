---
name: sec-13f-tracker
description: Reads the latest two 13F-HR filings of Citadel Advisors, Bridgewater, Renaissance, Two Sigma, D. E. Shaw, Millennium, AQR, Point72, Jane Street, Elliott and Man Group straight from SEC EDGAR and reports new positions, adds, cuts, exits and what most funds did. Use when the user asks "what did Citadel buy", "13F changes", "hedge fund holdings", or what big funds bought or sold last quarter.
---

# SEC 13F tracker

## What it pulls

Quarterly 13F-HR holdings reports of 11 funds, from [SEC EDGAR](https://www.sec.gov/edgar) (submissions API `https://data.sec.gov/submissions/`, information tables under `https://www.sec.gov/Archives/edgar/data/`). Free, no key. The CIK of every fund is checked against the name EDGAR has on file each run.

Funds: Citadel Advisors, Bridgewater Associates, Renaissance Technologies, Two Sigma Investments, D. E. Shaw, Millennium Management, AQR Capital Management, Point72 Asset Management, Jane Street Group, Elliott Investment Management, Man Group.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r bots/requirements.txt
export SEC_USER_AGENT="Your Name you@example.com"      # Windows: set SEC_USER_AGENT=...
python bots/sec-13f-tracker/bot.py
python bots/sec-13f-tracker/bot.py --funds "Citadel Advisors,Point72" --detail "Citadel Advisors,Point72" --top 15
```

Writes `bots/out/sec-13f-tracker_<date>.csv`. SEC asks for a contact in the User-Agent: the bot stops if `SEC_USER_AGENT` is not set. The bot stays under 10 requests per second.

## Read the report

- **Top by value**: the biggest long stock positions and how many shares changed since last quarter.
- **New positions / Full exits**: CUSIP in this quarter and not the last, or the reverse.
- **Biggest adds / cuts**: share change times the quarter-end price, in dollars (`est_traded`). `shares_chg` is the percent change in shares.
- **Consensus**: how many of the funds added (or cut) the same stock by more than $1M. `funds` is the count, `first_funds` names a few.
- **Splits**: filings are not split adjusted. The bot adjusts last quarter's shares when Yahoo's split calendar lists the split, or when a fund holds exactly the multiple, and the price fits. It names every stock it adjusted. If the calendar cannot be read it says so: then check big changes by hand.
- **New identifiers**: when a company gets a new CUSIP (a merger, a move, a reverse split), every holder looks like a seller of the old one and a buyer of the new one. The bot joins the two when the name and the price match, and leaves them out when the price does not.
- The consensus table only compares funds that have filed for the newest quarter. The others are named.
- Amendments (13F-HR/A) are not read.
- Values are in dollars. Filings before 2023-01-03 reported thousands, the bot multiplies them by 1000. Options rows (puts and calls) and bond principal rows are left out.
- A 13F only shows long US-listed positions, 45 days after quarter end. It is not the fund's whole book. For market makers such as Citadel and Jane Street the stock is often a hedge for options, not a view.

## Schedule

Weekly, Monday 14:00 UTC. Daily at 14:00 UTC in the days around 14 February, 15 May, 14 August and 14 November, the 13F deadlines.

## How the desk uses it

`head-of-desk` reads the consensus table as one input to the watchlist, never as a trade signal on its own.
