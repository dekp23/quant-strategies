"""top-mix: the picks, the blind portfolios, the fees and the five paper accounts."""
import json
import sys

import numpy as np
import pandas as pd
import pytest

import synthetic
from _lib import bt


@pytest.fixture
def m(script):
    return script("strategies/top-mix/strategy.py")


@pytest.fixture
def px():
    return synthetic.prices(["BTC-USD", "ETH-USD", "SOL-USD", "GLD", "SLV", "USO", "UNG"], "2020-10-01")


def test_picks_are_the_strongest_of_each_group(m, px):
    d = bt.rebalance_dates(px.index, m.START)
    s, w = m.score(px, d), m.targets(px, d)["top picks"]
    for day in d:
        held = set(w.columns[w.loc[day] > 0])
        coins = [c for c in px.columns if c.endswith("-USD")]
        assert held == set(s.loc[day, coins].nlargest(2).index) | set(s.loc[day].drop(coins).nlargest(3).index)
    assert w.sum(axis=1).round(9).eq(1).all()
    c = m.targets(px, d)["top picks or cash"]
    assert (c[s <= 0].fillna(0) == 0).all().all() and (c[s > 0].fillna(0) == w[s > 0].fillna(0)).all().all()


def test_monthly_engine_agrees_with_the_daily_one(m, px):
    d = bt.rebalance_dates(px.index, m.START)
    cost = m.costs(px.columns, 90, 10)
    for w in m.targets(px, d).values():
        daily = float(np.prod(1 + bt.run_weights(px.pct_change(fill_method=None), w, cost, 1)[0]))
        g, keep = m.growth(px, d, 1)
        assert float(m.final_value(w.values[keep][:, None, :], g, cost.values / 1e4)[0]) == pytest.approx(daily, rel=0.004)


def test_cost_per_market(m):
    r = pd.DataFrame({"BTC-USD": 0.0, "GLD": 0.0}, index=pd.bdate_range("2026-01-01", periods=5))
    w = pd.DataFrame({"BTC-USD": [0.5], "GLD": [0.5]}, index=r.index[:1])
    ret, _ = bt.run_weights(r, w, m.costs(r.columns, 90, 10), 1)
    assert ret.sum() == pytest.approx(-0.5 * 0.0090 - 0.5 * 0.0010)


def test_blind_picks_hold_the_same_number(m, px):
    d = bt.rebalance_dates(px.index, m.START)
    w = m.random_picks(px, d, 50)
    coin = np.array([c.endswith("-USD") for c in px.columns])
    assert ((w[:, :, coin] > 0).sum(axis=2) == 2).all() and ((w[:, :, ~coin] > 0).sum(axis=2) == 3).all()
    assert np.allclose(w.sum(axis=2), 1) and len(np.unique((w[0] > 0), axis=0)) > 5


def test_rebalance_never_spends_more_than_it_has(m):
    lane, p = dict(cash=500.0, units={}, fees=0.0), {"BTC-USD": 44000.0, "GLD": 339.0}
    cost = m.costs(["BTC-USD", "GLD"], 90, 10)
    m.rebalance(lane, {"BTC-USD": 0.4, "GLD": 0.6}, p, cost)
    assert lane["cash"] == pytest.approx(0, abs=1e-6)
    assert m.value(lane, p) + lane["fees"] == pytest.approx(500) and lane["fees"] == pytest.approx(0.4 * 500 * 0.009 + 0.6 * 500 * 0.001, rel=0.01)
    before = m.value(lane, p)
    m.rebalance(lane, {}, p, cost)
    assert lane["units"] == {} and lane["cash"] < before


def test_trial(m, monkeypatch, tmp_path, capsys):
    synthetic.install(monkeypatch, tmp_path)
    last = synthetic.prices(m.COINS + m.ETFS + ["SPY", "TLT"], "2026-01-01").iloc[-1]
    move, splits = {"x": 1.0}, pd.DataFrame(index=pd.DatetimeIndex([]))
    box = dict(splits=splits, div=splits)
    monkeypatch.setattr(m, "latest", lambda t: ({k: float(last[k]) * move["x"] for k in t}, box["splits"], box["div"]))
    monkeypatch.setattr(sys, "argv", ["x", "trial", "--capital", "500"])
    f = tmp_path / "paper/top-mix.json"

    def go(day):
        monkeypatch.setenv("QS_RUN_DATE", day)
        m.main()
        return json.loads(f.read_text())
    J = go("2026-12-16")
    assert set(J["lanes"]) == set(m.LANES) and len(J["lanes"]["top picks"]["units"]) == 5
    assert 495 < J["marks"][0]["top picks"] < 500 and J["marks"][0]["SPY"] == pytest.approx(499.5, abs=0.01)
    move["x"] = 1.1
    K = go("2026-12-17")
    assert K["lanes"]["top picks"]["units"] == J["lanes"]["top picks"]["units"]          # no month end: no trade
    assert K["marks"][1]["top picks"] == pytest.approx(J["marks"][0]["top picks"] * 1.1) and 500 < K["marks"][1]["T-bills"] < 500.2
    assert len(go("2026-12-17")["marks"]) == 2
    box["splits"] = pd.DataFrame({"SPY": [2.0]}, index=pd.to_datetime(["2026-12-18"]))
    assert go("2026-12-18")["lanes"]["SPY"]["units"]["SPY"] == pytest.approx(2 * K["lanes"]["SPY"]["units"]["SPY"])
    assert go("2026-12-19")["lanes"]["SPY"]["units"]["SPY"] == pytest.approx(2 * K["lanes"]["SPY"]["units"]["SPY"])
    n, cash = (J := go("2026-12-20"))["lanes"]["SPY"]["units"]["SPY"], J["lanes"]["SPY"]["cash"]
    box["div"] = pd.DataFrame({"SPY": [2.0]}, index=pd.to_datetime(["2026-12-21"]))
    assert go("2026-12-21")["lanes"]["SPY"]["cash"] == pytest.approx(cash + 2 * n, abs=0.01)
    assert go("2026-12-22")["lanes"]["SPY"]["cash"] == pytest.approx(cash + 2 * n, abs=0.02)     # paid once
    assert "no real money" in capsys.readouterr().out


