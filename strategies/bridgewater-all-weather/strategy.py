"""Bridgewater All Weather: the same risk in each of four growth / inflation environments, built from ETFs.

Bridgewater's paper gives the structure (four environments, 25% of the risk each, assets mapped to the
environment they do well in) but no weights, volatility window or rebalance rule. Those are our choices:
inverse-volatility weights inside an environment, equal risk contribution across the four, 1-year covariance,
monthly rebalance.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from _lib import bt, cli, data

SLUG = "bridgewater-all-weather"
PUBLISHED = 2012
ENVIRONMENTS = {                      # asset lists as read from Bridgewater's four-environment diagram
    "growth_rising": ["SPY", "DBC", "LQD", "EMB"],
    "growth_falling": ["IEF", "TLT", "TIP"],
    "inflation_rising": ["TIP", "DBC", "EMB"],
    "inflation_falling": ["SPY", "IEF", "TLT"],
}
ASSETS = sorted({a for v in ENVIRONMENTS.values() for a in v})


def equal_risk_weights(cov, iters=1000, tol=1e-12):
    """Long-only weights with equal risk contributions, by cyclical coordinate descent.

    Solves min 1/2 w'Cw - sum(log w) / n one coordinate at a time. Each step is the positive root of a quadratic, so
    it also works when sleeves are negatively correlated (a fixed-point iteration on risk contributions does not).
    """
    cov = np.asarray(cov, float)
    cov = cov / np.mean(np.diag(cov))
    n = cov.shape[0]
    w = 1.0 / np.sqrt(np.diag(cov))
    for _ in range(iters):
        old = w.copy()
        for i in range(n):
            c = cov[i] @ w - cov[i, i] * w[i]
            w[i] = (-c + np.sqrt(c * c + 4 * cov[i, i] / n)) / (2 * cov[i, i])
        if np.abs(w - old).max() < tol:
            break
    return w / w.sum()


def aw_weights(hist):
    vol = hist.std()
    env_w, env_ret = {}, {}
    for e, assets in ENVIRONMENTS.items():
        iv = 1.0 / vol[assets]
        env_w[e] = iv / iv.sum()                         # inverse-volatility inside the environment
        env_ret[e] = hist[assets] @ env_w[e]
    envs = list(ENVIRONMENTS)
    cov = pd.DataFrame(env_ret).cov().values
    b = equal_risk_weights(cov)                          # each environment carries the same risk
    w = pd.Series(0.0, index=ASSETS)
    for bi, e in zip(b, envs):
        w[env_w[e].index] += bi * env_w[e]
    return w, dict(zip(envs, b))


def main():
    p = cli.parser(__doc__, "2009-01-01")
    p.add_argument("--target-vol", type=float, default=0.0, help="lever to this annual vol, financed at the risk-free rate (0 = unlevered)")
    p.add_argument("--window", type=int, default=252, help="days of history for volatility and covariance")
    args = p.parse_args()
    start = pd.Timestamp(args.start)
    px = data.prices(ASSETS, (start - pd.DateOffset(months=18)).strftime("%Y-%m-%d"))
    rets = px[ASSETS].pct_change(fill_method=None)
    rf = data.risk_free_daily(rets.index)
    ex = rets.sub(rf, axis=0)
    dates = bt.rebalance_dates(rets.index, start)
    rows = {}
    for d in dates:
        hist = rets.loc[:d].iloc[-args.window:]
        if len(hist) < args.window or hist.isna().any().any():
            continue
        w, _ = aw_weights(hist)
        if args.target_vol > 0:
            pv = float(np.sqrt(w.values @ (hist.cov().values * 252) @ w.values))
            w = w * min(args.target_vol / pv, 3.0)
        rows[d] = w
    W = pd.DataFrame(rows).T
    ret, to = bt.run_weights(ex, W, args.cost_bps, args.lag_days)
    ret = ret + rf.loc[ret.index]
    sixty = pd.DataFrame({"SPY": 0.6, "IEF": 0.4}, index=W.index)
    r6, t6 = bt.run_weights(rets, sixty, args.cost_bps, args.lag_days)
    print(f"{len(ASSETS)} ETFs, 4 environments, window {args.window} days, cost {args.cost_bps:g} bps\n")
    bt.show({"All Weather (our weights)": (ret, to), "60/40 SPY/IEF": (r6, t6)},
            ["environment-to-asset map is from Bridgewater's paper; weights, windows and ETFs are our choices"],
            rf=rf, funded=("All Weather (our weights)", "60/40 SPY/IEF"))
    bt.verdict(SLUG, ret, PUBLISHED, rf=rf, bench=r6)
    hist = rets.iloc[-args.window:]
    w, b = aw_weights(hist)
    if args.target_vol > 0:
        w = w * min(args.target_vol / float(np.sqrt(w.values @ (hist.cov().values * 252) @ w.values)), 3.0)
    print(f"\ntarget weights as of {rets.index[-1].date()} (share of capital)")
    pos = pd.DataFrame({"weight": w, "last_close": px[ASSETS].iloc[-1]}).sort_values("weight", ascending=False)
    print(pos.round(4).to_string())
    print("capital share per environment sleeve: " + ", ".join(f"{k} {v:.0%}" for k, v in b.items()))
    bt.save_positions(SLUG, pos, rets)


if __name__ == "__main__":
    main()
