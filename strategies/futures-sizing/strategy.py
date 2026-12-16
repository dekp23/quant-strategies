"""How many futures contracts fit an account: risk per contract, leverage, and the smallest account for one contract.

contracts = floor(account x risk% / (stop distance x dollars per point)), and never more notional than the leverage cap.
The stop is a multiple of N, the 20-day average true range. This sizes a position. It does not say whether to take it.
"""
import argparse
import math
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from _lib import bt, data
from _lib.contracts import BY_ETF, CONTRACTS, lookup

SLUG = "futures-sizing"
DEFAULT = "MES,MNQ,M2K,MCL,MNG,MGC,SIL,MHG,MZC,MZS,MZW,MBT,MET"


def size(account, risk, price, per_point, n, stop_n, max_gross):
    """dict with the contract count by risk and by leverage, and the account needed for a single contract."""
    stop, notional = stop_n * n, price * per_point
    loss = stop * per_point
    by_risk, by_gross = math.floor(account * risk / loss + 1e-9), math.floor(account * max_gross / notional + 1e-9)
    c = min(by_risk, by_gross)
    return dict(price=price, N=n, stop_distance=stop, loss_per_contract=loss, notional=notional, contracts=c,
                risk_pct=c * loss / account * 100, leverage=c * notional / account,
                min_account=max(loss / risk, notional / max_gross), limited_by="-" if c else ("leverage" if by_risk else "risk"))


def atr(h, l, c, n=20):
    pc = c.shift(1)
    return pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1).rolling(n).mean().iloc[-1]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--contracts", default=DEFAULT, help="comma list of roots, full size or micro (default: the common micros). Known: " + ", ".join(CONTRACTS))
    p.add_argument("--account", type=float, default=10000.0, help="account size in dollars (default %(default)s)")
    p.add_argument("--risk-pct", type=float, default=bt.MAX_RISK * 100, help="percent of the account lost at the stop (default %(default)s)")
    p.add_argument("--stop-n", type=float, default=2.0, help="stop distance in N (default %(default)s)")
    p.add_argument("--max-gross", type=float, default=bt.MAX_GROSS, help="cap on notional / account (default %(default)s: no leverage)")
    p.add_argument("--from-strategy", default="", help="also turn the ETF positions of this strategy into contracts, e.g. commodity-momentum")
    args = p.parse_args()
    if min(args.account, args.risk_pct, args.stop_n, args.max_gross) <= 0:
        sys.exit("account, risk, stop and leverage cap must be positive")
    roots = [r.strip().upper() for r in args.contracts.split(",") if r.strip()]
    bad = [r for r in roots if not lookup(r)]
    if bad:
        sys.exit(f"unknown contract: {', '.join(bad)}")
    yahoo = {r: lookup(r)[2] for r in roots}
    d = data.prices(sorted(set(yahoo.values())), (date.today() - timedelta(days=120)).isoformat(), ohlcv=True)
    rows = {}
    for r in roots:
        y = yahoo[r]
        if y not in d["close"].columns:
            continue
        o = pd.DataFrame({k: d[k][y] for k in ("high", "low", "close")}).dropna()
        n = atr(o.high, o.low, o.close)
        if not np.isfinite(n) or n <= 0:
            continue
        rows[r] = dict(name=lookup(r)[0].name, **size(args.account, args.risk_pct / 100, float(o.close.iloc[-1]), lookup(r)[1], float(n), args.stop_n, args.max_gross))
    if not rows:
        sys.exit("no futures prices")
    t = pd.DataFrame(rows).T
    print(f"closes of {d['close'].index[-1].date()}")
    print(f"account ${args.account:,.0f}, risk {args.risk_pct:g}% (${args.account * args.risk_pct / 100:,.0f}) at a stop of {args.stop_n:g} N, notional at most {args.max_gross:g}x\n")
    show = t.copy()
    for c, f in (("price", "{:,.2f}"), ("N", "{:,.3g}"), ("stop_distance", "{:,.3g}"), ("loss_per_contract", "${:,.0f}"), ("notional", "${:,.0f}"),
                 ("risk_pct", "{:.2f}%"), ("leverage", "{:.2f}x"), ("min_account", "${:,.0f}")):
        show[c] = show[c].map(f.format)
    print(show.to_string())
    print("\nmin_account = smallest account that can hold ONE contract inside both limits. limited_by = what allows none.")
    print("Not included: margin (your broker sets it), gaps through the stop, and the roll when the contract expires.")
    if args.from_strategy:
        from_strategy(args, d)
    bt.save_positions(SLUG, t)
    bt.no_verdict(SLUG, "a calculator, it has no return to test")


def from_strategy(args, d):
    p = data.OUT / f"{args.from_strategy}_positions.csv"
    if not p.is_file():
        sys.exit(f"no positions file for {args.from_strategy}: run that strategy first")
    df = pd.read_csv(p, index_col=0)
    if "paper_weight" not in df:
        sys.exit(f"{args.from_strategy} writes no weights")
    need = {e: BY_ETF[e] for e in df.index if e in BY_ETF and df.paper_weight[e]}
    miss = [f"{c.root}=F" for c in need.values() if f"{c.root}=F" not in d["close"].columns]
    px = d["close"].ffill().iloc[-1]
    if miss:
        px = pd.concat([px, data.prices(miss, (date.today() - timedelta(days=30)).isoformat()).ffill().iloc[-1]])
    rows = []
    for e, c in need.items():
        root, m = (c.micro, c.micro_mult) if c.micro else (c.root, c.mult)
        price = px.get(f"{c.root}=F")
        if price is None or not np.isfinite(price):
            continue
        want = df.paper_weight[e] * args.account
        k = int(want / (price * m * c.unit))                   # towards zero: never more than asked
        rows.append(dict(etf=e, contract=root, target_dollars=round(want), one_contract=round(price * m * c.unit), contracts=k, held_dollars=round(k * price * m * c.unit)))
    print(f"\n{args.from_strategy} on this account, whole contracts only (paper_weight, no leverage)")
    if rows:
        t = pd.DataFrame(rows)
        print(t.to_string(index=False))
        kept = t.held_dollars.abs().sum() / max(t.target_dollars.abs().sum(), 1)
        print(f"rounding keeps {kept:.0%} of the intended exposure" + (": this account is too small for the strategy in futures, the ETFs track it better" if kept < 0.7 else ""))
    other = [e for e in df.index if e not in BY_ETF and df.paper_weight[e]]
    if other:
        print("no matching contract in the table: " + ", ".join(map(str, other)))


if __name__ == "__main__":
    main()