def test_trial_trades_once_after_a_month_end(m, monkeypatch, tmp_path, capsys):
    cut = {"end": "2026-11-20"}
    synthetic.install(monkeypatch, tmp_path, lambda t, start, end=None, ohlcv=False: synthetic.prices(t, start).loc[:cut["end"]])
    monkeypatch.setattr(m, "latest", lambda t: ({k: float(synthetic.prices([k], "2026-01-01")[k].loc[:cut["end"]].iloc[-1]) for k in t}, *[pd.DataFrame(index=pd.DatetimeIndex([]))] * 2))
    monkeypatch.setattr(sys, "argv", ["x", "trial"])
    for end, day in (("2026-11-20", "2026-11-21"), ("2026-12-02", "2026-12-03"), ("2026-12-03", "2026-12-04")):
        cut["end"] = end
        monkeypatch.setenv("QS_RUN_DATE", day)
        m.main()
    assert capsys.readouterr().out.count("new month") == 1
    J = json.loads((tmp_path / "paper/top-mix.json").read_text())
    for k in (m.MIXED, m.PERMANENT):                         # put back on the fixed weights at the new month
        x, w = J["lanes"][k], m.fixed_weights(J)[k]
        assert x["fees"] > 500 * sum(w.values()) * 0.001 + 1e-6 and set(x["units"]) == set(w)
    assert J["decided"] == "2026-11-30" and all(lane["cash"] > -1e-6 for lane in J["lanes"].values())


def test_the_spy_and_bill_account_joins_a_running_trial(m, monkeypatch, tmp_path):
    synthetic.install(monkeypatch, tmp_path)
    last = synthetic.prices(m.COINS + m.ETFS + ["SPY", "TLT"], "2026-01-01").iloc[-1]
    none = pd.DataFrame(index=pd.DatetimeIndex([]))
    monkeypatch.setattr(m, "latest", lambda t: ({k: float(last[k]) for k in t}, none, none))
    monkeypatch.setattr(sys, "argv", ["x", "trial"])
    f = tmp_path / "paper/top-mix.json"
    m.main()
    J = json.loads(f.read_text())
    for k in (m.MIXED, m.PERMANENT):
        del J["lanes"][k], J["marks"][0][k]
    del J["spy_share"]
    f.write_text(json.dumps(J))
    monkeypatch.setattr(sys, "argv", ["x", "trial", "--spy-share", "60"])
    m.main()
    K = json.loads(f.read_text())
    x = K["lanes"][m.MIXED]
    assert x["units"]["SPY"] * last["SPY"] == pytest.approx(300, abs=0.5) and x["cash"] == pytest.approx(200, abs=0.5)
    assert all(K["lanes"][k] == J["lanes"][k] for k in J["lanes"])
    q = K["lanes"][m.PERMANENT]
    assert set(q["units"]) == {"SPY", "TLT", "GLD"} and all(u * last[t] == pytest.approx(125, abs=0.3) for t, u in q["units"].items()) and q["cash"] == pytest.approx(125, abs=0.3)
    monkeypatch.setattr(sys, "argv", ["x", "trial", "--spy-share", "90"])
    m.main()
    assert json.loads(f.read_text())["spy_share"] == 0.6      # fixed once it exists


def test_splits_of_spy_and_bills(m, monkeypatch, tmp_path, capsys):
    synthetic.install(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["x", "spy-bills"])
    m.main()
    t = {ln.split("%")[0]: ln for ln in capsys.readouterr().out.splitlines() if "% SPY" in ln}
    assert list(t) == ["0", "25", "50", "75", "100"] and " 0%" in t["0"]
    fall = [int(ln.split("$")[1].split()[1].strip("%")) for ln in t.values()]
    assert fall == sorted(fall, reverse=True)                # more SPY, deeper falls


def test_known_mixes(m, monkeypatch, tmp_path, capsys):
    for w in m.MIXES.values():
        assert w == "trend" or 0 < sum(w.values()) <= 1 + 1e-9
    px = synthetic.prices(["SPY", "EFA", "IEF", "TLT", "GLD", "DBC"], "2006-07-03")
    d = bt.rebalance_dates(px.index, px.index[0])
    full = m.mix_weights(px, d)["SPY with 10-month trend"]["SPY"]
    assert set(full.unique()) == {0.0, 1.0} and full.iloc[:9].eq(0).all()
    for cut in (40, 111, 200):                               # only prices up to the decision
        assert m.mix_weights(px.loc[:d[cut]], d[:cut + 1])["SPY with 10-month trend"]["SPY"].equals(full.iloc[:cut + 1])
    synthetic.install(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["x", "mixes"])
    m.main()
    out = capsys.readouterr().out
    assert "needs a t-stat of 2.64" in out and all(k in out for k in m.MIXES)
