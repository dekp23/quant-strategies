"""Pairs trading, distance method (Gatev, Goetzmann, Rouwenhorst; NBER 7032, RFS 2006) on a large-cap US stock list.

Formation 12 months: match stocks by the smallest squared distance between their normalised total-return indexes,
keep the closest pairs. Trading 6 months: open a pair when the spread passes 2 formation standard deviations
(short the higher, long the lower), close when it crosses zero, force-close on the last day of the period.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from _lib import bt, cli, data
from _lib.universes import SECTOR_OF, SP65

SLUG = "pairs-trading-gatev"
PUBLISHED = 2006
FORM, TRADE = 252, 126        # 12 months formation, 6 months trading


def pick_pairs(close, volume, npairs, same_sector):
    ok = close.notna().all() & (volume > 0).all()                 # no stock with a no-trade day in formation
    c = close.loc[:, ok]
    n = c / c.iloc[0]                                              # normalised cumulative total-return index
    a = n.values
    sq = (a ** 2).sum(axis=0)
    ssd = sq[:, None] + sq[None, :] - 2 * a.T @ a
    names = list(c.columns)
    cand = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if same_sector and SECTOR_OF.get(names[i]) != SECTOR_OF.get(names[j]):
                continue
            cand.append((ssd[i, j], names[i], names[j]))
    cand.sort()
    out = []
    for dist, x, y in cand[:npairs]:
        sd = (n[x] - n[y]).std()
        out.append((x, y, dist, sd, c[x].iloc[0], c[y].iloc[0]))
    return out


def trade_states(spread, sd, k=2.0, complete=True):
    """Position of the pair per day: +1 = short x / long y (spread above k sd), -1 = the reverse, 0 = flat.

    complete: the trading period is over, so a pair that never crossed is closed on its last day.
    """
    pos = np.zeros(len(spread))
    cur, side = 0, 0
    s = spread.values
    for t in range(len(s)):
        if cur == 0:
            if s[t] > k * sd:
                cur, side = 1, 1
            elif s[t] < -k * sd:
                cur, side = -1, -1
        else:
            crossed = (side == 1 and s[t] <= 0) or (side == -1 and s[t] >= 0)
            if crossed:
                cur = 0
        pos[t] = cur
    if complete:
        pos[-1] = 0                                                # no crossing: close on the last day
    return pos


def main():
    p = cli.parser(__doc__, "2012-01-01", SP65)
    p.add_argument("--pairs", type=int, default=20, help="number of closest pairs traded per period (paper: 5 and 20)")
    p.add_argument("--same-sector", action="store_true", help="only pair stocks of the same sector")
    args = p.parse_args()
    tick = cli.tickers(args)
    start = pd.Timestamp(args.start)
    d = data.prices(tick, (start - pd.DateOffset(months=15)).strftime("%Y-%m-%d"), ohlcv=True)
    close, vol = d["close"], d["volume"].reindex(columns=d["close"].columns)
    rets = close.pct_change(fill_method=None)
    first = int(close.index.searchsorted(start))
    first = max(first, FORM)
    W = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    lag = args.lag_days
    book = []                                                      # pairs of the period still running at the last close
    for t0 in range(first, len(close) - 1, TRADE):
        form = slice(t0 - FORM, t0)
        pairs = pick_pairs(close.iloc[form], vol.iloc[form], args.pairs, args.same_sector)
        t1 = min(t0 + TRADE, len(close))
        complete = t0 + TRADE <= len(close)
        book = []
        for x, y, dist, sd, bx, by in pairs:
            tr = close.iloc[t0:t1]
            spread = tr[x] / bx - tr[y] / by                       # same normalisation base as in formation
            state = pd.Series(trade_states(spread, sd, complete=complete), index=tr.index)
            pos = state.shift(lag).fillna(0.0)                     # trade `lag` days after the signal
            if complete:
                pos.iloc[-1] = 0.0                                 # the forced close is known in advance: no delay
            book.append((x, y, float(spread.iloc[-1] / sd), float(state.iloc[-1])))
            W.loc[tr.index, x] -= pos / len(pairs)            # pos = +1: short x, long y
            W.loc[tr.index, y] += pos / len(pairs)
    ret, to = bt.run_daily(rets, W, args.cost_bps, lag=0)        # the delay is already in W
    print(f"{close.shape[1]} stocks, top {args.pairs} pairs per 6-month period, entry 2 sd, cost {args.cost_bps:g} bps\n")
    bt.show({"Pairs (distance method)": (ret, to)},
            ["capital is split evenly across the pairs of the period; each leg is held at constant weight while open",
             "today's mega caps only: the history is survivor-biased"])
    bt.verdict(SLUG, ret, PUBLISHED)
    open_now = pd.DataFrame([dict(stock_x=x, stock_y=y, spread_in_sd=z, side="short x / long y" if s > 0 else "long x / short y")
                             for x, y, z, s in book if s != 0], columns=["stock_x", "stock_y", "spread_in_sd", "side"])
    print(f"\npairs the backtest holds as of {close.index[-1].date()} ({len(book)} pairs in the running 6-month period)")
    print(open_now.round(3).to_string(index=False) if len(open_now) else "none open")
    bt.save_positions(SLUG, open_now.set_index("stock_x"))
    t0 = len(close)
    pairs = pick_pairs(close.iloc[t0 - FORM:], vol.iloc[t0 - FORM:], args.pairs, args.same_sector)
    rows = []
    for x, y, dist, sd, bx, by in pairs:
        z = (close[x].iloc[-1] / bx - close[y].iloc[-1] / by) / sd
        act = "short %s / long %s" % (x, y) if z > 2 else "long %s / short %s" % (x, y) if z < -2 else "wait"
        rows.append(dict(stock_x=x, stock_y=y, distance=dist, spread_in_sd=z, action=act))
    pos = pd.DataFrame(rows)
    print(f"\nwhat a NEW 6-month period formed on {close.index[-1].date()} would trade (a preview, not the positions above)")
    print(pos.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
