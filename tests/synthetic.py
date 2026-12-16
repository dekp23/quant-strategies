"""Offline market data for the tests. `install(mp, home)` replaces every download in strategies/_lib/data.py."""
import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "strategies"))
from _lib import data  # noqa: E402

END = "2026-12-15"
IDX = pd.bdate_range("1993-01-29", END)
DAILY = pd.date_range("2014-09-17", END)          # crypto trades every day


def _rng(name):
    return np.random.default_rng(zlib.crc32(name.encode()))


def series(t):
    """open, high, low, close, volume of a random walk with a common market factor. No strategy has an edge on it."""
    n = len(DAILY if data.is_crypto(t) else IDX)
    g, m = _rng(t), np.random.default_rng(1).standard_normal(n)
    r = 0.0002 + 0.009 * (0.3 + 1.2 * g.random()) * m + 0.01 * g.standard_normal(n)
    if t == "SPY":
        r = 0.0003 + 0.01 * m
    c = 50 * np.exp(np.cumsum(r))
    if t == "^VIX":
        c = 12 + 10 * pd.Series(m).rolling(21, min_periods=2).std().fillna(1).values + np.abs(g.standard_normal(n))
    if t.endswith("=X"):
        c = np.exp(np.cumsum(0.005 * g.standard_normal(n)))
    o = np.r_[c[0], c[:-1]] * (1 + 0.002 * g.standard_normal(n))
    h = np.maximum(o, c) * (1 + 0.004 * np.abs(g.standard_normal(n)))
    lo = np.minimum(o, c) * (1 - 0.004 * np.abs(g.standard_normal(n)))
    return o, h, lo, c, (1e6 * (1 + g.random(n))).round()


def prices(tickers, start, end=None, ohlcv=False):
    s = {t: pd.DataFrame(np.column_stack(series(t)), index=DAILY if data.is_crypto(t) else IDX) for t in sorted(set(tickers))}
    d = {k: pd.DataFrame({t: v[i] for t, v in s.items()}).loc[start:] for i, k in enumerate(("open", "high", "low", "close", "volume"))}
    d = data.one_calendar(d)
    return d if ohlcv else d["close"]


def ken_french(name):
    g = _rng(name)
    if "daily" in name:
        return pd.DataFrame({"RF": 0.00012}, index=IDX[:-60])
    me = pd.date_range("1990-01-31", "2026-10-31", freq="ME")
    if "6_Portfolios" in name:
        cols = ["SMALL LoBM", "ME1 BM2", "SMALL HiBM", "BIG LoBM", "ME2 BM2", "BIG HiBM"]
        return pd.DataFrame(0.005 + 0.04 * g.standard_normal((len(me), 6)), index=me, columns=cols)
    if "Momentum" in name:
        return pd.DataFrame({"Mom": 0.04 * g.standard_normal(len(me))}, index=me)
    return pd.DataFrame(np.c_[0.04 * g.standard_normal((len(me), 3)), np.full(len(me), 0.002)], index=me,
                        columns=["Mkt-RF", "SMB", "HML", "RF"])


def fred(series_id):
    g, i = _rng(series_id), pd.date_range("2000-01-01", "2026-10-01", freq="MS")
    return pd.Series(2 + 3 * g.random() + 0.06 * np.cumsum(g.standard_normal(len(i))), index=i, name=series_id)


def install(mp, home, prices_fn=prices):
    mp.setattr(data, "prices", prices_fn)
    mp.setattr(data, "ken_french", ken_french)
    mp.setattr(data, "fred", fred)
    mp.setattr(data, "OUT", Path(home))
    mp.setattr(data, "_HOME", Path(home))
