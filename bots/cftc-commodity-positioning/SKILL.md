---
name: cftc-commodity-positioning
description: Shows net positions of Managed Money (hedge funds and CTAs) in 18 commodity futures with the weekly change and the 3-year percentile, from the CFTC's Disaggregated report. Use when the user asks "how are funds positioned in oil", "is gold crowded", "managed money", or for commodity COT data. For stock index, rates and FX futures use cftc-hedge-fund-positioning.
---

# cftc-commodity-positioning

## What it pulls

The CFTC's Disaggregated Commitments of Traders report, futures only, dataset `72hh-3qpy` of the [public reporting site](https://publicreporting.cftc.gov/). Free, no key. Energy, metals, grains, softs and livestock.

## Run

```bash
cd "${CLAUDE_PLUGIN_ROOT}"   # only when installed as a Claude Code plugin; in a clone, stay in the repo root
python -m pip install -r bots/requirements.txt
python bots/cftc-commodity-positioning/bot.py
python bots/cftc-commodity-positioning/bot.py --markets "WTI crude,Gold,Corn" --years 5
```

Writes `bots/out/cftc-commodity-positioning_<date>.csv`. Each market code is checked against the CFTC's own name on every run.

## Read the report

- **net_pct_oi**: long minus short contracts as a share of all open contracts.
- **pctile**: where that share sits in the last 3 years. 0 is the most short, 100 the most long.
- The last lines name the crowded markets, the top and bottom tenth.

The report is as of Tuesday and comes out on Friday.

## Schedule

Weekly, Friday 21:30 UTC.

## How the desk uses it

Compare it with a planned commodity trade. Joining a crowded side means many others may want out at the same time. Crowded is not a reason to bet against them.
