"""Test a trading idea of your own without fooling yourself.

The last part of the history is locked. Every run shows the TRAINING years only and is written to a ledger. When the
idea is final, --open-holdout runs it once on the locked years and prints a verdict. The same idea family (rule, markets
and direction) cannot be opened twice, and the bar rises with every idea opened.

    python strategies/idea-lab/strategy.py --name oil-trend --rule trend --universe USO,BNO --lookback 120
    python strategies/idea-lab/strategy.py --name oil-trend --open-holdout
    python strategies/idea-lab/strategy.py                      # the ledger, and today's positions of ideas that passed
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
from scipy.stats import norm

from _lib import bt, data

SLUG = "idea-lab"
RULES = {
    "trend": "long when the return over --lookback days is positive, short (or cash) when negative",
    "ma-cross": "long when the --lookback average is above the --slow average, short (or cash) when below",
    "breakout": "long after a close above the --lookback high, out below the half-length low; the mirror for shorts",
    "reversion": "long when the price is --z deviations below its --lookback average, out at the average; the mirror for shorts",
    "rank": "long the top third by return over --lookback days, short (or skip) the bottom third; needs 6 markets",
}
KEYS = ("rule", "universe", "side", "lookback", "slow", "z", "every", "start", "cost_bps", "lag_days")


# ---------------------------------------------------------------- the rules: prices in, target state per day out

def _hold(enter_long, exit_long, enter_short, exit_short):
    """State machine per column: 1, -1 or 0, with entries and exits given as boolean arrays."""
    T, N = enter_long.shape
    out, cur = np.zeros((T, N)), np.zeros(N)
    for t in range(T):
        cur = np.where((cur > 0) & exit_long[t], 0, cur)
        cur = np.where((cur < 0) & exit_short[t], 0, cur)
        cur = np.where((cur == 0) & enter_long[t], 1, np.where((cur == 0) & enter_short[t], -1, cur))
        out[t] = cur
    return out


def signal(px, rule, lookback, slow, z):
    if rule == "trend":
        s = np.sign(px / px.shift(lookback) - 1)
    elif rule == "ma-cross":
        s = np.sign(px.rolling(lookback).mean() - px.rolling(slow).mean())
    elif rule == "breakout":
        half = max(lookback // 2, 2)
        hi, lo = px.shift(1).rolling(lookback).max(), px.shift(1).rolling(lookback).min()
        hi2, lo2 = px.shift(1).rolling(half).max(), px.shift(1).rolling(half).min()
        s = pd.DataFrame(_hold((px > hi).values, (px < lo2).values, (px < lo).values, (px > hi2).values), px.index, px.columns)
    elif rule == "reversion":
        m = px.rolling(lookback).mean()
        d = (px - m) / px.rolling(lookback).std()
        s = pd.DataFrame(_hold((d < -z).values, (d >= 0).values, (d > z).values, (d <= 0).values), px.index, px.columns)
    elif rule == "rank":
        r = px / px.shift(lookback) - 1
        n = r.notna().sum(axis=1)
        k = (n // 3).where(n >= 6, 0)
        s = r.rank(axis=1, ascending=False).le(k, axis=0).astype(float) - r.rank(axis=1).le(k, axis=0).astype(float)
    else:
        raise ValueError(rule)
    return s.fillna(0.0)


def weights(px, rets, spec, lookback=None):
    """Daily target weights: signal, sized by inverse volatility, total exposure at most 1x, changed every `every` days."""
    s = signal(px, spec["rule"], lookback or spec["lookback"], spec["slow"], spec["z"])
    if spec["side"] == "long":
        s = s.clip(lower=0)
    iv = 1.0 / rets.rolling(60, min_periods=40).std().replace(0, np.nan)
    base = iv.div(iv.sum(axis=1), axis=0)                    # shares of risk over all markets, so a flat market leaves cash
    if spec["rule"] == "rank":
        raw = s * iv
        base, s = raw.abs().div(raw.abs().sum(axis=1), axis=0), np.sign(raw)
    w = (s * base).fillna(0.0)
    if spec["every"] > 1:
        w = w.where(pd.Series(np.arange(len(w)) % spec["every"] == 0, index=w.index)).ffill().fillna(0.0)
    return w


def run(px, spec, rf, ppy, cost=None, lookback=None):
    rets = px.pct_change(fill_method=None)
    ex = rets.sub(rf, axis=0)
    w = weights(px, rets, spec, lookback)
    ret, to = bt.run_daily(ex, w, spec["cost_bps"] if cost is None else cost, spec["lag_days"], ppy)
    return ret, to, w


def t_stat(r, bench=None):
    """t of the mean, or of the alpha against bench (both already in excess of cash)."""
    s = bt.holdout_stats(r, 0, bench=bench, start="1900-01-01") if len(r) else {}
    return s.get("t", np.nan)


# ---------------------------------------------------------------- the ledger

def ledger_path():
    return data.home() / "research" / "ideas.json"


def load():
    p = ledger_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else dict(ideas={}, locks={})


def save(L):
    p = ledger_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(L, indent=1), encoding="utf-8")
    tmp.replace(p)


def lock_dates(L, px):
    """(end of training, start of the locked test). Both are the same day unless markets with different locks are mixed.

    A market is locked when it is first tried: the last 30% of its history, at least 3 years, for good. The lock belongs
    to the market, not to the idea. Otherwise a second idea with a later start would train on the locked years of the
    first. A mix trains only before the earliest lock and is tested only after the latest: the years between were
    already shown for some of its markets.
    """
    first = px.dropna(how="all").index[0]
    days = (px.index[-1] - first).days
    fresh = str((px.index[-1] - pd.Timedelta(days=int(max(days * 0.3, 3.05 * 365.25)))).date())
    known = [L["locks"][t] for t in px.columns if t in L["locks"]] or [fresh]
    for t in px.columns:
        L["locks"].setdefault(t, min(known))
    return pd.Timestamp(min(known)), pd.Timestamp(max(known))


def refresh(L):
    """Today's positions of the ideas that passed. Their verdict is the stored one: nothing is tested again."""
    for name, i in L["ideas"].items():
        o = i.get("opened")
        if not o or o["verdict"] != "PASS":
            continue
        spec, slug = o["spec"], f"idea-{name}"
        px = data.prices(spec["universe"], spec["start"])
        if set(spec["universe"]) - set(px.columns):
            print(f"{slug}: prices missing, no positions today")
            continue
        ppy = 365 if all(data.is_crypto(t) for t in px.columns) else 252
        _, _, w = run(px, spec, data.risk_free_daily(px.index), ppy)
        print(f"\n{slug}: passed on {o['date']}, positions as of {px.index[-1].date()}")
        print(w.iloc[-1].round(4).to_string())
        bt.save_positions(slug, pd.DataFrame({"weight": w.iloc[-1], "last_close": px.iloc[-1]}), px.pct_change(fill_method=None))
        bt.stored_verdict(slug, "PASS", o["t"], f"tested once, on {o['date']}")


