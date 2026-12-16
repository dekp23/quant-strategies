"""The lab, the contract sizer, the journal and the three market monitors, offline."""
import datetime as dt
import json
import sys

import numpy as np
import pandas as pd
import pytest

import synthetic
from _lib import bt, data
from _lib.contracts import CONTRACTS, lookup


@pytest.fixture
def tool(script, monkeypatch, tmp_path):
    synthetic.install(monkeypatch, tmp_path)

    def call(slug, *argv, prices_fn=None):
        if prices_fn:
            monkeypatch.setattr(data, "prices", prices_fn)
        monkeypatch.setattr(sys, "argv", [slug, *argv])
        script(f"strategies/{slug}/strategy.py").main()
    return call


def ledger(tmp_path):
    return json.loads((tmp_path / "research/ideas.json").read_text())


def flat(level):
    """Price source with fixed closes: {ticker: last close}. Every earlier close is the same unless changed in `level`."""
    def f(tickers, start, end=None, ohlcv=False):
        return pd.DataFrame({t: float(level[t]) for t in sorted(set(tickers)) if t in level}, index=level["days"])
    return f


# ---------------------------------------------------------------- calendars and contracts

def test_crypto_day_ends_at_midnight_utc():
    d = {"close": pd.DataFrame({"BTC-USD": [1.0, 2.0]}, index=pd.to_datetime(["2026-12-15", "2026-12-16"]))}
    late = pd.Timestamp("2026-12-16 23:59", tz="UTC")
    assert list(data.finish_days(d, late)["close"]["BTC-USD"]) == [1.0]
    assert len(data.finish_days(d, late + pd.Timedelta(minutes=2))["close"]) == 2


def test_mixed_calendar_keeps_the_weekend_return():
    days = pd.date_range("2026-12-11", "2026-12-14")        # Friday to Monday
    c = pd.DataFrame({"BTC-USD": [100, 110, 121, 121.0], "SPY": [50, np.nan, np.nan, 51]}, index=days)
    out = data.one_calendar({"close": c})["close"]
    assert len(out) == 2 and out["BTC-USD"].pct_change().iloc[-1] == pytest.approx(0.21)


@pytest.mark.parametrize("symbol,dollars,front", [("CL", 1000, "CL=F"), ("MCL", 100, "CL=F"), ("ES", 50, "ES=F"), ("MES", 5, "ES=F"), ("MGC", 10, "GC=F"),
                                                  ("ZC", 50, "ZC=F"), ("MBT", 0.1, "BTC=F")])
def test_contract_sizes(symbol, dollars, front):
    _, per_point, yahoo = lookup(symbol)
    assert per_point == pytest.approx(dollars) and yahoo.split("=")[0] in (front.split("=")[0], symbol)
    assert lookup("SPY") is None


# ---------------------------------------------------------------- idea-lab

IDEA = ("--name", "gold", "--rule", "trend", "--universe", "GLD,SLV", "--why", "test")


def test_training_never_shows_the_locked_years(tool, tmp_path, capsys):
    tool("idea-lab", *IDEA)
    first = capsys.readouterr().out
    lock = pd.Timestamp(ledger(tmp_path)["locks"]["GLD"])
    assert (synthetic.IDX[-1] - lock).days >= 3 * 365.25

    def shocked(*a, **k):
        d = synthetic.prices(*a, **k)
        late = d.index >= lock
        d.loc[late] = d.loc[late].mul(np.exp(np.cumsum(np.full(late.sum(), 0.01))), axis=0)
        return d
    (tmp_path / "research/ideas.json").unlink()
    tool("idea-lab", *IDEA, prices_fn=shocked)
    assert capsys.readouterr().out == first


def test_a_later_start_cannot_show_locked_years(tool, tmp_path, capsys):
    tool("idea-lab", *IDEA)
    lock = ledger(tmp_path)["locks"]["GLD"]
    tool("idea-lab", "--name", "gold2", "--rule", "breakout", "--universe", "GLD", "--start", "2015-01-01")
    assert f"locked from {lock} on\n" in capsys.readouterr().out.split("idea gold2")[1]


