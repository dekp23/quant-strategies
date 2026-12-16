"""Small backtest, metrics and verdict module shared by every strategy.

Conventions
  * A weight set decided with data up to the close of day d is traded at the close of day d + lag (lag = 1 by
    default: a close cannot be both observed and traded) and earns returns from the next day on.
  * Costs are `cost_bps` per unit of traded notional (each side).
  * Sharpe ratios are on returns in excess of cash. Series that are already excess or self-financing are used
    as they are; series that hold capital (`funded`) have the risk-free rate taken off first.
"""
import json

import numpy as np
import pandas as pd

from . import data

HOLDOUT_MIN_YEARS = 3.0     # shorter than this: INSUFFICIENT
HOLDOUT_MIN_T = 2.0         # t-stat the post-publication years must reach
MAX_GROSS = 1.0             # house rule "no leverage": sum of absolute weights in the paper book
MAX_RISK = 0.005            # house rule "0.5% risk per trade": loss of one position on a 2-sigma day


def metrics(ret, turnover=None, ppy=252, rf=None):
    """Summary statistics. rf: cash returns to take off before the Sharpe ratio (None = already excess)."""
    r = pd.Series(ret).dropna()
    if len(r) < 20:
        return dict(cagr=np.nan, vol=np.nan, sharpe=np.nan, maxdd=np.nan, turnover=turnover, days=len(r))
    eq = (1 + r).cumprod()
    years = len(r) / ppy
    ex = r if rf is None else r - rf.reindex(r.index).fillna(0.0)
    sd = ex.std()
    return dict(
        cagr=eq.iloc[-1] ** (1 / years) - 1 if eq.iloc[-1] > 0 else -1.0,
        vol=r.std() * np.sqrt(ppy),
        sharpe=ex.mean() / sd * np.sqrt(ppy) if sd > 0 else np.nan,
        maxdd=(eq / eq.cummax().clip(lower=1.0) - 1).min(),       # the starting capital is the first peak
        turnover=turnover,
        days=len(r),
        start=r.index[0].date(),
        end=r.index[-1].date(),
    )


def run_weights(rets, targets, cost_bps=5.0, lag=1, ppy=252):
    """Rebalance to `targets` (rows = decision dates, columns = assets) and let weights drift between dates.

    Returns (net daily return Series, traded notional per year as a multiple of capital, buys plus sells).
    cost_bps is one number, or a Series with a cost per column of rets.
    """
    rets = rets.fillna(0.0)
    cols = rets.columns
    tg = targets.reindex(columns=cols).fillna(0.0)
    tg = tg[tg.index.isin(rets.index)]
    R = rets.values
    idx = rets.index
    pos = {d: i for i, d in enumerate(idx)}
    reb = {pos[d] + lag: tg.loc[d].values.astype(float) for d in tg.index if pos[d] + lag < len(idx)}
    w = np.zeros(len(cols))
    out = np.zeros(len(idx))
    traded = 0.0
    cost = (cost_bps.reindex(cols).values if isinstance(cost_bps, pd.Series) else np.full(len(cols), float(cost_bps))) / 1e4
    for i in range(len(idx)):
        if i in reb:
            t = np.abs(reb[i] - w)
            traded += t.sum()
            out[i] -= float(t @ cost)
            w = reb[i].copy()
        if i + 1 < len(idx):
            r = R[i + 1]
            pr = float(w @ r)
            out[i + 1] += pr
            if 1 + pr > 1e-9:
                w = w * (1 + r) / (1 + pr)
    first = min(reb) if reb else 0
    ser = pd.Series(out, index=idx).iloc[first:]
    return ser, traded / max(len(ser) / ppy, 1e-9)


def run_daily(rets, W, cost_bps=5.0, lag=1, ppy=252):
    """Daily target weights W (same index as rets), decided at the close of d and traded `lag` days later."""
    rets = rets.fillna(0.0)
    W = W.reindex(index=rets.index, columns=rets.columns).fillna(0.0).shift(lag, fill_value=0.0)
    gross = (W.shift(1) * rets).sum(axis=1)
    trade = W.diff().abs().sum(axis=1)
    trade.iloc[0] = W.iloc[0].abs().sum()
    net = gross - trade * cost_bps / 1e4
    active = W.abs().sum(axis=1) > 0
    if active.any():
        net = net.loc[active.idxmax():]
        trade = trade.loc[net.index]
    return net, trade.sum() / max(len(net) / ppy, 1e-9)


