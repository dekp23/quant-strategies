#!/usr/bin/env python3
"""futures-curve: the price of each delivery month, contango or backwardation, and what rolling costs or pays a year.

Free, no API key: single contracts from Yahoo Finance (for example CLG27.NYM). Every run is also added to
bots/out/futures-curve_prices_history.csv, month by month, because no free source keeps old curves.
"""
import argparse
import datetime as dt
import logging
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "strategies"))
import _common  # noqa: E402
from _common import head, table, write_out, yf_session  # noqa: E402
from _lib.contracts import CONTRACTS, M, MONTHS  # noqa: E402

DEFAULT = "CL,NG,RB,HO,GC,SI,HG,PL,ZC,ZS,ZW,KC,SB,CC,CT,BTC,ETH"
SEASONAL = {"energy": "NG, RB and HO have seasons", "grains": "old and new crop are different goods"}


def symbols(c, day, months):
    """[(yahoo symbol, delivery month as a date)] of the listed contracts in the next `months` months."""
    out = []
    for k in range(months + 1):
        y, m = day.year + (day.month - 1 + k) // 12, (day.month - 1 + k) % 12 + 1
        if M[m - 1] in c.months:
            out.append((f"{c.root}{M[m - 1]}{y % 100:02d}.{c.suffix}", dt.date(y, m, 1)))
    return out


def finished(index, now=None):
    """The sessions that are over. During the day near months show live prices and far months older ones: that mix is not a curve."""
    now = now or pd.Timestamp.now(tz="America/New_York")
    today_over = (now.hour, now.minute) >= (17, 15)
    return index[[d.date() < now.date() or (d.date() == now.date() and today_over) for d in index]]


def curve(chain, close, volume):
    """DataFrame day, symbol, month, price, volume of the contracts that traded on the root's newest day. All prices are of that one day."""
    syms = [s for s, _ in chain if s in close.columns]
    c = close[syms].where(close[syms] > 0).dropna(how="all")
    if c.empty or (close.index[-1] - c.index[-1]).days > 4:
        return pd.DataFrame()
    day = c.index[-1]
    rows = [dict(day=str(day.date()), symbol=s, month=m, price=float(c.at[day, s]), volume=float(volume.at[day, s]))
            for s, m in chain if s in syms and c.at[day, s] == c.at[day, s] and volume.at[day, s] > 0]
    return pd.DataFrame(rows)


def summary(c, t):
    """Yearly roll yield of a long position between the first two liquid months, and over about a year."""
    # a contract in its last days is hardly traded: start at the first one with a tenth of the largest volume
    live = t[t.volume >= 0.1 * t.volume.max()]
    t = t[t.month >= live.month.iloc[0]].reset_index(drop=True)
    if len(t) < 2:
        return None
    a, b = t.iloc[0], t.iloc[1]
    years = lambda p, q: ((q.month.year - p.month.year) * 12 + q.month.month - p.month.month) / 12
    near = (a.price / b.price) ** (1 / years(a, b)) - 1
    far = t.iloc[min(range(1, len(t)), key=lambda i: abs(years(a, t.iloc[i]) - 1))]
    yr = years(a, far)
    long_ = (a.price / far.price) ** (1 / yr) - 1 if yr >= 0.5 else float("nan")
    use = long_ if long_ == long_ else near
    shape = "backwardation" if use > 0.01 else "contango" if use < -0.01 else "flat"
    return dict(root=c.root, name=c.name, front=a.symbol.split(".")[0], price=a.price, next=b.symbol.split(".")[0], roll_next_pct=near * 100,
                roll_year_pct=long_ * 100, shape=shape, months=len(t))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--roots", default=DEFAULT, help="comma list of full-size roots. Known: " + ", ".join(CONTRACTS))
    ap.add_argument("--months", type=int, default=14, help="how far out to look (default 14)")
    ap.add_argument("--detail", default="", help="print every month of these roots, for example CL,NG")
    a = ap.parse_args()
    roots = [r.strip().upper() for r in a.roots.split(",") if r.strip()]
    bad = [r for r in roots if r not in CONTRACTS]
    if bad:
        sys.exit(f"unknown root(s): {', '.join(bad)}")
    import yfinance as yf
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)      # expired and unlisted months are expected
    chains = {r: symbols(CONTRACTS[r], dt.date.today(), a.months) for r in roots}
    every = [s for ch in chains.values() for s, _ in ch]
    raw = yf.download(every, period="10d", progress=False, auto_adjust=False, group_by="column", threads=True, session=yf_session())
    if raw is None or raw.empty:
        sys.exit("Yahoo returned no contract prices")
    close, volume = raw["Close"], raw["Volume"]
    days = finished(close.dropna(how="all").index)
    if not len(days):
        sys.exit("no finished session in the data")
    close, volume = close.loc[days], volume.loc[days]
    rows, curves, none = [], {}, []
    for r in roots:
        t = curve(chains[r], close, volume)
        s = summary(CONTRACTS[r], t) if len(t) >= 2 else None
        if s:
            rows.append(s)
            curves[r] = t
        else:
            none.append(r)
    if not rows:
        sys.exit("no curve has two fresh contracts")
    r = pd.DataFrame(rows).sort_values("roll_year_pct", ascending=False, na_position="last")
    head(f"Futures curves, closes of {days[-1].date()} (Yahoo Finance)")
    v = r.copy()
    v["price"] = v.price.map("{:,.4g}".format)
    for c in ("roll_next_pct", "roll_year_pct"):
        v[c] = v[c].map(lambda x: "-" if x != x else f"{x:+.1f}%")
    print(table(v))
    print("\nroll_*_pct = what a LONG position earns (+) or loses (-) a year if the curve does not move: next month, and about a year out.")
    print("A short position has the opposite sign. roll_next is jumpy: " + "; ".join(SEASONAL.values()) + ". Prefer roll_year.")
    old = [f"{r} {t.day.iloc[0]}" for r, t in curves.items() if t.day.iloc[0] != str(days[-1].date())]
    if old:
        print("Older closes: " + ", ".join(old))
    jumps = [f"{x.symbol.split('.')[0]} to {y.symbol.split('.')[0]} {y.price / x.price - 1:+.0%}" for t in curves.values()
             for x, y in zip(t.itertuples(), t.iloc[1:].itertuples()) if abs(y.price / x.price - 1) > 0.10]
    if jumps:
        print("Large steps between neighbouring months, a season or a wrong price, check before use: " + ", ".join(jumps))
    if none:
        print("No usable curve: " + ", ".join(none))
    for d in [x.strip().upper() for x in a.detail.split(",") if x.strip()]:
        if d in curves:
            t = curves[d].copy()
            t["month"] = t.month.map(lambda x: x.strftime("%b %Y"))
            t["vs_first"] = (t.price / t.price.iloc[0] - 1).map("{:+.1%}".format)
            t["price"], t["volume"] = t.price.map("{:,.5g}".format), t.volume.map("{:,.0f}".format)
            print(f"\n{CONTRACTS[d].name}")
            print(table(t))
    write_out("futures-curve", df=r)
    h = _common.OUT_DIR / "futures-curve_prices_history.csv"
    new = pd.concat([t.assign(root=k) for k, t in curves.items()], ignore_index=True)
    if h.is_file():
        new = pd.concat([pd.read_csv(h), new], ignore_index=True).drop_duplicates(["day", "symbol"], keep="last")
    new.to_csv(h, index=False)
    print(f"history: {new.day.nunique()} days saved in {h.name}")


if __name__ == "__main__":
    t0 = time.time()
    main()
    print(f"done in {time.time() - t0:.0f}s")