def test_markets_with_different_locks(script):
    f = script("strategies/idea-lab/strategy.py").lock_dates
    px = pd.DataFrame({"A": 1.0, "B": 1.0, "C": 1.0}, index=pd.bdate_range("2010-01-01", "2026-12-15"))
    L = dict(locks={"A": "2020-01-01", "B": "2022-01-01"})
    assert [str(x.date()) for x in f(L, px)] == ["2020-01-01", "2022-01-01"]
    assert L["locks"] == {"A": "2020-01-01", "B": "2022-01-01", "C": "2020-01-01"}      # B's shown years are never re-locked


def test_the_holdout_opens_once(tool, tmp_path, capsys):
    tool("idea-lab", *IDEA)
    tool("idea-lab", *IDEA, "--lookback", "60")
    tool("idea-lab", "--name", "gold", "--open-holdout")
    L = ledger(tmp_path)
    assert len(L["ideas"]["gold"]["trials"]) == 2 and L["ideas"]["gold"]["opened"]["spec"]["lookback"] == 60
    assert json.loads((tmp_path / "idea-gold_verdict.json").read_text())["verdict"] == "KILL"
    with pytest.raises(SystemExit, match="finished"):
        tool("idea-lab", *IDEA)
    tool("idea-lab", "--name", "again", "--rule", "trend", "--universe", "GLD,USO", "--lookback", "90")
    with pytest.raises(SystemExit, match="REFUSED"):
        tool("idea-lab", "--name", "again", "--open-holdout")
    assert "opened" not in ledger(tmp_path)["ideas"]["again"]
    tool("idea-lab")
    assert "The next one needs t >= 2.24" in capsys.readouterr().out


def test_continuous_futures_are_refused(tool):
    with pytest.raises(SystemExit, match="rolls"):
        tool("idea-lab", "--name", "oil", "--rule", "trend", "--universe", "CL=F")


