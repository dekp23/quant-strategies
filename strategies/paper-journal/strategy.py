"""A paper trading account in one file: open, close, mark to market, loss limits, and a report against a benchmark.

    init --capital 10000          start (once)
    open MCL --side long --qty 1 --stop 78 --why "trend"     (a Yahoo ticker, or a futures root such as MCL or MGC)
    close 3                       close trade 3 at the last price (or --price)
    follow                        make the account hold today's paper-book.csv
    mark                          value everything, check stops and loss limits, add a line to the equity history
    report                        results so far against the benchmark (default when a journal exists)
    unlock RESTART                after a loss limit has locked the account

It is bookkeeping. It places no order anywhere.
"""
import argparse
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from _lib import bt, data
from _lib.contracts import lookup

SLUG = "paper-journal"
DAY_LIMIT = 0.02              # house rule: 2% loss in a day locks the account
NEED_TRADES, NEED_DAYS = 100, 182


def path():
    return data.home() / "paper" / "journal.json"


def load():
    p = path()
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def save(J):
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(J, indent=1), encoding="utf-8")
    tmp.replace(p)


def instrument(sym):
    """(Yahoo symbol, dollars per point)."""
    f = lookup(sym)
    return (f[2], f[1]) if f else (sym.upper(), 1.0)


def last_prices(symbols):
    """{symbol: (price, date)} with the last finished close."""
    ys = sorted({instrument(s)[0] for s in symbols})
    if not ys:
        return {}
    # one request per calendar, so that a crypto weekend does not hide the last stock close
    out = {}
    for group in ([y for y in ys if data.is_crypto(y)], [y for y in ys if not data.is_crypto(y)]):
        if group:
            c = data.prices(group, (date.today() - timedelta(days=15)).isoformat())
            for y in c.columns:
                s = c[y].dropna()
                if len(s):
                    out[y] = (float(s.iloc[-1]), str(s.index[-1].date()))
    return {s: out[instrument(s)[0]] for s in symbols if instrument(s)[0] in out}


def pnl(t, price):
    return (price - t["entry"]) * t["qty"] * instrument(t["symbol"])[1] * (1 if t["side"] == "long" else -1)


def notional(t, price):
    return abs(price * t["qty"] * instrument(t["symbol"])[1])


def is_open(t):
    return t.get("exit") is None


def equity(J, prices):
    e = J["capital"] - sum(t["fees"] for t in J["trades"])
    for t in J["trades"]:
        e += pnl(t, t["exit"]) if not is_open(t) else pnl(t, prices[t["symbol"]][0])
    return e


def need(J, extra=()):
    syms = {t["symbol"] for t in J["trades"] if is_open(t)} | set(extra)
    p = last_prices(syms)
    miss = sorted(syms - set(p))
    if miss:
        sys.exit(f"no price for {', '.join(miss)}: nothing was changed")
    return p


def open_trade(J, sym, side, qty, price, stop, why, source, day):
    fee = notional(dict(symbol=sym, qty=qty), price) * J["cost_bps"] / 1e4
    J["next"] += 1
    J["trades"].append(dict(id=J["next"], symbol=sym, side=side, qty=qty, entry=price, opened=day, stop=stop, why=why, source=source, fees=fee, exit=None, closed=None))
    return J["next"]


def close_trade(J, t, price, day, reason=""):
    t.update(exit=price, closed=day, reason=reason)
    t["fees"] += notional(t, price) * J["cost_bps"] / 1e4


def cmd_init(J, a):
    if J:
        sys.exit(f"a journal exists in {path()}. Keep it: a record that gets restarted after losses proves nothing.")
    if a.capital <= 0:
        sys.exit("--capital must be positive")
    bench = last_prices([a.benchmark])
    if not bench:
        sys.exit(f"no price for the benchmark {a.benchmark}")
    J = dict(capital=a.capital, started=data.run_date(), benchmark=a.benchmark, cost_bps=a.cost_bps, max_gross=a.max_gross, risk=a.risk_pct / 100,
             next=0, locked=None, trades=[], marks=[dict(date=bench[a.benchmark][1], equity=a.capital, bench=bench[a.benchmark][0])])
    save(J)
    print(f"paper account of ${a.capital:,.0f} started, benchmark {a.benchmark}, {a.cost_bps:g} bps per side, risk {a.risk_pct:g}% per trade, exposure at most {a.max_gross:g}x\nsaved in {path()}")