def family(spec):
    """What counts as the same idea. Settings are not part of it: a new look-back is a retry, not a new idea."""
    return f"{spec['rule']}|{spec['side']}|{','.join(sorted(spec['universe']))}"


def overlaps(spec, L):
    """Opened ideas with the same rule and at least half of the markets in common: the locked years are no longer unseen."""
    mine = set(spec["universe"])
    out = []
    for name, i in L["ideas"].items():
        o = i.get("opened")
        if o and o["spec"]["rule"] == spec["rule"]:
            theirs = set(o["spec"]["universe"])
            if len(mine & theirs) >= 0.5 * min(len(mine), len(theirs)):
                out.append(name)
    return out


def show_ledger(L):
    if not L["ideas"]:
        print("The ledger is empty. Start with: --name my-idea --rule trend --universe GLD,SLV --lookback 120\n\nrules:")
        for k, v in RULES.items():
            print(f"  {k:10s} {v}")
        return
    rows = []
    for name, i in L["ideas"].items():
        best = max((t["sharpe"] for t in i["trials"] if t["sharpe"] is not None), default=None)
        o = i.get("opened")
        rows.append(dict(idea=name, rule=i["trials"][-1]["spec"]["rule"], markets=",".join(i["trials"][-1]["spec"]["universe"])[:30], trials=len(i["trials"]),
                         best_train_sharpe="-" if best is None else f"{best:.2f}", verdict=o["verdict"] if o else "not opened",
                         t="-" if not o or o["t"] is None else f"{o['t']:.2f}"))
    print(pd.DataFrame(rows).to_string(index=False))
    n, k = sum(len(i["trials"]) for i in L["ideas"].values()), sum(1 for i in L["ideas"].values() if i.get("opened"))
    print(f"\nledger: {ledger_path()}\n{n} trials, {k} ideas opened. The next one needs t >= {bar(k + 1):.2f}.")


def bar(k):
    """t-stat needed by the k-th opened idea: 2, or more once the 5% chance of luck is shared by k ideas."""
    return max(bt.HOLDOUT_MIN_T, float(norm.ppf(1 - 0.025 / k)))


# ---------------------------------------------------------------- main

