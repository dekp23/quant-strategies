"""A small account in the strongest coins and commodities: the test suite, and a paper trial against simple alternatives.

    python strategies/top-mix/strategy.py                        the test suite on 2022 to today
    python strategies/top-mix/strategy.py trial --capital 500    start the paper trial, later the same command checks it
    python strategies/top-mix/strategy.py mixes                  six known mixes against half SPY, half T-bills, since 2007
    python strategies/top-mix/strategy.py spy-bills              the plain alternative: SPY and T-bills in five splits since 2000

The rule: at each month end take the 2 coins with the best last month and the 3 commodities with the best last 12
months, weighted by inverse volatility. "Projected top performers" here means recent winners. Nobody can do better
than that honestly, and the suite tests whether even that works.

It places no order anywhere.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from scipy.stats import norm

from _lib import bt, data

SLUG = "top-mix"
# the ten largest coins on 1 January 2022 without stablecoins (CoinMarketCap snapshot), Terra included: it went to zero that May
COINS = ["BTC-USD", "ETH-USD", "BNB-USD", "SOL-USD", "ADA-USD", "XRP-USD", "LUNC-USD", "DOT-USD", "AVAX-USD", "DOGE-USD"]
TERRA = ["LUNC-USD", "LUNA1-USD"]           # Yahoo has used both names for the old chain
ETFS = ["USO", "UGA", "UNG", "GLD", "SLV", "PPLT", "PALL", "CPER", "CORN", "SOYB", "WEAT", "CANE"]
PUBLISHED = 2021                            # commodity momentum 2007, crypto momentum 2021
START = "2021-12-31"
N_COINS, N_ETFS = 2, 3
MIXED, PERMANENT = "SPY + T-bills", "Permanent Portfolio"
M_COINS, M_ETFS = 1, 12
MIN_T = 2.24                                # two versions are tested, so the 5% chance of luck is shared
LANES = {"top picks": "the strongest 2 coins and 3 commodities", "top picks or cash": "the same, but the share of a falling pick stays in cash",
         "hold everything": "all coins and commodities in the list", "SPY": "the US stock market", "T-bills": "no risk",
         "SPY + T-bills": "a fixed split, put back in place once a month",
         "Permanent Portfolio": "a quarter each in SPY, long Treasuries, gold and T-bills"}


def costs(cols, coin_bps, etf_bps):
    return pd.Series([coin_bps if data.is_crypto(c) else etf_bps for c in cols], index=cols, dtype=float)


def score(px, dates, m_coins=M_COINS, m_etfs=M_ETFS):
    """Past return per market: coins over m_coins months, commodities over m_etfs months. NaN without a full history."""
    coins = [c for c in px.columns if data.is_crypto(c)]
    etfs = [c for c in px.columns if c not in coins]
    s = pd.concat([bt.lookback_return(px[coins], dates, m_coins), bt.lookback_return(px[etfs], dates, m_etfs)], axis=1)[px.columns]
    now = px.reindex(dates)
    return s.where(now.notna())


def inverse_vol(px, dates):
    v = px.pct_change(fill_method=None).rolling(60, min_periods=40).std()
    return (1 / v.where(v > 0)).reindex(dates)


def pick(s, n_coins=N_COINS, n_etfs=N_ETFS):
    """True for the best n of each group on every row."""
    coins = [c for c in s.columns if data.is_crypto(c)]
    etfs = [c for c in s.columns if c not in coins]
    r = pd.concat([s[coins].rank(axis=1, ascending=False, method="first").le(n_coins), s[etfs].rank(axis=1, ascending=False, method="first").le(n_etfs)], axis=1)
    return r[s.columns]


def targets(px, dates, m_coins=M_COINS, m_etfs=M_ETFS):
    """{lane: weights}. Every lane uses only prices up to its date."""
    s, iv = score(px, dates, m_coins, m_etfs), inverse_vol(px, dates)
    s = s.where(iv.notna())
    top = iv.where(pick(s), 0.0)
    w = top.div(top.sum(axis=1), axis=0).fillna(0.0)
    every = iv.where(s.notna(), 0.0)
    return {"top picks": w, "top picks or cash": w.where(s > 0, 0.0), "hold everything": every.div(every.sum(axis=1), axis=0).fillna(0.0)}


def growth(px, dates, lag):
    """(growth factor of every market between trades, usable dates). A market without a price stands still."""
    i = px.index.get_indexer(dates) + lag
    keep = i < len(px) - 1
    p = px.ffill().values[np.append(i[keep], len(px) - 1)]
    return np.nan_to_num(p[1:] / p[:-1], nan=1.0), keep


def final_value(W, G, cost):
    """End value of 1 for many portfolios at once. W: (months, portfolios, markets), G: (months, markets)."""
    v, have = np.ones(W.shape[1]), np.zeros(W.shape[1:])
    for w, g in zip(W, G):
        v = v * (1 - (np.abs(w - have) * cost).sum(axis=1))
        cash = 1 - w.sum(axis=1)
        grown = w * g
        tot = grown.sum(axis=1) + cash
        v, have = v * tot, grown / tot[:, None]
    return v


def random_picks(px, dates, n, seed=0):
    """Weights of n portfolios that pick the same number of coins and commodities blindly, sized the same way."""
    g = np.random.default_rng(seed)
    s, iv = score(px, dates), inverse_vol(px, dates)
    ok = (s.notna() & iv.notna()).values
    coin = np.array([data.is_crypto(c) for c in px.columns])
    out = np.zeros((len(dates), n, px.shape[1]))
    for t in range(len(dates)):
        for group, k in ((coin, N_COINS), (~coin, N_ETFS)):
            draw = np.where(ok[t] & group, g.random((n, px.shape[1])), np.inf)
            rank = draw.argsort(axis=1).argsort(axis=1)
            out[t] += (rank < k) & np.isfinite(draw)
        out[t] *= np.nan_to_num(iv.values[t])
        out[t] /= np.maximum(out[t].sum(axis=1, keepdims=True), 1e-12)
    return out


def one_year(ret, n=10000, block=21, seed=0):
    """End values of 1 after a year, drawn from blocks of real days."""
    g, r = np.random.default_rng(seed), ret.values
    starts = g.integers(0, len(r) - block, (n, 12))
    return np.prod(1 + r[(starts[..., None] + np.arange(block)).reshape(n, -1)], axis=1)


def load(start):
    px = data.prices(COINS + ETFS, start)
    old, new = TERRA[1], TERRA[0]
    if new not in px.columns or px[new].first_valid_index() > px.index[40]:      # the history may sit under the older name
        try:
            t = data.prices([old], start)[old].reindex(px.index)
            px = px.drop(columns=new, errors="ignore").assign(**{old: t})
        except (RuntimeError, KeyError):
            pass
    if not set(TERRA) & set(px.columns):
        print("WARNING no prices for Terra: the coin that went to zero is missing, so these results are too good")
    return px


# ---------------------------------------------------------------- the test suite

def suite(a):
    px = load("2020-10-01")
    dates = bt.rebalance_dates(px.index, START)
    cost = costs(px.columns, a.coin_bps, a.etf_bps)
    rets = px.pct_change(fill_method=None)
    T = targets(px, dates)
    R = {k: bt.run_weights(rets, w, cost, 1) for k, w in T.items()}
    rf = data.risk_free_daily(px.index)
    for k, (r, to) in R.items():            # idle cash earns the T-bill rate from the day after the trade
        idle = 1 - T[k].sum(axis=1).reindex(px.index).ffill().shift(2).reindex(r.index).fillna(1.0)
        R[k] = (r + idle * rf.reindex(r.index), to)
    spy = data.prices(["SPY"], "2020-10-01")["SPY"].pct_change(fill_method=None)
    idx = R["top picks"][0].index
    R["SPY"], R["T-bills"] = (spy.reindex(idx).fillna(0.0), None), (rf.reindex(idx), None)
    cap = a.capital
    print(f"${cap:,.0f} in coins and commodities. Monthly, {N_COINS} of {sum(map(data.is_crypto, px.columns))} coins and {N_ETFS} of {len([c for c in px.columns if not data.is_crypto(c)])} commodity ETFs. "
          f"Costs per trade: coins {a.coin_bps / 100:g}%, ETFs {a.etf_bps / 100:g}%\n")
    bt.show(R, ["coins were chosen as of 1 January 2022, so the list does not know who survived"], rf=rf, funded=tuple(R))

    print(f"\n1. ${cap:,.0f} put in at the start of each year\n")
    years = sorted(set(idx.year))
    t = pd.DataFrame({k: {y: cap * np.prod(1 + r[r.index.year == y]) for y in years} | {"all": cap * np.prod(1 + r)} for k, (r, _) in R.items()})
    print(t.map("${:,.0f}".format).to_string())

    print("\n2. Is there skill in the picking?")
    G, keep = growth(px, dates, 1)
    c = cost.values / 1e4
    fv = lambda w, g=G, k=keep, c_=c: float(final_value(w.reindex(columns=px.columns).fillna(0.0).values[k][:, None, :], g, c_)[0])
    mine, hold = fv(T["top picks"]), fv(T["hold everything"])
    luck = final_value(random_picks(px, dates, a.random)[keep], G, c)
    beat = float((luck < mine).mean())
    q = np.quantile(luck, [0.05, 0.5, 0.95]) * cap
    print(f"   {a.random:,} portfolios picked blindly turned ${cap:,.0f} into ${q[1]:,.0f} in the middle case (90% between ${q[0]:,.0f} and ${q[2]:,.0f}).")
    print(f"   This rule made ${mine * cap:,.0f}: better than {beat:.0%} of them.")

    dbl_mine, dbl_hold = fv(T["top picks"], c_=2 * c), fv(T["hold everything"], c_=2 * c)
    G5, k5 = growth(px, dates, 5)
    late, late_hold = fv(T["top picks"], G5, k5), fv(T["hold everything"], G5, k5)
    near = {}
    for mc, me in ((2, 12), (3, 12), (1, 6), (1, 9)):
        W = targets(px, dates, mc, me)
        near[f"{mc}/{me}"] = fv(W["top picks"]) / fv(W["hold everything"])
    w = T["top picks"].values[keep]
    best = px.columns[int((w * (G - 1)).sum(axis=0).argmax())]
    rest = px.drop(columns=best)
    W = targets(rest, dates)
    without, without_hold = fv(W["top picks"]), fv(W["hold everything"])

    ex = {k: R[k][0] for k in R}
    print()
    v = {}
    for lane, slug in (("top picks", SLUG), ("top picks or cash", SLUG + "-cash")):
        v[lane] = bt.verdict(slug, ex[lane], PUBLISHED, rf=rf, bench=ex["hold everything"], label=slug, min_t=MIN_T)
    st = bt.holdout_stats(ex["top picks"], PUBLISHED, rf, ex["hold everything"])
    usd = lambda x: f"${x * cap:,.0f}"
    checks = [("beats holding everything, t-stat", f"{st['t']:.2f}", st["t"] >= MIN_T, f"{MIN_T} or more"),
              ("better than blind picks", f"{beat:.0%}", beat >= 0.95, "95% or more"),
              ("ahead of holding at double cost", f"{usd(dbl_mine)} / {usd(dbl_hold)}", dbl_mine > dbl_hold, "more than holding"),
              ("ahead when traded a week late", f"{usd(late)} / {usd(late_hold)}", late > late_hold, "more than holding"),
              ("ahead with other look-backs", " ".join(f"{x:.2f}" for x in near.values()), min(near.values()) > 1, "all above 1"),
              (f"ahead without its best market ({best})", f"{usd(without)} / {usd(without_hold)}", without > without_hold, "more than holding"),
              ("ahead of SPY", f"{usd(np.prod(1 + ex['top picks']))} / {usd(np.prod(1 + ex['SPY']))}", np.prod(1 + ex["top picks"]) > np.prod(1 + ex["SPY"]), "more than SPY")]
    print(f"\n3. Checks on \"top picks\"\n\n{'check':48s}{'result':>26s}   ok   wanted")
    for name, val, ok, want in checks:
        print(f"{name:48s}{val:>26s}   {'yes' if ok else 'NO '}  {want}")
    print(f"\n{sum(bool(x[2]) for x in checks)} of {len(checks)} checks passed. Only the VERDICT lines count: the checks say why.")

    print(f"\n4. What can ${cap:,.0f} become in a year, if the next year is made of days like these?\n")
    rows = {}
    for k in ("top picks", "top picks or cash", "hold everything", "SPY"):
        y = one_year(ex[k])
        rows[k] = {"bad year (1 in 20)": f"${np.quantile(y, 0.05) * cap:,.0f}", "middle": f"${np.median(y) * cap:,.0f}", "good year (1 in 20)": f"${np.quantile(y, 0.95) * cap:,.0f}",
                   "chance of a loss": f"{(y < 1).mean():.0%}", "chance of losing a third": f"{(y < 2 / 3).mean():.0%}"}
    print(pd.DataFrame(rows).T.to_string())
    print("   A spread, not a forecast. It knows nothing about crashes worse than those since 2022.")

    today = today_weights(px)
    show_picks(px, today, cap)
    for lane, slug in (("top picks", SLUG), ("top picks or cash", SLUG + "-cash")):
        pos = pd.DataFrame({"weight": today[lane], "last_close": px.ffill().iloc[-1]})
        bt.save_positions(slug, pos, rets)


def today_weights(px):
    d = px.index[-1:]
    return {k: w.iloc[0] for k, w in targets(px, d).items()}


def show_picks(px, today, cap):
    s = score(px, px.index[-1:]).iloc[0]
    w = today["top picks"]
    print(f"\n5. Picks on the close of {px.index[-1].date()}\n")
    rows = [dict(market=m, past_return=f"{s[m]:+.1%}", over=f"{M_COINS if data.is_crypto(m) else M_ETFS} months".replace("1 months", "1 month"), top_picks=f"${w[m] * cap:,.2f}",
                 or_cash=f"${today['top picks or cash'][m] * cap:,.2f}") for m in w[w > 0].sort_values(ascending=False).index]
    rows.append(dict(market="cash", past_return="", over="", top_picks=f"${(1 - w.sum()) * cap:,.2f}", or_cash=f"${(1 - today['top picks or cash'].sum()) * cap:,.2f}"))
    print(pd.DataFrame(rows).to_string(index=False))


# ---------------------------------------------------------------- the paper trial

def path():
    return data.home() / "paper" / "top-mix.json"


def latest(tickers):
    """({ticker: newest price, also from a session that is still open}, share splits, dividends). A trial buys now, not at yesterday's close."""
    import yfinance as yf
    raw = yf.download(sorted(tickers), period="1y", auto_adjust=False, actions=True, progress=False, group_by="column", threads=True)
    c = raw["Close"].iloc[-8:].ffill().iloc[-1].dropna()
    miss = sorted(set(tickers) - set(c.index))
    if miss:
        sys.exit(f"no price for {', '.join(miss)}: nothing was changed")
    part = lambda f: raw[f] if f in raw.columns.get_level_values(0) else pd.DataFrame(index=raw.index)
    return {k: float(x) for k, x in c.items()}, part("Stock Splits"), part("Dividends")


