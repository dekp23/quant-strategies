"""Every strategy on synthetic data: it runs, it does not look ahead, and it finds no edge in noise."""
import json
import sys

import numpy as np
import pandas as pd
import pytest

import synthetic
from _lib import bt, data

WITH_VERDICT = ["aqr-tsmom", "aqr-century-trend", "aqr-betting-against-beta", "aqr-momentum-rank", "aqr-carry-currency",
                "bridgewater-all-weather", "turtle-trading", "pairs-trading-gatev", "avellaneda-lee-stat-arb",
                "fama-french-factors", "bollerslev-variance-risk-premium", "thorp-kelly-sizing", "crypto-trend", "commodity-momentum", "top-mix"]


def run(script, slug, monkeypatch, tmp_path, *argv, prices_fn=synthetic.prices):
    synthetic.install(monkeypatch, tmp_path, prices_fn)
    monkeypatch.setattr(sys, "argv", [slug, *argv])
    script(f"strategies/{slug}/{'run.py' if slug.startswith('worldquant') else 'strategy.py'}").main()


@pytest.mark.parametrize("slug", WITH_VERDICT)
def test_runs_and_noise_does_not_pass(slug, script, monkeypatch, tmp_path, capsys):
    run(script, slug, monkeypatch, tmp_path)
    assert f"VERDICT {slug}" in capsys.readouterr().out
    vs = [json.loads(p.read_text()) for p in tmp_path.glob("*_verdict.json")]
    assert vs and all(v["verdict"] == "KILL" for v in vs)
    assert list(tmp_path.glob("*_positions.csv"))


@pytest.mark.parametrize("slug", ["worldquant-101-alphas", "almgren-chriss-execution"])
def test_tools_never_claim_a_pass(slug, script, monkeypatch, tmp_path):
    run(script, slug, monkeypatch, tmp_path)
    assert json.loads((tmp_path / f"{slug}_verdict.json").read_text())["verdict"] == "NOT A STRATEGY"


def cut_for(slug):
    """The first day with changed prices, placed right after a decision: that is where a peek of a few days shows."""
    if slug == "pairs-trading-gatev":       # periods of 126 days from the first session of 2012
        first = synthetic.IDX[synthetic.IDX >= "2011-12-31"][0]
        k = synthetic.IDX.get_loc(first) + 126 * 26
        return synthetic.IDX[k + 30]        # late enough for some pairs to be open
    if slug == "crypto-trend":
        return pd.Timestamp("2025-10-06")   # the day after a Sunday
    return pd.Timestamp("2025-10-01")       # the last month-end decision is one day earlier


@pytest.mark.parametrize("slug", WITH_VERDICT)
def test_no_lookahead(slug, script, monkeypatch, tmp_path):
    """Changing all prices from one day on must not change any position or return before that day."""
    cut = cut_for(slug)
    seen = []

    def watch(name):
        real = getattr(bt, name)

        def f(rets, targets, *a, **k):
            seen[-1].append(targets.copy())
            out = real(rets, targets, *a, **k)
            seen[-1].append(out[0].to_frame("ret"))
            return out
        monkeypatch.setattr(bt, name, f)

    watch("run_weights")
    watch("run_daily")

    def verdict(slug_, ret, *a, **k):
        seen[-1].append(ret.to_frame("ret"))
        return "KILL"

    def shocked(*a, **k):
        d = synthetic.prices(*a, **k)

        def f(x):                           # a different shock per ticker, so that ranks move too
            x = x.copy()
            late = x.index >= cut
            for c in x.columns:
                g = np.random.default_rng(abs(hash(c)) % 2**32)
                x.loc[late, c] *= np.exp(np.cumsum(g.standard_normal(late.sum()) * 0.05))
            return x
        return {k_: v if k_ == "volume" else f(v) for k_, v in d.items()} if isinstance(d, dict) else f(d)

    monkeypatch.setattr(bt, "verdict", verdict)
    for fn in (synthetic.prices, shocked):
        seen.append([])
        run(script, slug, monkeypatch, tmp_path, prices_fn=fn)
    a, b = seen
    assert a and len(a) == len(b)
    changed = False
    for x, y in zip(a, b):
        assert (x.index < cut).sum() > 20
        pd.testing.assert_frame_equal(x[x.index < cut], y[y.index < cut], check_exact=False, rtol=1e-9, atol=1e-12)
        changed |= not x[x.index >= cut].equals(y[y.index >= cut])
    assert changed, "the shock had no effect"


