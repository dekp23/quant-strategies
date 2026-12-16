#!/usr/bin/env python3
"""crypto-carry-monitor: what holding a coin and shorting its perpetual future has paid in funding, after costs, against T-bills.

Free, no API key: hourly funding from Kraken Futures (about the last year, the API keeps no more) and the 3-month
T-bill from FRED. One year is too short to test a strategy, so this is a monitor, not a signal.
"""
import argparse
import io
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import get_json, head, http_get, table, write_out  # noqa: E402

URL = "https://futures.kraken.com/derivatives/api/v3/historical-funding-rates"
COINS = {"BTC": "PF_XBTUSD", "ETH": "PF_ETHUSD", "SOL": "PF_SOLUSD"}
HOURS = 24 * 365


def funding(symbol):
    """Hourly funding as a share of the position. Positive: longs pay shorts, so the short leg of the carry is paid."""
    j = get_json(URL, params={"symbol": symbol}, ttl_hours=3, timeout=60)
    if not j.get("rates"):
        raise RuntimeError(f"no funding rates for {symbol}: {j.get('error', j.get('result'))}")
    d = pd.DataFrame(j["rates"])
    s = pd.Series(pd.to_numeric(d.relativeFundingRate).values, index=pd.to_datetime(d.timestamp, utc=True)).sort_index()
    return s[~s.index.duplicated()]


def stats(s, cost_bps):
    """Yearly rates in percent. cost_bps: all four trades of the round trip (buy and sell the coin, short and cover the future)."""
    end = s.index[-1]
    rate = lambda days: s[s.index > end - pd.Timedelta(days=days)].mean() * HOURS * 100
    have = (end - s.index[0]).days
    total = s.sum() * 100
    daily = s.resample("D").sum()
    month = daily.rolling(30).sum()
    now30 = rate(30)
    return dict(last_7d=rate(7), last_30d=now30, last_90d=rate(90) if have >= 85 else float("nan"), all_days=have, all_yearly=s.mean() * HOURS * 100,
                kept_after_cost=(total - cost_bps / 100) * 365 / max(have, 1), worst_30d=month.min() * 100, hours_negative=(s < 0).mean() * 100,
                breakeven_days=cost_bps / 100 / (now30 / 365) if now30 > 0 else float("inf"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--coins", default="BTC,ETH,SOL", help="comma list from: " + ", ".join(COINS))
    ap.add_argument("--cost-bps", type=float, default=80.0, help="cost of the whole round trip, four trades, in bps of the position (default 80)")
    a = ap.parse_args()
    coins = [c.strip().upper() for c in a.coins.split(",") if c.strip()]
    bad = [c for c in coins if c not in COINS]
    if bad:
        sys.exit(f"unknown coin(s): {', '.join(bad)}")
    try:
        t = pd.read_csv(io.StringIO(http_get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": "DTB3"}, ttl_hours=12)))
        bill = float(pd.to_numeric(t.iloc[:, 1], errors="coerce").dropna().iloc[-1])
    except Exception as e:
        print(f"T-bill rate not available: {e}")
        bill = float("nan")
    rows, end = [], None
    for c in coins:
        try:
            s = funding(COINS[c])
        except Exception as e:
            print(f"{c}: failed: {e}")
            continue
        end = s.index[-1]
        rows.append(dict(coin=c, **stats(s, a.cost_bps)))
    if not rows:
        sys.exit("no funding data")
    r = pd.DataFrame(rows)
    head(f"Crypto carry: long coin, short perpetual (Kraken Futures funding to {end:%Y-%m-%d %H:%M} UTC)")
    v = r.copy()
    for c in ("last_7d", "last_30d", "last_90d", "all_yearly", "kept_after_cost", "worst_30d"):
        v[c] = v[c].map(lambda x: "-" if x != x else f"{x:+.1f}%")
    v["hours_negative"] = v.hours_negative.map("{:.0f}%".format)
    v["breakeven_days"] = v.breakeven_days.map(lambda x: "never" if x == float("inf") else f"{x:.0f}")
    print(table(v))
    print(f"\nRates are per year, except worst_30d (the sum over the worst 30 days). kept_after_cost = held the whole period, minus {a.cost_bps:g} bps. breakeven_days = days at the 30-day rate to earn the costs back.")
    if bill == bill:
        print(f"3-month T-bill: {bill:.2f}% a year, with none of the risks below.")
        for x in r.itertuples():
            print(f"  {x.coin}: carry after costs {'beat' if x.kept_after_cost > bill else 'did NOT beat'} the T-bill ({x.kept_after_cost:+.1f}% against {bill:.1f}%)")
    print("Not in these numbers: the exchange failing, the short being liquidated in a rally while the coin sits elsewhere, and the margin that earns nothing.")
    write_out("crypto-carry-monitor", df=r)


if __name__ == "__main__":
    t0 = time.time()
    main()
    print(f"done in {time.time() - t0:.0f}s")