def apply_dividends(J, div):
    """Pay every dividend after the last check into the cash of the accounts that held the fund."""
    last = pd.Timestamp(J["marks"][-1]["date"])
    for t in div.columns:
        s = div[t].fillna(0.0)
        d = float(s[s.index.tz_localize(None) > last].sum())
        if d > 0:
            for lane in J["lanes"].values():
                lane["cash"] += lane["units"].get(t, 0.0) * d


def apply_splits(J, splits):
    """Commodity ETFs split now and then. Change the units for every split after the last check."""
    last = pd.Timestamp(J["marks"][-1]["date"])
    for t in splits.columns:
        s = splits[t].fillna(0.0)
        f = float(s[(s.index.tz_localize(None) > last) & (s > 0)].prod())
        if f != 1:
            print(f"{t} split, units times {f:g}")
            for lane in J["lanes"].values():
                if t in lane["units"]:
                    lane["units"][t] *= f


def value(lane, p):
    return lane["cash"] + sum(u * p[t] for t, u in lane["units"].items())


def rebalance(lane, w, p, cost):
    """Trade a lane to the weights w at prices p. Costs come out of the account first, so it never spends money it does not have."""
    v = value(lane, p)
    w = {t: float(x) for t, x in w.items() if x > 0}
    fee = 0.0
    for _ in range(50):                     # the fee depends on the trades and the trades on the fee
        new = {t: x * (v - fee) / p[t] for t, x in w.items()}
        fee = sum(abs(new.get(t, 0.0) - lane["units"].get(t, 0.0)) * p[t] * cost[t] / 1e4 for t in set(new) | set(lane["units"]))
    lane["units"] = new
    lane["cash"] = v - fee - sum(u * p[t] for t, u in new.items())
    lane["fees"] += fee


