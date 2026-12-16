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


def two_quarters():
    """Three funds. prices: SPLT 100 -> 27 (4-for-1), DROP 100 -> 60 (a fall funds bought), OLD became NEWID, REV 1 -> 15."""
    now = [hold(SPLT=(27 * q, q), DROP=(60 * d, d), NEWID=(52 * n, n), REV2=(15 * 50, 50), SAME=(1000, 100))
           for q, d, n in ((5200, 2100, 300), (3600, 1950, 450), (9000, 2300, 200))]
    before = [hold(SPLT=(100 * 1000, 1000), DROP=(100 * 1000, 1000), OLDID=(50 * 300, 300), REV1=(1000, 1000), SAME=(1000, 100)) for _ in range(3)]
    names = dict(SPLT="CROWDSTRIKE HLDGS INC", DROP="CORNING INC", NEWID="EXXONMOBIL HOLDINGS CORP", OLDID="EXXON MOBIL CORP",
                 REV1="ALIGHT INC", REV2="ALIGHT INC", SAME="SAME CO")
    for d in now + before:
        d["name"] = d.cusip.map(names)
    return {f"F{i}": (c, p) for i, (c, p) in enumerate(zip(now, before))}


def test_13f_split_needs_evidence(script):
    m = script("bots/sec-13f-tracker/bot.py")
    pairs = two_quarters()
    factor, moved, unclear = m.corporate_actions(pairs, None)
    assert factor == {} and moved == {"OLDID": "NEWID"} and unclear == ["ALIGHT INC"]
    cal = [("CROWDSTRIKE", 4.0), ("ALIGHT", 1 / 20), ("CORNINGWARE", 2.0), ("KLA", 10.0)]
    factor, moved, unclear = m.corporate_actions(pairs, cal)
    assert factor == {"SPLT": 4.0, "REV2": 1 / 20} and moved == {"OLDID": "NEWID", "REV1": "REV2"} and unclear == []
    r = m.compare(*pairs["F0"], factor, moved).set_index("cusip")
    assert r.chg_pct["SPLT"] == pytest.approx(30) and r.chg_pct["DROP"] == pytest.approx(110)
    assert r.kind["NEWID"] == "hold" and r.trade["NEWID"] == 0 and "OLDID" not in r.index
    assert r.trade["REV2"] == pytest.approx(0)


def test_13f_exact_multiple_is_evidence(script):
    m = script("bots/sec-13f-tracker/bot.py")
    pairs = {"A": (hold(E=(33 * 3000, 3000)), hold(E=(100 * 1000, 1000))), "B": (hold(E=(33 * 700, 700)), hold(E=(100 * 900, 900)))}
    assert m.corporate_actions(pairs, None)[0] == {"E": 3.0}
    same_price = {"A": (hold(E=(100 * 3000, 3000)), hold(E=(100 * 1000, 1000)))}
    assert m.corporate_actions(same_price, None)[0] == {}


@pytest.mark.parametrize("a,b,same", [
    ("EXXON MOBIL CORP", "ExxonMobil Holdings Corp", True), ("GATES INDL CORP PLC", "Gates Industrial Corporation plc", True),
    ("MONSTER BEVERAGE CORP NEW", "Monster Beverage Corporation", True), ("ELECTRONIC ARTS INC", "Electra Therapeutics", False),
    ("KLA CORP", "Klaviyo, Inc.", False), ("COLUMBIA FINL INC", "Columbus Circle Cap", False),
    ("SOUTHERN CO", "Southern States Bancshares", False), ("WILLIS LEASE FIN CORP", "Willis Lease Finance Corporation", True),
    ("ROCKWELL MED INC", "Rockwell Medical, Inc.", True), ("COLLPLANT BIOTECHNOLOGIES LT", "CollPlant Biotechnologies Ltd.", True)])
def test_company_names(script, a, b, same):
    m = script("bots/sec-13f-tracker/bot.py")
    assert m.same_company(m.name_key(a), m.name_key(b)) is same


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