def cmd_open(J, a):
    if J["locked"]:
        sys.exit(f"LOCKED since {J['locked']}: no new trades. Review first, then: unlock RESTART")
    sym = a.symbol.upper()
    if not a.why:
        sys.exit("--why is needed: one sentence you can check later")
    if a.qty <= 0 or (lookup(sym) and a.qty != int(a.qty)):
        sys.exit("--qty must be positive, and a whole number for futures")
    p = need(J, [sym])
    price, day = p[sym]
    price = a.price or price
    if a.stop is None or (a.stop >= price if a.side == "long" else a.stop <= price):
        sys.exit(f"--stop is needed, {'below' if a.side == 'long' else 'above'} the price of {price:g}")
    e = equity(J, p)
    risk = abs(price - a.stop) * a.qty * instrument(sym)[1]
    if risk > J["risk"] * e * 1.0001:
        ok = J["risk"] * e / (abs(price - a.stop) * instrument(sym)[1])
        sys.exit(f"REFUSED: the stop would lose ${risk:,.0f}, the limit is ${J['risk'] * e:,.0f}. Largest size: {math.floor(ok) if lookup(sym) else round(ok, 6)}")
    gross = sum(notional(t, p[t["symbol"]][0]) for t in J["trades"] if is_open(t)) + notional(dict(symbol=sym, qty=a.qty), price)
    if gross > J["max_gross"] * e * 1.0001:
        sys.exit(f"REFUSED: total exposure would be ${gross:,.0f}, the limit is {J['max_gross']:g}x of ${e:,.0f}")
    i = open_trade(J, sym, a.side, a.qty, price, a.stop, a.why, "manual", day)
    save(J)
    print(f"trade {i}: {a.side} {a.qty:g} {sym} at {price:g} ({day}), stop {a.stop:g}, risk ${risk:,.0f} ({risk / e:.2%})")


def cmd_close(J, a):
    t = next((t for t in J["trades"] if t["id"] == a.id and is_open(t)), None)
    if not t:
        sys.exit(f"no open trade {a.id}")
    price, day = need(J)[t["symbol"]]
    close_trade(J, t, a.price or price, day, a.why)
    save(J)
    print(f"trade {t['id']} closed at {t['exit']:g}: ${pnl(t, t['exit']) - t['fees']:+,.2f} after costs")


def cmd_follow(J, a):
    if J["locked"]:
        sys.exit(f"LOCKED since {J['locked']}: no new trades. Review first, then: unlock RESTART")
    f = data.OUT / "paper-book.csv"
    if not f.is_file() or date.fromtimestamp(f.stat().st_mtime) != date.today():
        sys.exit("paper-book.csv is missing or not from today: run the strategies and paper-book first")
    book = pd.read_csv(f, index_col=0)
    target = {str(k): float(v) for k, v in book["weight"].items()} if len(book) else {}
    p = need(J, target)
    e = equity(J, p)
    n = 0
    for t in [t for t in J["trades"] if is_open(t) and t["source"] == "paper-book"]:
        w = target.get(t["symbol"], 0.0)
        have = notional(t, p[t["symbol"]][0]) / e * (1 if t["side"] == "long" else -1)
        if abs(w - have) <= max(0.1 * abs(w), 0.0025) and w:
            target.pop(t["symbol"])                          # close enough: do not pay to trade it
            continue
        close_trade(J, t, p[t["symbol"]][0], p[t["symbol"]][1], "paper-book changed")
        n += 1
    for s, w in target.items():
        if abs(w) >= 0.0025:
            price, day = p[s]
            open_trade(J, s, "long" if w > 0 else "short", abs(w) * e / price, price, None, "paper-book", "paper-book", day)
            n += 1
    save(J)
    print(f"followed paper-book: {n} trades, {sum(is_open(t) for t in J['trades'])} positions open" + ("" if len(book) else ". The book is empty, so the account is in cash"))


def cmd_mark(J, a):
    p = need(J, [J["benchmark"]])
    for t in J["trades"]:
        if is_open(t) and t.get("stop") is not None:
            px, day = p[t["symbol"]]
            if day > t["opened"] and (px <= t["stop"] if t["side"] == "long" else px >= t["stop"]):
                close_trade(J, t, px, day, "stop")
                print(f"STOP trade {t['id']} {t['symbol']}: closed at {px:g} (stop {t['stop']:g}), the close that was through it")
    e, (b, day) = equity(J, p), p[J["benchmark"]]
    last = J["marks"][-1]
    line = dict(date=day, equity=e, bench=b)
    if last["date"] == day and len(J["marks"]) > 1:
        J["marks"][-1] = line
        last = J["marks"][-2]
    elif last["date"] != day:
        J["marks"].append(line)
    chg = e / last["equity"] - 1
    print(f"{day}: equity ${e:,.2f}, {chg:+.2%} since {last['date']}")
    if chg <= -DAY_LIMIT and not J["locked"]:
        J["locked"] = day
        print(f"LOCKED: the loss since the last mark is over {DAY_LIMIT:.0%}. No new trades until: unlock RESTART")
    save(J)


