"""Known-answer tests for strategies/_lib/bt.py."""
import numpy as np
import pandas as pd
import pytest

from _lib import bt, data

D = pd.bdate_range("2020-01-01", periods=60)


def flat(v=0.0, cols=("A",)):
    return pd.DataFrame(v, index=D, columns=list(cols))


def test_first_day_loss_counts_in_the_drawdown():
    r = pd.Series(0.0, index=D)
    r.iloc[0], r.iloc[5] = -0.5, 0.001
    assert bt.metrics(r)["maxdd"] == pytest.approx(-0.5, abs=1e-3)


def test_sharpe_of_cash_like_returns_is_zero_after_cash():
    rf = pd.Series(0.0002, index=D)
    r = rf + np.where(np.arange(60) % 2, 0.001, -0.001)
    assert bt.metrics(r, rf=rf)["sharpe"] == pytest.approx(0, abs=1e-9)
    assert bt.metrics(r)["sharpe"] > 2


@pytest.mark.parametrize("lag", [0, 1, 2])
def test_weights_earn_only_after_the_trade_and_costs_are_charged(lag):
    r = flat()
    r.iloc[10 + lag] = 0.50          # the move on the trade day itself must not be earned
    r.iloc[11 + lag] = 0.10
    ret, _ = bt.run_weights(r, pd.DataFrame({"A": [1.0]}, index=[D[10]]), cost_bps=10, lag=lag)
    assert ret.index[0] == D[10 + lag]
    assert ret.iloc[0] == pytest.approx(-0.001)
    assert ret.iloc[1] == pytest.approx(0.10)
    assert ret.iloc[2:].abs().sum() == 0


def test_run_daily_uses_the_same_timing():
    r = flat()
    r.iloc[11], r.iloc[12] = 0.5, 0.1
    W = flat()
    W.iloc[10:] = 1.0
    ret, _ = bt.run_daily(r, W, cost_bps=0, lag=1)
    assert ret.sum() == pytest.approx(0.1)


def test_weights_drift_between_rebalances():
    r = flat(cols=("A", "B"))
    r.loc[D[2], "A"] = 1.0           # 50/50 becomes 2/3 and 1/3
    r.loc[D[3], "A"] = 0.3
    ret, _ = bt.run_weights(r, pd.DataFrame({"A": [0.5], "B": [0.5]}, index=[D[0]]), cost_bps=0, lag=1)
    assert ret[D[2]] == pytest.approx(0.5)
    assert ret[D[3]] == pytest.approx(0.2)


def test_lookback_from_a_month_end_goes_to_a_month_end():
    i = pd.bdate_range("2022-12-01", "2023-03-31")
    px = pd.DataFrame({"A": np.arange(len(i), dtype=float) + 100}, index=i)
    got = bt.lookback_return(px, [pd.Timestamp("2023-02-28")], 1).iloc[0, 0]
    assert got == pytest.approx(px.A["2023-02-28"] / px.A["2023-01-31"] - 1)


def test_an_unfinished_month_is_not_a_rebalance_date():
    i = pd.bdate_range("2023-01-02", "2023-03-15")
    assert list(bt.rebalance_dates(i, "2023-01-01")) == [pd.Timestamp("2023-01-31"), pd.Timestamp("2023-02-28")]


def noise(mean_sharpe, years=12, seed=0):
    i = pd.bdate_range("2014-01-01", periods=252 * years)
    x = np.random.default_rng(seed).standard_normal(len(i))
    x = (x - x.mean()) / x.std() + mean_sharpe / np.sqrt(252)
    return pd.Series(0.01 * x, index=i)


def test_verdicts(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "OUT", tmp_path)
    assert bt.verdict("a", noise(1.0), 2013) == "PASS"
    assert bt.verdict("b", noise(0.3), 2013) == "KILL"
    assert bt.verdict("c", noise(3.0, years=2), 2013) == "INSUFFICIENT"
    assert bt.verdict("d", noise(3.0), 2030) == "INSUFFICIENT"


def test_years_before_publication_are_not_used():
    r = noise(0.0)
    r[r.index.year <= 2018] += 0.01
    assert bt.holdout_stats(r, 2018)["start"].startswith("2019")
    assert bt.holdout_stats(r, 2018)["t"] < 2


def test_market_beta_alone_does_not_pass():
    m = noise(1.0)
    s = bt.holdout_stats(1.3 * m + noise(0.0, seed=2) * 0.2, 2013, bench=m)
    assert s["sharpe"] > 0.8 and abs(s["t"]) < 0.5


def test_paper_weight_respects_both_limits(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "OUT", tmp_path)
    rets = pd.DataFrame(np.random.default_rng(0).standard_normal((60, 2)) * [0.01, 0.03], index=D, columns=["A", "B"])
    p = bt.save_positions("x", pd.DataFrame({"weight": [3.0, -1.0]}, index=["A", "B"]), rets)
    d = pd.read_csv(p, index_col=0)
    assert d.paper_weight.abs().sum() <= 1 + 1e-9
    assert (d.paper_weight.abs() * 2 * d.daily_vol).max() <= bt.MAX_RISK + 1e-9
    assert d.paper_weight["A"] / d.paper_weight["B"] == pytest.approx(-3)


def test_open_session_bar_is_dropped():
    i = pd.DatetimeIndex(["2026-12-15", "2026-12-16"])
    d = {"close": pd.DataFrame({"A": [1.0, 2.0]}, index=i)}
    noon, night = pd.Timestamp("2026-12-16 12:00", tz="America/New_York"), pd.Timestamp("2026-12-16 20:00", tz="America/New_York")
    assert len(data.drop_open_session(d, noon)["close"]) == 1
    assert len(data.drop_open_session(d, night)["close"]) == 2


def test_risk_free_rate_keeps_low_rates(monkeypatch):
    me = pd.date_range("2016-01-31", "2016-12-31", freq="ME")
    monkeypatch.setattr(data, "ken_french", lambda name: pd.DataFrame({"RF": 0.0002}, index=me))       # 0.02% a month
    for idx in (pd.bdate_range("2015-12-31", "2017-06-30"), pd.date_range("2015-12-31", "2017-06-30")):  # stocks, crypto
        r = data.risk_free_daily(idx)
        assert r.iloc[0] == 0 and (1 + r["2016"]).prod() - 1 == pytest.approx(0.0024, abs=1e-5)
        assert r["2017-01":"2017-03"].sum() == pytest.approx(0.0002 / 31 * 90, rel=0.03)      # the last rate is carried on