def test_crypto_volume_of_okx_swaps(script):
    m = script("bots/crypto-funding-oi/bot.py")
    import ccxt
    ex = ccxt.okx({"options": {"defaultType": "swap"}})
    t = ex.parse_ticker({"instType": "SWAP", "instId": "BTC-USDT-SWAP", "last": "100000", "open24h": "99000", "volCcy24h": "5000", "vol24h": "500000", "ts": "1700000000000"})
    assert t["quoteVolume"] is None or t["quoteVolume"] > 0
    assert m.quote_volume(t) == pytest.approx(5e8)


def test_insider_header_names_only_the_days_it_read(script, monkeypatch, tmp_path, capsys):
    import _common
    m = script("bots/insider-buys/bot.py")
    monkeypatch.setattr(_common, "OUT_DIR", tmp_path)
    monkeypatch.setenv("SEC_USER_AGENT", "Test me@test.org")
    monkeypatch.setattr(m, "index_days", lambda n: [("20261215", "a"), ("20261214", "b")])
    monkeypatch.setattr(m, "form4_list", lambda u: [u + str(i) for i in range(5)])
    row = dict(date="2026-12-15", ticker="X", company="X", insider="I", role="Director", shares=1e4, price=10.0, dollars=1e5, filing="f")
    monkeypatch.setattr(m, "parse_filing", lambda p: [row])
    monkeypatch.setattr(sys, "argv", ["x", "--max-filings", "5"])
    m.main()
    out = capsys.readouterr().out
    assert "filing days 20261215 to 20261215, 5 of 10 filings opened" in out and "only 0 opened" in out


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
    monkeypatch.setattr(m, "split_calendar", lambda start, end: None)
    monkeypatch.setattr(sys, "argv", ["x", "--funds", "Citadel Advisors"])
    m.main()
    out = capsys.readouterr().out
    assert "2026-09-30 vs 2026-06-30" in out and "stock splits: NV (x10)" in out and "calendar could not be read" in out


def test_a_second_memo_keeps_the_first(desk, tmp_path):
    for text in ("one", "two", "three"):
        desk.call("finish", {"memo": text})
    d = tmp_path / "out/astra/2026-01-02"
    assert [(d / f).read_text().split()[0] for f in ("memo_earlier_1.md", "memo_earlier_2.md", "memo.md")] == ["one", "two", "three"]


def test_crypto_only_filter_and_small_prices(script):
    m = script("bots/crypto-funding-oi/bot.py")
    assert m.is_tradfi({"info": {"instCategory": "3"}}) and m.is_tradfi({"info": {"underlyingType": "EQUITY"}})
    assert not m.is_tradfi({"info": {"instCategory": "1"}}) and not m.is_tradfi({"info": {}})
    assert [m.price_text(x) for x in (42949.4, 53.46, 0.0428, 0.0034567, 0.0000031)] == ["42,949.4", "53.46", "0.0428", "0.00346", "3.10e-06"]


def test_split_calendar_reads_yahoo_columns(script, monkeypatch):
    m = script("bots/sec-13f-tracker/bot.py")
    import yfinance as yf
    df = pd.DataFrame({"Company": ["CrowdStrike Holdings, Inc.", "Foreign", "Southern States", "Alight, Inc."],
                       "Old Share Worth": [1, 1, 100, 20], "Share Worth": [4, 2, 105, 1]}, index=pd.Index(["CRWD", "X.NS", "SSBK", "ALIT"], name="Symbol"))
    monkeypatch.setattr(m, "yf_session", lambda: None)
    monkeypatch.setattr(yf, "Calendars", lambda session=None: type("C", (), {"get_splits_calendar": lambda self, **k: df})())
    assert m.split_calendar("2026-06-30", "2026-09-30") == [("CROWDSTRIKE", 4.0), ("ALIGHT", 0.05)]