def cmd_unlock(J, a):
    if a.word != "RESTART":
        sys.exit("type: unlock RESTART")
    J["locked"] = None
    save(J)
    print("unlocked")


def cmd_report(J, a):
    op = [t for t in J["trades"] if is_open(t)]
    p = need(J) if op else {}
    e = equity(J, p)
    done = [t for t in J["trades"] if not is_open(t)]
    net = np.array([pnl(t, t["exit"]) - t["fees"] for t in done])
    print(f"paper account since {J['started']}: ${e:,.2f} ({e / J['capital'] - 1:+.2%}), costs paid ${sum(t['fees'] for t in J['trades']):,.2f}" + (f"   LOCKED since {J['locked']}" if J["locked"] else ""))
    m = pd.DataFrame(J["marks"])
    m["date"] = pd.to_datetime(m["date"])
    if len(m) > 1:
        r, b = m.equity.pct_change().dropna(), m.bench.pct_change().dropna()
        dd = lambda x: (x / x.cummax() - 1).min()
        print(f"{'':14s}{'return':>9s}{'worst fall':>12s}\n{'this account':14s}{m.equity.iloc[-1] / m.equity.iloc[0] - 1:9.2%}{dd(m.equity):12.2%}\n{J['benchmark']:14s}{m.bench.iloc[-1] / m.bench.iloc[0] - 1:9.2%}{dd(m.bench):12.2%}   ({m.date.iloc[0].date()} to {m.date.iloc[-1].date()}, {len(m)} marks)")
    if op:
        t = pd.DataFrame([dict(id=x["id"], symbol=x["symbol"], side=x["side"], qty=round(x["qty"], 4), entry=x["entry"], now=p[x["symbol"]][0], stop=x["stop"], pnl=round(pnl(x, p[x["symbol"]][0]) - x["fees"], 2), why=x["why"][:30]) for x in op])
        print("\nopen\n" + t.to_string(index=False))
    if len(done):
        print(f"\n{len(done)} closed trades: {np.mean(net > 0):.0%} winners, average ${net.mean():+,.2f}, best ${net.max():+,.2f}, worst ${net.min():+,.2f}")
        if len(net) >= 10 and net.std(ddof=1) > 0:
            t = net.mean() / net.std(ddof=1) * math.sqrt(len(net))
            print(f"t-stat of the average trade {t:.2f}: " + ("not luck alone, if the trades are independent" if t >= 2 else "this could be luck"))
    days = (date.fromisoformat(data.run_date()) - date.fromisoformat(J["started"])).days
    print(f"\nevidence so far: {len(done)} of {NEED_TRADES} closed trades, {days} of {NEED_DAYS} days. " + ("Enough to judge." if len(done) >= NEED_TRADES and days >= NEED_DAYS else "Too early to judge, whatever the result says."))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd")
    i = s.add_parser("init")
    i.add_argument("--capital", type=float, default=10000.0)
    i.add_argument("--benchmark", default="SPY")
    i.add_argument("--cost-bps", type=float, default=10.0, help="cost per side (default %(default)s)")
    i.add_argument("--risk-pct", type=float, default=bt.MAX_RISK * 100)
    i.add_argument("--max-gross", type=float, default=bt.MAX_GROSS, help="exposure limit; futures need more than 1 on a small account, and that is leverage")
    o = s.add_parser("open")
    o.add_argument("symbol")
    o.add_argument("--side", choices=["long", "short"], required=True)
    o.add_argument("--qty", type=float, required=True)
    o.add_argument("--stop", type=float)
    o.add_argument("--price", type=float, help="your fill (default: the last close)")
    o.add_argument("--why", default="")
    c = s.add_parser("close")
    c.add_argument("id", type=int)
    c.add_argument("--price", type=float)
    c.add_argument("--why", default="")
    for n in ("follow", "mark", "report"):
        s.add_parser(n)
    s.add_parser("unlock").add_argument("word")
    a = p.parse_args()
    J = load()
    if not J and a.cmd != "init":
        if a.cmd:
            sys.exit("no journal yet: init --capital 10000")
        print("No paper account yet. Start one with: python strategies/paper-journal/strategy.py init --capital 10000")
    else:
        {"init": cmd_init, "open": cmd_open, "close": cmd_close, "follow": cmd_follow, "mark": cmd_mark, "unlock": cmd_unlock, "report": cmd_report, None: cmd_report}[a.cmd](J, a)
    if not a.cmd:
        bt.no_verdict(SLUG, "a record of paper trades")


if __name__ == "__main__":
    main()