def fixed_weights(J):
    """The accounts that do not pick: the same weights every month, the rest in T-bills."""
    return {MIXED: {"SPY": J["spy_share"]}, PERMANENT: MIXES[PERMANENT]}


def trial(a):
    f = path()
    J = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    px = load((pd.Timestamp(data.run_date()) - pd.DateOffset(months=15)).strftime("%Y-%m-%d"))
    ends = bt.rebalance_dates(px.index, px.index[0])
    cost = costs(list(px.columns) + ["SPY", "TLT"], a.coin_bps, a.etf_bps)
    today = data.run_date()
    rate = float(data.fred("DTB3").iloc[-1]) / 100
    held = set() if J is None else {t for lane in J["lanes"].values() for t in lane["units"]}
    new_month = J is not None and str(ends[-1].date()) > J["decided"]
    W = None
    if J is None or new_month:
        W = {k: w.iloc[0] for k, w in targets(px, px.index[-1:] if J is None else ends[-1:]).items()}
        held |= {t for w in W.values() for t in w[w > 0].index}
    p, splits, div = latest(held | {"SPY"} | set(MIXES[PERMANENT]))
    if J is None:
        J = dict(started=today, capital=a.capital, decided=str(px.index[-1].date()), marks=[], lanes={k: dict(cash=a.capital, units={}, fees=0.0) for k in LANES if k not in (MIXED, PERMANENT)})
        rebalance(J["lanes"]["SPY"], {"SPY": 1.0}, p, cost)
        print(f"paper trial started: ${a.capital:,.0f} in each of {len(LANES)} accounts, no real money\nsaved in {f}\n")
    else:
        days = max((pd.Timestamp(today) - pd.Timestamp(J["marks"][-1]["date"])).days, 0)
        for lane in J["lanes"].values():
            lane["cash"] *= 1 + rate * days / 365
        apply_splits(J, splits)             # first: Yahoo states past dividends per share of today
        apply_dividends(J, div)
    if W is not None:
        for k, w in W.items():
            rebalance(J["lanes"][k], w, p, cost)
        if new_month:
            J["decided"] = str(ends[-1].date())
            for k, w in fixed_weights(J).items():
                if k in J["lanes"]:
                    rebalance(J["lanes"][k], w, p, cost)
            print(f"new month: traded on the ranking of {J['decided']}\n")
    J.setdefault("spy_share", a.spy_share / 100)
    for k, w in fixed_weights(J).items():
        if k not in J["lanes"]:             # also added to a trial that began before this account existed
            J["lanes"][k] = dict(cash=J["capital"], units={}, fees=0.0, started=today)
            rebalance(J["lanes"][k], w, p, cost)
            print(f"new paper account, {k}: " + ", ".join(f"{100 * x:g}% {t}" for t, x in w.items()) + f", {100 * (1 - sum(w.values())):g}% T-bills\n")
    J["marks"] = [m for m in J["marks"] if m["date"] != today] + [dict(date=today, **{k: round(value(lane, p), 4) for k, lane in J["lanes"].items()})]
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(J, indent=1), encoding="utf-8")
    tmp.replace(f)

    m = pd.DataFrame(J["marks"]).set_index("date")
    cap = J["capital"]
    print(pd.DataFrame([{"account": k, "value": f"${value(x, p):,.2f}", "result": f"{value(x, p) - cap:+,.2f}", "in %": f"{value(x, p) / cap - 1:+.1%}",
                         "worst fall": f"{(m[k] / m[k].cummax().clip(lower=cap) - 1).min():.1%}", "fees": f"${x['fees']:.2f}", "since": x.get("started", J["started"]), "what": LANES[k]} for k, x in J["lanes"].items()]).to_string(index=False))
    for k in ("top picks", "top picks or cash", MIXED, PERMANENT):
        x = J["lanes"][k]
        parts = [f"{t} ${u * p[t]:,.2f} ({u:.6g})" for t, u in sorted(x["units"].items(), key=lambda z: -z[1] * p[z[0]])]
        print(f"\n{k}: " + ", ".join(parts + [f"cash ${x['cash']:,.2f}"]))
    days = (pd.Timestamp(today) - pd.Timestamp(J["started"])).days
    print(f"\nday {days} of the trial, {len(m)} checks. Before about a year this shows luck, not skill, in both directions.")
    print("Taxes and spreads are not counted. The next trade is after the month ends: run this again then.")