def parse():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", default="", help="name of the idea: letters, digits and dashes. Without it the ledger is shown")
    p.add_argument("--why", default="", help="one sentence: why should this work, and who loses the money you make")
    p.add_argument("--rule", choices=sorted(RULES), help="; ".join(f"{k}: {v}" for k, v in RULES.items()).replace("%", "%%"))
    p.add_argument("--universe", default="", help="comma list of Yahoo tickers, for example GLD,SLV,USO or BTC-USD,ETH-USD")
    p.add_argument("--side", choices=["both", "long"], default="both", help="both = long and short, long = long or cash (default %(default)s)")
    p.add_argument("--lookback", type=int, default=120, help="days (default %(default)s)")
    p.add_argument("--slow", type=int, default=200, help="slow average of ma-cross in days (default %(default)s)")
    p.add_argument("--z", type=float, default=2.0, help="deviations for reversion (default %(default)s)")
    p.add_argument("--every", type=int, default=5, help="change positions every N days (default %(default)s)")
    p.add_argument("--start", default="2005-01-01", help="first day of the history (default %(default)s)")
    p.add_argument("--cost-bps", type=float, default=None, help="cost per side (default 10, or 25 if crypto is in the universe)")
    p.add_argument("--lag-days", type=int, default=1, help="days between signal and trade (default %(default)s)")
    p.add_argument("--open-holdout", action="store_true", help="final and only test on the locked years, with the settings of the last trial")
    return p.parse_args()