def test_the_lab_finds_a_planted_trend_and_keeps_its_positions_fresh(tool, tmp_path, monkeypatch):
    def trending(tickers, start, end=None, ohlcv=False):
        n, out = len(synthetic.IDX), {}
        for t in sorted(set(tickers)):
            g = synthetic._rng(t)
            out[t] = 50 * np.exp(np.cumsum(np.repeat(g.choice([-1, 1], n // 500 + 1), 500)[:n] * 0.0012 + 0.01 * g.standard_normal(n)))
        return pd.DataFrame(out, index=synthetic.IDX).loc[start:]
    uni = ("--universe", "GLD,SLV,USO,UNG,CPER,CORN")
    tool("idea-lab", "--name", "planted", "--rule", "trend", *uni, prices_fn=trending)
    tool("idea-lab", "--name", "planted", "--open-holdout")
    assert ledger(tmp_path)["ideas"]["planted"]["opened"]["verdict"] == "PASS"
    monkeypatch.setenv("QS_RUN_DATE", "2030-01-01")
    tool("idea-lab")
    v = json.loads((tmp_path / "idea-planted_verdict.json").read_text())
    assert v["verdict"] == "PASS" and v["run_date"] == "2030-01-01"


@pytest.mark.parametrize("rule", ["trend", "ma-cross", "breakout", "reversion", "rank"])
def test_rules_use_only_the_past(script, rule):
    m = script("strategies/idea-lab/strategy.py")
    px = synthetic.prices(["GLD", "SLV", "USO", "UNG", "CPER", "CORN"], "2015-01-01")
    spec = dict(rule=rule, side="both", lookback=60, slow=120, z=1.5, every=5, cost_bps=10, lag_days=1)
    w = m.weights(px, px.pct_change(fill_method=None), spec)
    assert w.abs().sum(axis=1).max() <= 1 + 1e-9 and (w > 0).any().any() and (w < 0).any().any()
    for cut in (1000, 1501, 2003):
        short = px.iloc[:cut]
        pd.testing.assert_frame_equal(m.weights(short, short.pct_change(fill_method=None), spec), w.iloc[:cut], check_freq=False)


# ---------------------------------------------------------------- futures-sizing

def test_sizing(tool, tmp_path, capsys):
    tool("futures-sizing", "--account", "100000", "--contracts", "MGC,GC")
    out = capsys.readouterr().out
    assert "NOT A STRATEGY" in out and "MGC" in out
    f = next(tmp_path.glob("futures-sizing*.csv"))
    r = pd.read_csv(f, index_col=0)
    small = r.loc["MGC"]
    assert r.loc["GC"].notional / small.notional == pytest.approx(10, rel=1e-6)
    for x in r.itertuples():
        # the limits hold for the size given, and one more contract would break one of them
        assert x.contracts * x.loss_per_contract <= 500.01 and x.contracts * x.notional <= 100000.01
        assert (x.contracts + 1) * x.loss_per_contract > 500 or (x.contracts + 1) * x.notional > 100000


def test_both_limits_bind(script):
    size = script("strategies/futures-sizing/strategy.py").size
    r = size(100000, 0.005, 4000.0, 10, 10.0, 2.0, 1.0)      # risk allows 2 contracts of $40,000, leverage also 2
    assert r["contracts"] == 2 and r["min_account"] == 40000
    assert size(100000, 0.02, 4000.0, 10, 10.0, 2.0, 1.0)["contracts"] == 2     # leverage binds
    assert size(100000, 0.005, 4000.0, 10, 10.0, 2.0, 9.0)["contracts"] == 2    # risk binds
    assert size(30000, 0.02, 4000.0, 10, 10.0, 2.0, 1.0)["limited_by"] == "leverage"


# ---------------------------------------------------------------- paper-journal

@pytest.fixture
def account(tool, tmp_path):
    level = dict(days=pd.bdate_range("2026-12-01", "2026-12-14"), SPY=600, GLD=400, **{"GC=F": 4000})
    level.update({"MGC=F": 4000, "BTC-USD": 80000})

    def call(*argv, day=None, **change):
        level.update({k.replace("_", "="): v for k, v in change.items()})
        if day:
            level["days"] = pd.bdate_range("2026-12-01", day)
        tool("paper-journal", *argv, prices_fn=flat(level))
        return json.loads((tmp_path / "paper/journal.json").read_text())
    call("init", "--capital", "100000")
    return call


def test_journal_arithmetic(account, capsys):
    account("open", "MGC", "--side", "long", "--qty", "1", "--stop", "3960", "--why", "x")
    account("open", "GLD", "--side", "short", "--qty", "10", "--stop", "410", "--why", "x")
    J = account("mark", day="2026-12-15", MGC_F=4010, GC_F=4010, GLD=390, SPY=606)
    fees = 4000 * 10 * 1e-3 + 400 * 10 * 1e-3
    assert J["marks"][-1]["equity"] == pytest.approx(100000 + 100 + 100 - fees)
    J = account("close", "1")
    t = J["trades"][0]
    assert t["exit"] == 4010 and t["fees"] == pytest.approx(4000 * 10 * 1e-3 + 4010 * 10 * 1e-3)
    capsys.readouterr()
    account("report")
    out = capsys.readouterr().out
    assert "1.00%" in out and "Too early to judge" in out


def test_journal_limits(account):
    for argv, why in ((("--qty", "2", "--stop", "3970"), "REFUSED: the stop would lose"), (("--qty", "3", "--stop", "3990"), "REFUSED: total exposure"),
                      (("--qty", "1", "--stop", "4100"), "below"), (("--qty", "0.5", "--stop", "3990"), "whole number"), (("--qty", "1"), "--stop is needed")):
        with pytest.raises(SystemExit, match=why):
            account("open", "MGC", "--side", "long", "--why", "x", *argv)
    with pytest.raises(SystemExit, match="restarted"):
        account("init")


def test_stop_and_lock(account, capsys):
    account("open", "GLD", "--side", "long", "--qty", "200", "--stop", "398", "--why", "x")
    J = account("mark", GLD=395)
    assert J["trades"][0]["exit"] is None                    # not on the day it was opened
    J = account("mark", day="2026-12-15", GLD=385)
    assert J["trades"][0]["exit"] == 385 and J["locked"]     # a gap through the stop: 3% lost, not 0.4%
    with pytest.raises(SystemExit, match="LOCKED"):
        account("open", "GLD", "--side", "long", "--qty", "1", "--stop", "380", "--why", "x")
    with pytest.raises(SystemExit, match="RESTART"):
        account("unlock", "restart")
    assert account("unlock", "RESTART")["locked"] is None


def test_follow(account, tmp_path):
    book = tmp_path / "paper-book.csv"
    pd.DataFrame({"weight": [0.3, -0.2]}, index=["GLD", "SPY"]).to_csv(book)
    J = account("follow")
    assert {t["symbol"]: (t["side"], round(t["qty"] * t["entry"])) for t in J["trades"]} == {"GLD": ("long", 30000), "SPY": ("short", 20000)}
    assert len(account("follow")["trades"]) == 2             # the same book again: no trades, no costs
    pd.DataFrame({"weight": []}).to_csv(book)
    assert all(t["exit"] for t in account("follow")["trades"])


# ---------------------------------------------------------------- the monitors

def test_curve_signs(script):
    m = script("bots/futures-curve/bot.py")
    c = CONTRACTS["CL"]
    chain = m.symbols(c, dt.date(2026, 12, 16), 14)
    assert chain[0] == ("CLZ26.NYM", dt.date(2026, 12, 1)) and chain[1][0] == "CLF27.NYM"
    day = pd.Timestamp("2026-12-15")
    syms = [s for s, _ in chain[1:]]

    def table(step):
        close = pd.DataFrame({s: [80 * step ** (i / 12)] for i, s in enumerate(syms)}, index=[day])
        close[chain[0][0]] = np.nan                          # expired
        return m.curve(chain, close, close * 0 + 100)
    up, down = m.summary(c, table(1.10)), m.summary(c, table(0.90))
    assert up["front"] == "CLF27" and up["shape"] == "contango" and up["roll_year_pct"] == pytest.approx((1 / 1.1 - 1) * 100)
    assert up["roll_next_pct"] == pytest.approx(up["roll_year_pct"])
    assert down["shape"] == "backwardation" and down["roll_year_pct"] > 0


def test_curve_uses_one_finished_day(script):
    m = script("bots/futures-curve/bot.py")
    days = pd.to_datetime(["2026-12-14", "2026-12-15", "2026-12-16"])
    noon = pd.Timestamp("2026-12-16 14:20", tz="America/New_York")
    assert list(m.finished(days, noon)) == list(days[:2]) and len(m.finished(days, noon + pd.Timedelta(hours=3))) == 3
    close = pd.DataFrame({"CLF27.NYM": [70.0, 71], "CLG27.NYM": [70.0, np.nan], "CLH27.NYM": [70.0, 72], "CLJ27.NYM": [70.0, 90]}, index=days[:2])
    vol = close * 0 + 10
    vol.loc[days[1], "CLJ27.NYM"] = 0                        # a price nobody traded at
    t = m.curve([(s, dt.date(2027, i + 1, 1)) for i, s in enumerate(close)], close, vol)
    assert list(t.symbol) == ["CLF27.NYM", "CLH27.NYM"] and set(t.day) == {"2026-12-15"}


def test_evening_bar_of_tomorrow_is_dropped():
    d = {"close": pd.DataFrame({"CL=F": [1.0, 2, 3]}, index=pd.to_datetime(["2026-12-15", "2026-12-16", "2026-12-17"]))}
    f = lambda t: len(data.drop_open_session(d, pd.Timestamp(t, tz="America/New_York"))["close"])
    assert f("2026-12-16 20:00") == 2 and f("2026-12-16 12:00") == 1 and f("2026-12-17 20:00") == 3


def test_commodity_codes_are_checked_by_name(script, monkeypatch):
    m = script("bots/cftc-commodity-positioning/bot.py")
    rows = [dict(market_and_exchange_names="GOLD - COMMODITY EXCHANGE INC.", report_date_as_yyyy_mm_dd=f"2026-12-{d:02d}T00:00:00.000", open_interest_all="1000",
                 m_money_positions_long_all=str(lo), m_money_positions_short_all="100") for d, lo in ((8, 300), (1, 250))]
    monkeypatch.setattr(m, "get_json", lambda *a, **k: rows)
    df = m.load("088691", "GOLD", 3)
    assert list(df.net) == [150, 200] and df.net_pct_oi.iloc[-1] == pytest.approx(20)
    with pytest.raises(RuntimeError, match="expected SILVER"):
        m.load("088691", "SILVER", 3)


def test_carry_numbers(script):
    m = script("bots/crypto-carry-monitor/bot.py")
    s = pd.Series(0.10 / m.HOURS, index=pd.date_range("2025-12-16", periods=m.HOURS, freq="h", tz="UTC"))
    x = m.stats(s, 80)
    assert x["last_30d"] == pytest.approx(10) and x["all_yearly"] == pytest.approx(10)
    assert x["kept_after_cost"] == pytest.approx(9.2, abs=0.05) and x["breakeven_days"] == pytest.approx(29.2)
    assert x["hours_negative"] == 0 and m.stats(-s, 80)["breakeven_days"] == float("inf")


@pytest.fixture
def bot(script, monkeypatch, tmp_path):
    import _common
    monkeypatch.setattr(_common, "OUT_DIR", tmp_path)

    def call(name, patch, *argv):
        m = script(f"bots/{name}/bot.py")
        for k, v in patch.items():
            monkeypatch.setattr(m, k, v)
        monkeypatch.setattr(sys, "argv", [name, *argv])
        m.main()
        return pd.read_csv(next(p for p in tmp_path.glob(f"{name}_*.csv") if "history" not in p.name))
    return call


def test_curve_report(bot, monkeypatch, tmp_path, capsys):
    import yfinance as yf
    days = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=5) - pd.Timedelta(days=1)

    def download(syms, **k):
        one = pd.DataFrame({s: 70.0 + i for i, s in enumerate(syms)}, index=days)
        return pd.concat({"Close": one, "Volume": one}, axis=1)
    monkeypatch.setattr(yf, "download", download)
    for _ in range(2):
        r = bot("futures-curve", {}, "--roots", "CL,NG", "--detail", "CL")
    assert set(r.root) == {"CL", "NG"} and (r["shape"] == "contango").all()
    h = pd.read_csv(tmp_path / "futures-curve_prices_history.csv")
    assert h.day.nunique() == 1 and not h.symbol.duplicated().any()         # a second run on one day replaces the first
    assert "vs_first" in capsys.readouterr().out


def test_commodity_report(bot, capsys):
    def rows(url, params, **k):
        name = "GOLD - CMX" if "088691" in params["$where"] else "CORN - CBT"
        return [dict(market_and_exchange_names=name, report_date_as_yyyy_mm_dd=f"2026-{m:02d}-01T00:00:00.000", open_interest_all="1000",
                     m_money_positions_long_all=str(100 * m), m_money_positions_short_all="100") for m in range(12, 0, -1)]
    r = bot("cftc-commodity-positioning", {"get_json": rows}, "--markets", "Gold,Corn")
    assert (r.pctile == 100).all() and "Crowded long (top decile): Gold, Corn" in capsys.readouterr().out


def test_carry_report(bot, capsys):
    t = pd.date_range("2025-12-16", periods=8760, freq="h", tz="UTC")
    j = dict(rates=[dict(timestamp=x.isoformat(), relativeFundingRate=0.03 / 8760) for x in t])
    r = bot("crypto-carry-monitor", {"get_json": lambda *a, **k: j, "http_get": lambda *a, **k: "d,DTB3\n2026-12-14,3.60\n2026-12-15,.\n"}, "--coins", "BTC")
    assert r.all_yearly[0] == pytest.approx(3) and "did NOT beat the T-bill (+2.2% against 3.6%)" in capsys.readouterr().out