# ---------------------------------------------------------------- known mixes against the plain one

# Fixed before any result was seen. Known recipes with round numbers: searching for the best weights would find the luckiest ones.
# What is missing to 100% is in T-bills.
BASE = "50% SPY, 50% T-bills"
MIXES = {
    BASE: dict(SPY=0.5),
    "60/40, US": dict(SPY=0.6, IEF=0.4),
    "60/40, world": dict(SPY=0.3, EFA=0.3, IEF=0.4),
    "50/50 SPY, Treasuries": dict(SPY=0.5, IEF=0.5),
    "Permanent Portfolio": dict(SPY=0.25, TLT=0.25, GLD=0.25),
    "All Weather, public version": dict(SPY=0.3, TLT=0.4, IEF=0.15, GLD=0.075, DBC=0.075),
    "SPY with 10-month trend": "trend",
}


def mix_weights(px, dates):
    """{mix: weights on the decision dates}. The trend rule holds SPY only while its month-end price is above its 10-month average."""
    out = {}
    for name, w in MIXES.items():
        if w == "trend":
            me = px["SPY"].reindex(dates)
            out[name] = (me > me.rolling(10).mean()).astype(float).to_frame("SPY")
        else:
            out[name] = pd.DataFrame(w, index=dates)
    return out


def mixes(a):
    px = data.prices(["SPY", "EFA", "IEF", "TLT", "GLD", "DBC"], "2006-07-03")
    rf = data.risk_free_daily(px.index)
    ex = px.pct_change(fill_method=None).sub(rf, axis=0)
    every = bt.rebalance_dates(px.index, px.index[0])
    first = max(px.apply(pd.Series.first_valid_index).max(), every[9])      # all funds exist, and ten month ends for the trend
    W = {k: w[w.index >= first] for k, w in mix_weights(px, every).items()}
    R, T = {}, {}
    for k, w in W.items():
        r, T[k] = bt.run_weights(ex, w, a.etf_bps, 1)
        R[k] = r + rf.reindex(r.index)
    base = R[BASE]
    half = base.index[len(base) // 2]
    bar = float(norm.ppf(1 - 0.025 / (len(MIXES) - 1)))
    sharpe = lambda r: bt.metrics(r, rf=rf)["sharpe"]
    rows, test = {}, {}
    for k, r in R.items():
        m, y = bt.metrics(r, rf=rf), one_year(r)
        full = r[r.index.year < r.index[-1].year]
        full = full[full.index.year > full.index[0].year]
        by = (1 + full).groupby(full.index.year).prod() - 1
        rows[k] = {"a year": f"{m['cagr']:.1%}", f"${a.capital:,.0f} became": f"${np.prod(1 + r) * a.capital:,.0f}", "worst fall": f"{m['maxdd']:.0%}", "worst year": f"{by.min():+.0%} ({by.idxmin()})",
                   "loss in a year": f"{(y < 1).mean():.0%}", "return per risk": f"{m['sharpe']:.2f}"}
        if k != BASE:
            t = bt.holdout_stats(r, 0, rf, base, start="1900-01-01")["t"]
            h = [sharpe(x[x.index < half]) - sharpe(base[base.index < half]) if i == 0 else sharpe(x[x.index >= half]) - sharpe(base[base.index >= half]) for i, x in enumerate((r, r))]
            test[k] = {"t-stat": f"{t:.2f}", f"first half, to {half.year}": f"{h[0]:+.2f}", "second half": f"{h[1]:+.2f}", "better in both": "yes" if min(h) > 0 else "NO",
                       "proven better": "yes" if t >= bar and min(h) > 0 else "NO"}
    print(f"Known mixes, {base.index[0].date()} to {base.index[-1].date()}, monthly, dividends included, {a.etf_bps / 100:g}% per trade, no taxes\n")
    print(pd.DataFrame(rows).T.to_string())
    print(f"\nAgainst {BASE}: t-stat of what the mix earned beyond its share of the stock market, and the difference in return per risk\n")
    print(pd.DataFrame(test).T.to_string())
    print(f"\n\"Proven better\" needs a t-stat of {bar:.2f}, above 2 because {len(MIXES) - 1} mixes were tried, and a better return per risk in both halves.")
    print("return per risk = yearly return above T-bills divided by the yearly swings (Sharpe ratio).")
    print("Known problem: bonds gained from falling rates until 2020, and gold had one of its best runs. Neither has to repeat.")


# ---------------------------------------------------------------- the plain alternative

def spy_bills(a):
    """Fixed splits of SPY and T-bills, put back in place every month."""
    spy = data.prices(["SPY"], "1999-12-01")
    rf = data.risk_free_daily(spy.index)
    ex = spy.pct_change(fill_method=None).sub(rf, axis=0)
    dates = bt.rebalance_dates(spy.index, "1999-12-31")
    rows = {}
    for share in sorted({0.0, 25.0, 50.0, 75.0, 100.0, a.spy_share}):
        r, _ = bt.run_weights(ex, pd.DataFrame({"SPY": share / 100}, index=dates), a.etf_bps, 1)
        r = r + rf.reindex(r.index)
        eq = (1 + r).cumprod()
        full = r[r.index.year < r.index[-1].year]
        by_year = (1 + full).groupby(full.index.year).prod() - 1
        y = one_year(r)
        rows[f"{share:g}% SPY"] = {"a year": f"{eq.iloc[-1] ** (252 / len(r)) - 1:.1%}", f"${a.capital:,.0f} became": f"${eq.iloc[-1] * a.capital:,.0f}",
                                   "worst fall": f"{(eq / eq.cummax().clip(lower=1) - 1).min():.0%}", "worst year": f"{by_year.min():+.0%} ({by_year.idxmin()})",
                                   "chance of a loss in a year": f"{(y < 1).mean():.0%}", "bad year (1 in 20)": f"${np.quantile(y, 0.05) * a.capital:,.0f}", "middle year": f"${np.median(y) * a.capital:,.0f}"}
    print(f"SPY and T-bills, {r.index[0].date()} to {r.index[-1].date()}, dividends included, no taxes\n")
    print(pd.DataFrame(rows).T.to_string())
    print("\nMore SPY paid more and fell more. No row is the right one: it depends on the loss you can sit through and on when you need the money.")
    print("No skill is claimed here, so there is no verdict. T-bills cannot lose to the stock market, but they can lose to inflation.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", nargs="?", choices=["suite", "trial", "spy-bills", "mixes"], default="suite")
    p.add_argument("--capital", type=float, default=500.0, help="dollars (default %(default)s)")
    p.add_argument("--coin-bps", type=float, default=90.0, help="cost of a coin trade (default %(default)s: Coinbase Advanced, smallest accounts, December 2026)")
    p.add_argument("--etf-bps", type=float, default=10.0, help="cost of an ETF trade (default %(default)s)")
    p.add_argument("--random", type=int, default=2000, help="number of blind portfolios (default %(default)s)")
    p.add_argument("--spy-share", type=float, default=50.0, help="percent of SPY in the SPY and T-bill account, fixed once the account exists (default %(default)s)")
    a = p.parse_args()
    if not 0 <= a.spy_share <= 100:
        sys.exit("--spy-share is a percentage from 0 to 100")
    if a.capital <= 0:
        sys.exit("--capital must be positive")
    {"suite": suite, "trial": trial, "spy-bills": spy_bills, "mixes": mixes}[a.command](a)


if __name__ == "__main__":
    main()