def main():
    a = parse()
    L = load()
    if not a.name:
        show_ledger(L)
        refresh(L)
        bt.no_verdict(SLUG, "the ledger of your own ideas; each opened idea has its own verdict")
        return
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", a.name):
        sys.exit("--name: 2 to 41 lower-case letters, digits and dashes")
    idea = L["ideas"].get(a.name)
    if a.open_holdout:
        if not idea:
            sys.exit("train the idea first: the settings of its last trial are the ones that get opened")
        spec = idea["trials"][-1]["spec"]
    else:
        if idea and idea.get("opened"):
            sys.exit(f"{a.name} was opened on {idea['opened']['date']} ({idea['opened']['verdict']}). It is finished: changing it now would use the answer.")
        if not a.rule or not a.universe:
            sys.exit("--rule and --universe are needed")
        uni = sorted({t.strip().upper() for t in a.universe.split(",") if t.strip()})
        if a.lookback < 2 or a.every < 1 or a.lag_days < 0 or (a.rule == "ma-cross" and a.slow <= a.lookback):
            sys.exit("check the settings: look-back at least 2, --slow longer than --lookback")
        if a.rule == "rank" and len(uni) < 6:
            sys.exit("the rank rule needs at least 6 markets")
        cost = a.cost_bps if a.cost_bps is not None else 25.0 if any(data.is_crypto(t) for t in uni) else 10.0
        spec = dict(zip(KEYS, (a.rule, uni, a.side, a.lookback, a.slow, a.z, a.every, a.start, cost, a.lag_days)))

    px = data.prices(spec["universe"], spec["start"])
    gone = [t for t in spec["universe"] if t not in px.columns]
    if gone and a.open_holdout:
        sys.exit(f"no prices for {', '.join(gone)}: the holdout stays locked")
    futures = [t for t in px.columns if t.endswith("=F")]
    if futures:
        sys.exit(f"{', '.join(futures)}: continuous futures jump when the contract rolls, so a backtest on them invents profits. "
                 "Use the ETF that holds the futures (USO, UNG, GLD, CPER, CORN ...) and size contracts with futures-sizing")
    ppy = 365 if all(data.is_crypto(t) for t in px.columns) else 252
    rf = data.risk_free_daily(px.index)

    fam = family(spec)
    lock, test = lock_dates(L, px)
    train = px[px.index < lock]
    if not a.open_holdout:
        px_used = train
    else:
        px_used = px
    if len(train) < 2 * ppy:
        sys.exit("less than two years before the locked part: this market is too young to test")

    ret, to, w = run(px_used, spec, rf.reindex(px_used.index), ppy)
    r_train = ret[ret.index < lock]
    ex = px_used.pct_change(fill_method=None).sub(rf.reindex(px_used.index), axis=0)
    hold = ex.mean(axis=1)                                   # equal weight in what exists that day
    bench = hold if spec["side"] == "long" else None
    print(f"idea {a.name}: {RULES[spec['rule']]}")
    print(f"{', '.join(px.columns)} | {spec['side']} | look-back {spec['lookback']} | every {spec['every']} days | cost {spec['cost_bps']:g} bps | lag {spec['lag_days']}")
    print(f"locked from {lock.date()} on" + ("" if test == lock else f", tested from {test.date()} on: its markets were locked at different times") + "\n")

    if a.open_holdout:
        seen = overlaps(spec, L)
        if seen:
            sys.exit(f"REFUSED: {', '.join(seen)} already used the locked years with this rule on these markets. Only new data can test it now: "
                     "paper trade it with paper-journal.")
        k = sum(1 for i in L["ideas"].values() if i.get("opened")) + 1
        slug = f"idea-{a.name}"
        r_hold = ret[ret.index >= test]
        bt.show({"training years": (r_train, None, ppy), "LOCKED years": (r_hold, None, ppy), "hold the markets, locked": (hold[hold.index >= test], None, ppy)},
                ["all returns are in excess of cash"])
        v = bt.verdict(slug, ret, None, bench=bench, label=slug, ppy=ppy, start=str(test.date()), min_t=bar(k))
        st = bt.holdout_stats(ret, None, bench=bench, ppy=ppy, start=str(test.date()))
        idea["opened"] = dict(date=data.run_date(), verdict=v, t=None if not np.isfinite(st["t"]) else round(st["t"], 3), spec=spec, number=k, trials_before=len(idea["trials"]))
        save(L)
        pos = pd.DataFrame({"weight": w.iloc[-1], "last_close": px.iloc[-1]})
        print(f"\npositions as of {px.index[-1].date()}")
        print(pos.round(4).to_string())
        bt.save_positions(slug, pos, px.pct_change(fill_method=None))
        print("\nThis test cannot be repeated. " + ("Next: paper trade it. Run idea-lab without arguments for its positions of the day." if v == "PASS" else "The idea is finished. Do not adjust it and try again."))
        return

    m, sh = bt.metrics(r_train, to, ppy), None
    sh = m["sharpe"]
    bt.show({a.name + ", training": (r_train, to, ppy), "hold the markets": (hold[hold.index.isin(r_train.index)], None, ppy)}, ["all returns are in excess of cash; the locked years are not shown"])
    trials = (idea or dict(trials=[]))["trials"]
    trials.append(dict(date=data.run_date(), spec=spec, sharpe=None if not np.isfinite(sh) else round(float(sh), 3)))
    L["ideas"][a.name] = dict(trials=trials, why=a.why or (idea or {}).get("why", ""))
    save(L)

    t = t_stat(r_train, None if bench is None else bench[bench.index.isin(r_train.index)])
    dbl = bt.metrics(run(px_used, spec, rf.reindex(px_used.index), ppy, cost=2 * spec["cost_bps"])[0], None, ppy)["sharpe"]
    near = {n: bt.metrics(run(px_used, spec, rf.reindex(px_used.index), ppy, lookback=max(2, round(spec["lookback"] * n)))[0], None, ppy)["sharpe"] for n in (0.5, 0.75, 1.33, 2.0)}
    half = r_train.index[len(r_train) // 2]
    h1, h2 = bt.metrics(r_train[r_train.index < half], None, ppy)["sharpe"], bt.metrics(r_train[r_train.index >= half], None, ppy)["sharpe"]
    # all trials of this family count, under any name
    n = sum(1 for i in L["ideas"].values() for x in i["trials"] if family(x["spec"]) == fam)
    years = len(r_train) / ppy
    lucky = (norm.ppf(1 - 1 / n) * (1 - np.euler_gamma) + np.euler_gamma * norm.ppf(1 - 1 / (n * np.e))) / np.sqrt(years) if n > 1 else 0.0
    checks = [
        ("t-stat " + ("of the alpha over holding" if bench is not None else "of the return"), f"{t:.2f}", t >= 2, "2 or more"),
        ("Sharpe at double cost", f"{dbl:.2f}", dbl > 0 and dbl > 0.5 * sh, "above half of the Sharpe"),
        ("look-back x0.5, x0.75, x1.33, x2", " ".join(f"{v:.2f}" for v in near.values()), min(near.values()) > 0, "all positive"),
        ("first and second half", f"{h1:.2f} {h2:.2f}", min(h1, h2) > 0, "both positive"),
        (f"best of {n} trials by luck alone", f"{lucky:.2f}", sh > 2 * lucky if n > 1 else True, "Sharpe at least twice this"),
    ]
    print(f"\n{'check (training years)':40s}{'result':>24s}   ok   wanted")
    for name, val, ok, want in checks:
        print(f"{name:40s}{val:>24s}   {'yes' if ok else 'NO '}  {want}")
    good = sum(bool(c[2]) for c in checks)
    print(f"\n{good} of {len(checks)} checks passed. " + ("Ready for --open-holdout, if you are done changing it." if good == len(checks) else
          "Opening the holdout now would probably waste it."))
    if not L["ideas"][a.name]["why"]:
        print("No reason given: add --why. An idea without a reason is a pattern in noise.")


if __name__ == "__main__":
    main()