def test_vrp_regression_trains_on_realised_returns_only(script, monkeypatch, tmp_path):
    """The rule's position is mostly 'long', so a leak would hide there. Check the training data itself."""
    m = script("strategies/bollerslev-variance-risk-premium/strategy.py")
    synthetic.install(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["x"])
    real, last = m.stats.linregress, []

    def spy(x, y):
        last.append(x.index[-1] if len(x) else None)
        return real(x, y)
    monkeypatch.setattr(m.stats, "linregress", spy)
    m.main()
    idx = synthetic.IDX
    decisions = idx[int(idx.searchsorted(pd.Timestamp("2003-01-01")))::21]
    fits = last[2:-1]                       # two full-sample regressions first, today's fit last
    assert len(fits) == len(decisions) > 200
    for d, t in zip(decisions, fits):       # a 21-day return that starts at t must have ended by d
        assert idx.get_loc(t) + 21 <= idx.get_loc(d)


def test_tsmom_finds_a_planted_trend(script, monkeypatch, tmp_path):
    def trending(tickers, start, end=None, ohlcv=False):
        out = {}
        for t in sorted(set(tickers)):
            g = synthetic._rng(t)
            drift = np.repeat(g.choice([-1, 1], len(synthetic.IDX) // 500 + 1), 500)[: len(synthetic.IDX)] * 0.0008
            out[t] = 50 * np.exp(np.cumsum(drift + 0.01 * g.standard_normal(len(synthetic.IDX))))
        return pd.DataFrame(out, index=synthetic.IDX).loc[start:]
    run(script, "aqr-tsmom", monkeypatch, tmp_path, prices_fn=trending)
    assert json.loads((tmp_path / "aqr-tsmom_verdict.json").read_text())["verdict"] == "PASS"


def test_equal_risk_weights_with_negative_correlation(script):
    f = script("strategies/bridgewater-all-weather/strategy.py").equal_risk_weights
    c = np.array([[1, -1.5, 0], [-1.5, 4, 0], [0, 0, 1.0]])
    w = f(c)
    rc = w * (c @ w)
    assert (w > 0).all() and w.sum() == pytest.approx(1)
    assert rc / rc.sum() == pytest.approx(np.full(3, 1 / 3), abs=1e-6)
    assert f(np.diag([1.0, 4.0])) == pytest.approx([2 / 3, 1 / 3])


def test_pairs_close_on_the_last_day_only_when_the_period_is_over(script):
    f = script("strategies/pairs-trading-gatev/strategy.py").trade_states
    s = pd.Series([0, 3, 3, 3.0])
    assert list(f(s, 1.0, complete=True)) == [0, 1, 1, 0]
    assert list(f(s, 1.0, complete=False)) == [0, 1, 1, 1]


def test_almgren_chriss_schedule(script):
    m = script("strategies/almgren-chriss-execution/strategy.py")
    x, kappa = m.schedule(1000, 50, 5000, 1e-6, 1.0, 1e-4)
    assert x[0] == pytest.approx(1000) and x[-1] == pytest.approx(0)
    assert np.interp(1 / kappa, np.linspace(0, 50, 5001), x) == pytest.approx(1000 / np.e, rel=0.02)


def test_carry_drops_a_currency_with_an_old_rate(script, monkeypatch):
    m = script("strategies/aqr-carry-currency/strategy.py")
    s = pd.Series([2.0, 2.5], index=pd.to_datetime(["2025-12-01", "2026-01-01"]))
    monkeypatch.setattr(data, "fred", lambda sid: s)
    r = m.rate_daily("X", pd.bdate_range("2026-01-01", "2026-12-15"))
    assert r["2026-02-27"] == pytest.approx(0.02) and r["2026-03-02"] == pytest.approx(0.025)
    assert r["2026-06-15"] == pytest.approx(0.025) and np.isnan(r["2026-12-15"])


def test_kelly(script):
    assert script("strategies/thorp-kelly-sizing/strategy.py").kelly_discrete(0.55, 1.0)[0] == pytest.approx(0.10)


def test_paper_book_uses_only_todays_passes(script, tmp_path):
    m = script("strategies/paper-book/strategy.py")
    for slug, v, day in (("a", "PASS", "2026-01-02"), ("b", "KILL", "2026-01-02"), ("old", "PASS", "2026-01-01"), ("c", "PASS", "2026-01-02")):
        (tmp_path / f"{slug}_verdict.json").write_text(json.dumps(dict(slug=slug, label=slug, verdict=v, run_date=day)))
    for slug in ("a", "b", "old"):
        pd.DataFrame({"weight": [9.0], "paper_weight": [0.8]}, index=["SPY"]).to_csv(tmp_path / f"{slug}_positions.csv")
    book, passed, unsized = m.build(tmp_path, "2026-01-02")
    assert passed == ["a", "c"] and unsized == ["c"]
    assert book.weight.to_dict() == {"SPY": pytest.approx(0.4)}
    assert m.build(tmp_path, "2026-01-03")[0].empty
