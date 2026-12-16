import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


def hold(**kw):
    return pd.DataFrame([dict(cusip=c, name=c, value=v, shares=s) for c, (v, s) in kw.items()])


def test_13f_split_is_not_a_purchase(script):
    m = script("bots/sec-13f-tracker/bot.py").compare(hold(NV=(1.1e8, 1.05e6), BUY=(9e7, 9e5), CUT=(5e6, 5e4)),
                                                     hold(NV=(1.0e8, 1.00e5), BUY=(3e7, 3e5), CUT=(5e7, 5e5))).set_index("cusip")
    assert m.split.to_dict() == {"NV": 10.0, "BUY": 1.0, "CUT": 1.0}
    assert m.chg_pct["NV"] == pytest.approx(5)
    assert m.chg_pct["BUY"] == pytest.approx(200)


@pytest.mark.parametrize("q,px,want", [(2.0, 0.625, 2), (2.2, 0.45, 2), (0.05, 22.0, 0.05), (1.5, 0.7, 1), (4.0, 0.95, 1), (3.1, 0.30, 3)])
def test_split_factor(script, q, px, want):
    assert script("bots/sec-13f-tracker/bot.py").split_factor(100 * q, 100, 100 * q * 50 * px, 100 * 50) == pytest.approx(want)


def test_funding_interval(script):
    f = script("bots/crypto-funding-oi/bot.py").interval_hours
    assert f({"interval": "4h"}) == (4.0, True)
    assert f({}) == (8.0, False) and f(None) == (8.0, False) and f({"interval": "xh"}) == (8.0, False)


@pytest.mark.parametrize("bot", ["sec-13f-tracker", "insider-buys"])
def test_sec_bots_refuse_to_run_without_a_contact(bot):
    env = {k: v for k, v in os.environ.items() if k != "SEC_USER_AGENT"}
    p = subprocess.run([sys.executable, str(ROOT / f"bots/{bot}/bot.py")], env=env, capture_output=True, text=True)
    assert p.returncode != 0 and "SEC_USER_AGENT" in p.stderr


@pytest.fixture
def desk(script, tmp_path, monkeypatch):
    m = script("astra/agent.py")
    for d in ("out", "strategies/out", "bots/demo", "bots/out"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "bots/demo/SKILL.md").write_text("x")
    (tmp_path / "bots/demo/bot.py").write_text("import os\nprint(sorted(k for k in os.environ if 'API_KEY' in k or 'ACCESS_KEY' in k), os.environ['QS_RUN_DATE'])")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.delenv("QS_HOME", raising=False)
    return m.Desk("2026-01-02")


def test_agent_paths_are_contained(desk, tmp_path):
    (tmp_path / "secret").write_text("s")
    assert desk.call("read_file", {"path": "secret"}).startswith("error")
    assert desk.call("read_file", {"path": "out/../secret"}).startswith("error")
    assert desk.call("write_file", {"path": "strategies/out/x", "text": ""}).startswith("error")
    (tmp_path / "strategies/out/a.csv").write_text("ok")
    assert desk.call("read_file", {"path": "strategies/out/a.csv"}) == "ok"
    assert desk.call("run", {"name": "demo", "args": ["a;b"]}).startswith("error")


def test_agent_scripts_do_not_see_the_api_key(desk, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "x")
    out = desk.call("run", {"name": "demo"})
    assert out.startswith("exit code: 0") and "[] 2026-01-02" in out


def test_memo_carries_the_real_verdicts(desk, tmp_path):
    (tmp_path / "strategies/out/z_verdict.json").write_text(json.dumps(dict(label="z", verdict="KILL", run_date="2026-01-02", t=0.4, sharpe=0.1)))
    desk.call("finish", {"memo": "z: PASS"})
    assert "| z | KILL |" in (tmp_path / "out/astra/2026-01-02/memo.md").read_text()