def show(results, notes=None, rf=None, funded=()):
    """Print one compact table. results: {name: (returns, turnover or None[, periods per year])}.

    `funded` names the rows that hold capital: their Sharpe ratio is computed after taking off `rf`.
    """
    print(f"{'':28s}{'CAGR':>8s}{'Vol':>8s}{'Sharpe':>8s}{'MaxDD':>8s}{'Turn/yr':>9s}  period")
    for name, val in results.items():
        ret, to = val[0], val[1]
        ppy = val[2] if len(val) > 2 else 252
        m = metrics(ret, to, ppy, rf if name in funded else None)
        tos = f"{to:8.1f}x" if to is not None and not pd.isna(to) else "      n/a"
        per = f"{m.get('start', '')}..{m.get('end', '')}"
        print(f"{name[:27]:28s}{m['cagr']*100:7.1f}%{m['vol']*100:7.1f}%{m['sharpe']:8.2f}{m['maxdd']*100:7.1f}%{tos}  {per}")
    print("note: Sharpe is on returns in excess of cash for every row")
    for n in notes or []:
        print("note:", n)


# ---------------------------------------------------------------- the holdout test

def holdout_stats(ret, published, rf=None, bench=None, ppy=252, start=None):
    """Years after the source was published, or from `start` on. Returns dict(years, sharpe, t, what).

    Without `bench`, t tests the mean excess return. With `bench` (a long-only strategy), t tests the alpha of a
    regression on the benchmark's excess return, so a rising market alone cannot pass a strategy.
    """
    r = pd.Series(ret).dropna()
    r = r[r.index >= (pd.Timestamp(start) if start is not None else pd.Timestamp(year=published + 1, month=1, day=1))]
    years = (r.index[-1] - r.index[0]).days / 365.25 if len(r) else 0.0
    if len(r) < 60 or r.std() == 0:
        return dict(years=years, sharpe=np.nan, t=np.nan, what="mean excess return", start=None, end=None)
    cash = 0.0 if rf is None else rf.reindex(r.index).fillna(0.0)
    y = r - cash
    out = dict(years=years, sharpe=float(y.mean() / y.std() * np.sqrt(ppy)), start=str(r.index[0].date()), end=str(r.index[-1].date()))
    if bench is None:
        out.update(t=float(y.mean() / y.std() * np.sqrt(len(y))), what="mean excess return")
        return out
    x = (bench.reindex(r.index).fillna(0.0) - cash).values
    X = np.column_stack([np.ones(len(x)), x])
    b, *_ = np.linalg.lstsq(X, y.values, rcond=None)
    e = y.values - X @ b
    se = np.sqrt((e @ e) / (len(x) - 2) * np.linalg.inv(X.T @ X)[0, 0])
    out.update(t=float(b[0] / se) if se > 1e-12 else 0.0, what="alpha against the benchmark")
    return out


def verdict(slug, ret, published, rf=None, bench=None, label=None, ppy=252, start=None, min_t=HOLDOUT_MIN_T):
    """Print and save the pass test: PASS, KILL or INSUFFICIENT on the years after publication, net of costs.

    start: test from this date instead (an idea of your own has no publication year). min_t: a higher bar when several
    ideas have been tested.
    """
    s = holdout_stats(ret, published, rf, bench, ppy, start)
    if not np.isfinite(s["t"]) or s["years"] < HOLDOUT_MIN_YEARS:
        v = "INSUFFICIENT"
    else:
        v = "PASS" if s["t"] >= min_t else "KILL"
    s.update(slug=slug, label=label or slug, verdict=v, published=published, min_t=min_t, run_date=data.run_date())
    period = f"years after publication ({published})" if start is None else "locked years"
    print(f"\nVERDICT {s['label']}: {v}  {period}: {s['start']}..{s['end']} ({s['years']:.1f} y), "
          f"Sharpe {s['sharpe']:.2f}, t {s['t']:.2f} on {s['what']} (needs {min_t:.3g})")
    _write_verdict(slug, s)
    return v


def stored_verdict(slug, v, t, why):
    """Write today's copy of a verdict that was reached earlier and may not be tested again."""
    print(f"VERDICT {slug}: {v}  {why}")
    _write_verdict(slug, dict(slug=slug, label=slug, verdict=v, t=t, why=why, run_date=data.run_date()))


