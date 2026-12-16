"""AQR / Koijen-Moskowitz-Pedersen-Vrugt currency carry (paper "Carry", currency block only).

Each month: rank nine currencies against the US dollar by their 3-month interbank rate minus the US rate,
weight = rank minus the middle rank, scaled to $1 long and $1 short. Return = spot move + interest differential.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from _lib import bt, cli, data

SLUG = "aqr-carry-currency"
PUBLISHED = 2018
# currency: (yfinance pair, True if quoted as foreign per USD, FRED 3-month interbank rate id)
FX = {
    "EUR": ("EURUSD=X", False, "IR3TIB01EZM156N"), "GBP": ("GBPUSD=X", False, "IR3TIB01GBM156N"),
    "JPY": ("USDJPY=X", True, "IR3TIB01JPM156N"), "AUD": ("AUDUSD=X", False, "IR3TIB01AUM156N"),
    "NZD": ("NZDUSD=X", False, "IR3TIB01NZM156N"), "CAD": ("USDCAD=X", True, "IR3TIB01CAM156N"),
    "CHF": ("USDCHF=X", True, "IR3TIB01CHM156N"), "NOK": ("USDNOK=X", True, "IR3TIB01NOM156N"),
    "SEK": ("USDSEK=X", True, "IR3TIB01SEM156N"),
}
USD_RATE = "IR3TIB01USM156N"
MAX_STALE = 92           # days a rate may be carried forward after its next one was due


def rate_daily(series_id, index):
    s = data.fred(series_id).copy()
    # FRED stamps a monthly average on the first of its month and publishes it weeks later:
    # treat it as known only at the end of the following month
    s.index = s.index + pd.offsets.MonthEnd(0) + pd.offsets.MonthEnd(1)
    full = index.union(s.index)
    out = s.reindex(full).ffill()
    known = pd.Series(s.index, index=s.index).reindex(full).ffill()
    return out.where((full - pd.DatetimeIndex(known)).days <= 31 + MAX_STALE).reindex(index) / 100.0


def carry_weights(carry_row):
    c = carry_row.dropna()
    if len(c) < 4:
        return None
    z = c.rank()
    dz = z - (len(c) + 1) / 2.0
    return dz / dz.clip(lower=0).sum()


def main():
    p = cli.parser(__doc__, "2005-01-01")
    args = p.parse_args()
    start = pd.Timestamp(args.start)
    pairs = [v[0] for v in FX.values()]
    px = data.prices(pairs, (start - pd.DateOffset(months=2)).strftime("%Y-%m-%d"))
    spot = pd.DataFrame({k: (1.0 / px[v[0]] if v[1] else px[v[0]]) for k, v in FX.items() if v[0] in px.columns})
    data.fred_many([USD_RATE] + [FX[k][2] for k in spot.columns])   # warm the cache in parallel
    usd = rate_daily(USD_RATE, spot.index)
    rates, last_obs = {}, {}
    for k in spot.columns:
        rates[k] = rate_daily(FX[k][2], spot.index)
        last_obs[k] = data.fred(FX[k][2]).index[-1].strftime("%Y-%m")
    rates = pd.DataFrame(rates)
    diff = rates.sub(usd, axis=0)
    days = pd.Series(spot.index, index=spot.index).diff().dt.days.fillna(0)
    rets = spot.pct_change(fill_method=None) + diff.shift(1).mul(days / 365.0, axis=0)   # spot move plus interest for the days held
    dates = bt.rebalance_dates(spot.index, start)
    W = pd.DataFrame({d: carry_weights(diff.loc[d]) for d in dates}).T
    ret, to = bt.run_weights(rets, W, args.cost_bps, args.lag_days)
    ew = spot.pct_change(fill_method=None).mean(axis=1).loc[ret.index]
    print(f"{spot.shape[1]} currencies vs USD, cost {args.cost_bps:g} bps\n")
    bt.show({"FX carry, rank-weighted": (ret, to), "equal-weight long foreign (spot)": (ew, None)},
            ["rates are monthly FRED 3-month interbank series; last observation by currency: "
             + ", ".join(f"{k} {v}" for k, v in last_obs.items()),
             "each month's rate is used one month late, as in real life; a currency is dropped once its rate is about three months overdue"])
    bt.verdict(SLUG, ret, PUBLISHED)
    d = spot.index[-1]
    old = [k for k in diff.columns if pd.isna(diff.loc[d, k])]
    if old:
        print(f"\nWARNING no current interest rate, not traded today: {', '.join(old)}")
    w = carry_weights(diff.loc[d])
    if w is None:
        print("too few currencies with a current rate: no positions today")
        return
    pos = pd.DataFrame({"weight": w, "carry_pct": diff.loc[d].reindex(w.index) * 100}).sort_values("weight")
    print(f"\npositions as of {d.date()} (long/short the currency against USD)")
    print(pos.round(4).to_string())
    bt.save_positions(SLUG, pos, rets)


if __name__ == "__main__":
    main()
