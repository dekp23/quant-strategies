"""Commodity momentum (Miffre and Rallis, "Momentum strategies in commodity futures markets", 2007) on commodity ETFs.

Each month: rank the commodities on their past return, buy the top third and short the bottom third, equal weights.
The ETFs hold and roll real futures, so the cost of rolling is in their returns. Free continuous futures prices are not
used for testing: they jump when the contract changes, and those jumps are not returns anyone earned.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from _lib import bt, cli, data

SLUG = "commodity-momentum"
PUBLISHED = 2007
ETFS = ["USO", "UGA", "UNG", "GLD", "SLV", "PPLT", "PALL", "CPER", "CORN", "SOYB", "WEAT", "CANE"]


def weights(px, dates, months):
    r = bt.lookback_return(px, dates, months)
    n = r.notna().sum(axis=1)
    k = (n // 3).where(n >= 6, 0)
    up, down = r.rank(axis=1, ascending=False), r.rank(axis=1, ascending=True)
    long_ = up.le(k, axis=0).astype(float)
    short = down.le(k, axis=0).astype(float)
    return (long_ - short).div(2 * k.replace(0, np.nan), axis=0).dropna(how="all").fillna(0.0)     # 0.5 long, 0.5 short


def main():
    p = cli.parser(__doc__, "2008-01-01", ETFS, cost_bps=10.0)
    p.add_argument("--lookback", type=int, default=12, help="ranking period in months (the paper tests 1 to 12; default %(default)s)")
    args = p.parse_args()
    start = pd.Timestamp(args.start)
    px = data.prices(cli.tickers(args), (start - pd.DateOffset(months=args.lookback + 3)).strftime("%Y-%m-%d"))
    rets = px.pct_change(fill_method=None)
    W = weights(px, bt.rebalance_dates(px.index, start), args.lookback)
    if W.empty:
        sys.exit("fewer than six commodities with enough history: nothing to rank")
    ret, to = bt.run_weights(rets, W, args.cost_bps, args.lag_days)
    print(f"{px.shape[1]} commodity ETFs, {args.lookback}-month ranks, top and bottom third, cost {args.cost_bps:g} bps\n")
    bt.show({"Commodity momentum": (ret, to)},
            ["no borrow fee is charged on the shorts, and some of these ETFs are hard to borrow",
             f"first month with at least six commodities: {W.index[0].date()}"])
    bt.verdict(SLUG, ret, PUBLISHED)
    d = px.index[-1:]
    w = weights(px, d, args.lookback)
    if w.empty:
        print("too few commodities with a full history today: no positions")
        return
    pos = pd.DataFrame({"weight": w.iloc[0], "past_return": bt.lookback_return(px, d, args.lookback).iloc[0], "last_close": px.iloc[-1]})
    print(f"\npositions as of {d[0].date()} (negative = short)")
    print(pos.sort_values("past_return", ascending=False).round(4).to_string())
    bt.save_positions(SLUG, pos, rets)


if __name__ == "__main__":
    main()