def test_macro_bot_reports_the_history_it_really_has(script, monkeypatch, tmp_path, capsys):
    import _common
    m = script("bots/macro-regime/bot.py")
    monkeypatch.setattr(_common, "OUT_DIR", tmp_path)
    days = pd.bdate_range("2015-01-01", "2026-12-15")

    def fetch(sid):
        s = pd.Series(range(len(days)), index=days, dtype=float) / 1000 + 1
        if sid == "CPIAUCSL":
            s = pd.Series([100 * 1.002 ** i for i in range(140)], index=pd.date_range("2015-01-01", periods=140, freq="MS"))
        return s[s.index >= "2023-12-18"] if sid == "BAMLH0A0HYM2" else s
    monkeypatch.setattr(m, "fetch", fetch)
    monkeypatch.setattr(sys, "argv", ["x"])
    m.main()
    out = capsys.readouterr().out
    assert "Less than 5 years available from FRED: BAMLH0A0HYM2." in out
    r = pd.read_csv(next(tmp_path.glob("*.csv"))).set_index("series")
    assert r.hist_y["BAMLH0A0HYM2"] == pytest.approx(3.0, abs=0.1) and r.hist_y["T10Y2Y"] == pytest.approx(5.0, abs=0.1)


def test_crypto_bot_annualises_with_the_real_period(script, monkeypatch, tmp_path, capsys):
    import _common
    m = script("bots/crypto-funding-oi/bot.py")
    monkeypatch.setattr(_common, "OUT_DIR", tmp_path)
    syms = ["BTC/USDT:USDT", "AAA/USDT:USDT", "BBB/USDT:USDT"]

    class Ex:
        markets = {s: dict(swap=True, linear=True, quote="USDT", active=True, info={}) for s in syms}
        has = {"fetchFundingIntervals": True}

        def fetch_funding_rates(self):
            return {s: {"fundingRate": 0.0001} for s in syms}

        def fetch_funding_intervals(self):
            return {"BTC/USDT:USDT": {"interval": "8h"}, "AAA/USDT:USDT": {"interval": "4h"}}

        def fetch_open_interest(self, s):
            return {"openInterestValue": 1e9}
    tick = {s: dict(quoteVolume=1e8, last=10.0, percentage=1.0) for s in syms}
    monkeypatch.setattr(m, "connect", lambda names: ("fake", Ex(), tick))
    monkeypatch.setattr(sys, "argv", ["x"])
    m.main()
    r = pd.read_csv(next(tmp_path.glob("*.csv"))).set_index("symbol")
    assert r.annualized_pct.round(2).to_dict() == {"BTC": 10.95, "AAA": 21.90, "BBB": 10.95}
    assert "8?" in capsys.readouterr().out


def test_13f_bot_end_to_end_on_a_fake_fund(script, monkeypatch, tmp_path, capsys):
    import _common
    m = script("bots/sec-13f-tracker/bot.py")
    monkeypatch.setattr(_common, "OUT_DIR", tmp_path)
    monkeypatch.setenv("SEC_USER_AGENT", "Test me@test.org")
    subs = dict(name="CITADEL ADVISORS LLC", filings=dict(recent=dict(
        form=["13F-HR/A", "13F-HR", "13F-HR", "13F-HR"], accessionNumber=["0", "1", "1b", "2"],
        filingDate=["2026-11-20", "2026-11-14", "2026-11-14", "2026-08-14"], reportDate=["2026-09-30", "2026-09-30", "2026-09-30", "2026-06-30"])))
    monkeypatch.setattr(m, "get_json", lambda *a, **k: subs)
    monkeypatch.setattr(m, "holdings", lambda cik, f: hold(NV=(1.1e8, 1.0e6)) if f["acc"] == "1" else hold(NV=(1.0e8, 1.0e5), OLD=(5e6, 10.0)))
    monkeypatch.setattr(sys, "argv", ["x", "--funds", "Citadel Advisors"])
    m.main()
    out = capsys.readouterr().out
    assert "2026-09-30 vs 2026-06-30" in out and "likely stock split: NV (x10)" in out
