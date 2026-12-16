"""Crypto time-series momentum (Liu and Tsyvinski, "Risks and Returns of Cryptocurrency", 2021) on Bitcoin and Ether.

The paper finds that a coin's return over the past one to four weeks helps predict the next weeks. The trading rule is
ours: every week hold each coin in proportion to how many of its 1-, 2-, 3- and 4-week returns are positive, the rest
in cash. Long only, no leverage, no shorting.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from _lib import bt, cli, data

SLUG = "crypto-trend"
PUBLISHED = 2021
COINS = ["BTC-USD", "ETH-USD"]      # more coins would mean picking today's survivors
LOOKBACKS = (7, 14, 21, 28)
PPY = 365


def weights(px, dates):
    """1/N per coin, times the share of look-backs with a positive return. NaN history counts as not positive."""
    score = sum((px / px.shift(n) - 1 > 0).astype(float) for n in LOOKBACKS) / len(LOOKBACKS)
    alive = px.notna() & px.shift(max(LOOKBACKS)).notna()
    w = score.where(alive, 0.0).div(alive.sum(axis=1).clip(lower=1), axis=0)
    return w.reindex(dates)


def main():
    p = cli.parser(__doc__, "2015-01-01", COINS, cost_bps=25.0)
    args = p.parse_args()
    start = pd.Timestamp(args.start)
    px = data.prices(cli.tickers(args), (start - pd.DateOffset(months=3)).strftime("%Y-%m-%d"))
    rets = px.pct_change(fill_method=None)
    rf = data.risk_free_daily(px.index)
    ex = rets.sub(rf, axis=0)
    sundays = px.index[(px.index.day_of_week == 6) & (px.index >= start)]
    W = weights(px, sundays)
    ret, to = bt.run_weights(ex, W, args.cost_bps, args.lag_days, PPY)
    ret = ret + rf.loc[ret.index]
    alive = px.reindex(sundays).notna()
    hold, th = bt.run_weights(ex, alive.div(alive.sum(axis=1), axis=0), args.cost_bps, args.lag_days, PPY)
    hold = hold + rf.loc[hold.index]
    print(f"{', '.join(px.columns)}, weekly, look-backs {LOOKBACKS} days, cost {args.cost_bps:g} bps per side\n")
    bt.show({"Crypto trend, long or cash": (ret, to, PPY), "hold the same coins": (hold, th, PPY)},
            ["Bitcoin and Ether were picked knowing that they survived",
             "25 bps is a typical taker fee on a large US exchange at low volume; check your own"],
            rf=rf, funded=("Crypto trend, long or cash", "hold the same coins"))
    bt.verdict(SLUG, ret, PUBLISHED, rf=rf, bench=hold, ppy=PPY)
    d = px.index[-1:]
    pos = pd.DataFrame({"weight": weights(px, d).iloc[0], "last_close": px.iloc[-1]})
    for n in LOOKBACKS:
        pos[f"ret_{n}d"] = (px / px.shift(n) - 1).iloc[-1]
    print(f"\npositions as of {d[0].date()} (share of capital, the rest in cash)")
    print(pos.round(4).to_string())
    bt.save_positions(SLUG, pos, rets)


if __name__ == "__main__":
    main()
