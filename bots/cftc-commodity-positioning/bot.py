#!/usr/bin/env python3
"""cftc-commodity-positioning: Managed Money (hedge funds and CTAs) net positions in commodity futures, from the CFTC's
Disaggregated Commitments of Traders report. Free, no API key."""
import argparse
import datetime as dt
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import get_json, head, table, write_out  # noqa: E402

URL = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"  # Disaggregated, futures only
MARKETS = {  # label -> (CFTC contract market code, word that must be in the CFTC's own name)
    "WTI crude": ("067651", "WTI"), "Natural gas": ("023651", "NAT GAS"), "Gasoline": ("111659", "GASOLINE"), "Heating oil": ("022651", "ULSD"),
    "Gold": ("088691", "GOLD"), "Silver": ("084691", "SILVER"), "Copper": ("085692", "COPPER"), "Platinum": ("076651", "PLATINUM"),
    "Corn": ("002602", "CORN"), "Soybeans": ("005602", "SOYBEANS"), "Wheat (SRW)": ("001602", "WHEAT"), "Soybean oil": ("007601", "SOYBEAN OIL"),
    "Coffee": ("083731", "COFFEE"), "Sugar": ("080732", "SUGAR"), "Cocoa": ("073732", "COCOA"), "Cotton": ("033661", "COTTON"),
    "Live cattle": ("057642", "CATTLE"), "Lean hogs": ("054642", "HOGS"),
}


def load(code, word, years):
    since = (dt.date.today() - dt.timedelta(days=365 * years + 14)).isoformat()
    rows = get_json(URL, params={
        "$where": f"cftc_contract_market_code='{code}' AND report_date_as_yyyy_mm_dd >= '{since}'",
        "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": 60 * years + 10,
        "$select": "market_and_exchange_names,report_date_as_yyyy_mm_dd,open_interest_all,m_money_positions_long_all,m_money_positions_short_all",
    }, ttl_hours=6)
    df = pd.DataFrame(rows)
    if df.empty:
        raise RuntimeError("no rows for code " + code)
    name = df.market_and_exchange_names.iloc[0]
    if word not in name.upper():
        raise RuntimeError(f"code {code} is '{name}', expected {word}")
    df = df.rename(columns={"m_money_positions_long_all": "long", "m_money_positions_short_all": "short", "open_interest_all": "oi"})
    for c in ("long", "short", "oi"):
        df[c] = pd.to_numeric(df[c])
    df["date"] = pd.to_datetime(df.report_date_as_yyyy_mm_dd).dt.date
    df["net"] = df.long - df.short
    df["net_pct_oi"] = df.net / df.oi * 100
    return df.sort_values("date").reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--years", type=int, default=3, help="history for the percentile (default 3)")
    ap.add_argument("--markets", default="all", help="comma list of labels; default all: " + ", ".join(MARKETS))
    a = ap.parse_args()
    labels = list(MARKETS) if a.markets == "all" else [x.strip() for x in a.markets.split(",")]
    bad = [x for x in labels if x not in MARKETS]
    if bad:
        sys.exit(f"unknown market(s): {', '.join(bad)}")
    out = []
    for lab in labels:
        try:
            df = load(*MARKETS[lab], a.years)
        except Exception as e:
            print(f"{lab}: failed: {e}")
            continue
        if len(df) < 2:
            continue
        x, p = df.iloc[-1], df.iloc[-2]
        # the percentile is on the share of open interest: the number of contracts grows and shrinks with the market
        out.append(dict(market=lab, report_date=str(x.date), long=int(x.long), short=int(x.short), net=int(x.net), net_wk_chg=int(x.net - p.net),
                        net_pct_oi=x.net_pct_oi, pctile=float((df.net_pct_oi <= x.net_pct_oi).mean() * 100), weeks=len(df)))
    if not out:
        sys.exit("no data")
    r = pd.DataFrame(out).sort_values("pctile")
    head(f"CFTC Disaggregated report: Managed Money in commodities, report date {r.report_date.max()}")
    v = r.drop(columns="weeks")
    for c in ("long", "short"):
        v[c] = v[c].map("{:,}".format)
    for c in ("net", "net_wk_chg"):
        v[c] = v[c].map("{:+,}".format)
    v["net_pct_oi"], v["pctile"] = v.net_pct_oi.map("{:+.1f}%".format), v.pctile.map("{:.0f}".format)
    print(table(v.rename(columns={"pctile": f"pctile_{a.years}y"})))
    lo, hi = r[r.pctile <= 10], r[r.pctile >= 90]
    print(f"\npctile = share of the last {a.years} years of weekly readings at or below today's, on net as a share of open interest.")
    print("Crowded short (bottom decile): " + (", ".join(lo.market) or "none") + ". Crowded long (top decile): " + (", ".join(hi.market) or "none") + ".")
    print("Crowded says many funds are on one side. It does not say when, or whether, that turns.")
    write_out("cftc-commodity-positioning", df=r)


if __name__ == "__main__":
    t = time.time()
    main()
    print(f"done in {time.time() - t:.0f}s")
