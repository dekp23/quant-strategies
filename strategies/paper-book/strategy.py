"""Build today's paper book: only strategies whose verdict of today is PASS, equal capital each, no leverage.

Reads strategies/out/<slug>_verdict.json and <slug>_positions.csv. It does not download anything and places no order.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from _lib import bt, data


def read_verdicts(out, date):
    vs = []
    for p in sorted(out.glob("*_verdict.json")):
        v = json.loads(p.read_text(encoding="utf-8"))
        if v.get("run_date") == date:
            vs.append(v)
    return vs


def build(out, date):
    """(book, passed, unsized): book has one row per instrument, passed the slugs used, unsized those without weights."""
    passed = [v["slug"] for v in read_verdicts(out, date) if v["verdict"] == "PASS"]
    legs, unsized = {}, []
    for slug in passed:
        p = out / f"{slug}_positions.csv"
        df = pd.read_csv(p, index_col=0) if p.exists() else pd.DataFrame()
        if "paper_weight" in df.columns:
            legs[slug] = df["paper_weight"].dropna()
        else:
            unsized.append(slug)
    if not legs:
        return pd.DataFrame(columns=["weight"]), passed, unsized
    # divide by every strategy that passed, so an unsized one leaves cash instead of making the others bigger
    book = pd.DataFrame(legs).fillna(0.0) / len(passed)
    book.insert(0, "weight", book.sum(axis=1))
    return book[book["weight"].abs() > 1e-6].sort_values("weight"), passed, unsized


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--date", default=data.run_date(), help="run date of the verdicts to use (default: today)")
    p.add_argument("--capital", type=float, default=10000.0, help="paper account size in dollars (default %(default)s)")
    args = p.parse_args()
    vs = read_verdicts(data.OUT, args.date)
    print(f"verdicts of {args.date}: {len(vs)}")
    for v in vs:
        print(f"  {v['verdict']:15s}{v['label']}")
    book, passed, unsized = build(data.OUT, args.date)
    if unsized:
        print("passed, but the csv has no weights, size by hand: " + ", ".join(unsized))
    if book.empty:
        print("\nPAPER BOOK: no trades")
    else:
        show = book.assign(dollars=(book["weight"] * args.capital).round(0))
        print(f"\nPAPER BOOK from {len(passed)} strategies, gross {book['weight'].abs().sum():.2f}x, net {book['weight'].sum():+.2f}x")
        print(show.round(4).to_string())
    data.OUT.mkdir(parents=True, exist_ok=True)
    book.to_csv(data.OUT / "paper-book.csv")
    print(f"\nlimits applied per strategy: gross at most {bt.MAX_GROSS:g}x, a 2-sigma day costs at most {bt.MAX_RISK:.1%} per position")


if __name__ == "__main__":
    main()