def no_verdict(slug, why):
    """For tools that are not strategies: say so in the same machine-readable place."""
    print(f"\nVERDICT {slug}: NOT A STRATEGY  {why}")
    _write_verdict(slug, dict(slug=slug, label=slug, verdict="NOT A STRATEGY", why=why, run_date=data.run_date()))


def _write_verdict(slug, s):
    data.OUT.mkdir(parents=True, exist_ok=True)
    clean = {k: (None if isinstance(v, float) and not np.isfinite(v) else v) for k, v in s.items()}
    (data.OUT / f"{slug}_verdict.json").write_text(json.dumps(clean, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- output and small helpers

def cap_gross(w, limit=MAX_GROSS):
    """Scale weights down so that the sum of absolute weights is at most `limit` (never up)."""
    g = float(np.abs(w).sum())
    return w * (limit / g) if g > limit else w


def save_positions(slug, df, rets=None):
    """Write today's positions. A `weight` column also gets `paper_weight`, the same book inside the house limits.

    rets: daily returns with the row names of df as columns, for the per-position risk limit.
    """
    if "weight" in df.columns:
        df = df.copy()
        pw = cap_gross(df["weight"])
        if rets is not None:
            df["daily_vol"] = rets.iloc[-60:].std().reindex(df.index)
            live = pw[pw != 0]
            worst = (live.abs() * 2 * df["daily_vol"].reindex(live.index)).max(skipna=False) if len(live) else 0.0
            if not np.isfinite(worst):
                print("WARNING a position has no recent prices: paper_weight is 0 for the whole strategy")
                pw = pw * 0.0
            elif worst > MAX_RISK:
                pw = pw * (MAX_RISK / worst)                     # scale the whole book, so hedges keep their ratio
        df["paper_weight"] = pw
        print(f"gross exposure {df['weight'].abs().sum():.2f}x of capital; paper_weight in the csv: {pw.abs().sum():.2f}x, "
              f"at most {MAX_GROSS:g}x in total and {MAX_RISK:.1%} lost per position on a 2-sigma day")
    data.OUT.mkdir(parents=True, exist_ok=True)
    p = data.OUT / f"{slug}_positions.csv"
    df.to_csv(p)
    print(f"positions written to {p}")
    return p


def ewm_vol(rets, com=60, ppy=261):
    """Annualised ex-ante volatility: exponentially weighted, centre of mass `com` days."""
    return np.sqrt(rets.ewm(com=com, min_periods=com).var(bias=True) * ppy)


def excess_index(rets, rf):
    """Growth index of returns in excess of cash, NaN before an asset starts trading."""
    ex = rets.sub(rf, axis=0)
    idx = (1 + ex.fillna(0.0)).cumprod()
    return idx.where(rets.notna().cummax() | rets.shift(-1).notna())


def _months_back(index, dates, months):
    """`months` earlier; a month-end trading day maps to the calendar month end, so 28 Feb goes to 31 Jan."""
    index = pd.DatetimeIndex(index)
    last = pd.Series(index, index=index).groupby([index.year, index.month]).transform("max")
    out = []
    for d in pd.DatetimeIndex(dates):
        t = d - pd.DateOffset(months=months)
        closed = d != index[-1] or (d + pd.offsets.BDay(1)).month != d.month
        out.append(t + pd.offsets.MonthEnd(0) if closed and last.get(d) == d else t)
    return pd.DatetimeIndex(out)


def lookback_return(px, dates, months, skip_months=0):
    """Return of each column from (date - months) to (date - skip_months), sampled at `dates` (last price on or before)."""
    dates = pd.DatetimeIndex(dates)
    end = px.reindex(_months_back(px.index, dates, skip_months) if skip_months else dates, method="pad")
    beg = px.reindex(_months_back(px.index, dates, months), method="pad")
    return pd.DataFrame(end.values / beg.values - 1.0, index=dates, columns=px.columns)


def rebalance_dates(index, start):
    """Month-end trading days from `start` on. The last month counts only once it is complete."""
    me = data.month_ends(index)
    if len(me) and (me[-1] + pd.offsets.BDay(1)).month == me[-1].month:
        me = me[:-1]
    return me[me >= pd.Timestamp(start)]
