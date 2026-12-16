#!/usr/bin/env python3
"""sec-13f-tracker: what famous funds bought and sold last quarter, straight from SEC EDGAR 13F-HR filings.

Free, no API key. Set SEC_USER_AGENT="Your Name you@example.com" (SEC asks for a contact).
"""
import argparse
import io
import math
import re
import sys
import time
from pathlib import Path

import pandas as pd
from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import get_json, http_get, head, money, require_sec_contact, table, write_out, yf_session  # noqa: E402

# CIKs verified on SEC EDGAR (the bot re-checks the registered name on every run).
FUNDS = {
    "Citadel Advisors": (1423053, "CITADEL ADVISORS"),
    "Bridgewater": (1350694, "BRIDGEWATER ASSOCIATES"),
    "Renaissance": (1037389, "RENAISSANCE TECHNOLOGIES"),
    "Two Sigma": (1179392, "TWO SIGMA INVESTMENTS"),
    "D. E. Shaw": (1009207, "D. E. SHAW"),
    "Millennium": (1273087, "MILLENNIUM MANAGEMENT"),
    "AQR": (1167557, "AQR CAPITAL MANAGEMENT"),
    "Point72": (1603466, "POINT72 ASSET MANAGEMENT"),
    "Jane Street": (1595888, "JANE STREET GROUP"),
    "Elliott": (1791786, "ELLIOTT INVESTMENT MANAGEMENT"),
    "Man Group": (1637460, "MAN GROUP"),
}
DOLLAR_RULE_DATE = "2023-01-03"  # filings on/after this date report value in whole dollars, before it in thousands
PAUSE = 0.15  # stays well under SEC's 10 requests per second


def sec_get(url, **kw):
    return http_get(url, sleep=PAUSE, ttl_hours=kw.pop("ttl_hours", 12), **kw)


def latest_filings(cik, expect, n=2):
    j = get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", ttl_hours=12, sleep=PAUSE)
    if expect.upper() not in j["name"].upper():
        raise RuntimeError(f"CIK {cik} is registered as '{j['name']}', expected '{expect}'")
    rec = j["filings"]["recent"]
    out, seen = [], set()
    for i, form in enumerate(rec["form"]):
        if form != "13F-HR" or rec["reportDate"][i] in seen:
            continue  # a second report for the same quarter is not "the quarter before"
        seen.add(rec["reportDate"][i])
        out.append(dict(acc=rec["accessionNumber"][i], filed=rec["filingDate"][i], period=rec["reportDate"][i], name=j["name"]))
        if len(out) == n:
            break
    return out


def holdings(cik, filing):
    acc = filing["acc"].replace("-", "")
    idx = get_json(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/index.json", ttl_hours=12, sleep=PAUSE)
    xmls = [i["name"] for i in idx["directory"]["item"] if i["name"].lower().endswith(".xml") and "primary_doc" not in i["name"].lower()]
    if not xmls:
        raise RuntimeError("no information table in " + filing["acc"])
    # the information table is the largest non-primary XML
    sizes = {i["name"]: int(i.get("size") or 0) for i in idx["directory"]["item"]}
    xmls.sort(key=lambda n: -sizes.get(n, 0))
    raw = sec_get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{xmls[0]}", binary=True)
    mult = 1 if filing["filed"] >= DOLLAR_RULE_DATE else 1000
    rows = []
    for _, el in etree.iterparse(io.BytesIO(raw), tag="{*}infoTable"):
        d = {}
        for c in el.iter():
            d[etree.QName(c).localname] = (c.text or "").strip()
        el.clear()
        if d.get("putCall"):
            continue  # options rows are not share holdings
        if d.get("sshPrnamtType", "SH") != "SH":
            continue  # principal amounts (bonds) skipped
        try:
            rows.append((d["cusip"], d["nameOfIssuer"], float(d["value"]) * mult, float(d["sshPrnamt"])))
        except (KeyError, ValueError):
            continue
    df = pd.DataFrame(rows, columns=["cusip", "name", "value", "shares"])
    return df.groupby("cusip", as_index=False).agg(name=("name", "first"), value=("value", "sum"), shares=("shares", "sum"))


SPLITS = [1.5, 2, 2.5, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30, 40, 50]
MIN_SPLIT = math.log(1.2)  # smaller ones are stock dividends: the price cannot confirm them
FIT = math.log(1.6)        # price move allowed on top of a split or an identifier change
GENERIC = {"INC", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LT", "LIMITED", "PLC", "HLDGS", "HLDG", "HOLDINGS", "HOLDING", "GROUP",
           "GRP", "THE", "NEW", "DEL", "COM", "SA", "NV", "AG", "LP", "LLC", "CL", "A", "B", "S", "N", "V"}
ABBREV = {"INDL": "INDUSTRIAL", "INDS": "INDUSTRIES", "PPTYS": "PROPERTIES", "TR": "TRUST", "TECHNOLOGIES": "TECH", "TECHNOLOGY": "TECH",
          "PHARMACEUTICALS": "PHARMA", "PHARMACEUTICAL": "PHARMA", "FINL": "FINANCIAL", "INTL": "INTERNATIONAL", "SVCS": "SERVICES",
          "COMMUNICATIONS": "COMM", "SYS": "SYSTEMS", "LABS": "LABORATORIES", "MTRS": "MOTORS", "RES": "RESOURCES"}


def name_key(name):
    """Company name without punctuation and legal words: 'WILLIS LEASE FIN CORP' gives 'WILLIS LEASE FIN'."""
    words = re.sub(r"[^A-Z0-9 ]", " ", str(name).upper().replace("'", "")).split()
    return " ".join(ABBREV.get(w, w) for w in words if w not in GENERIC)


def same_company(a, b):
    """Equal apart from spaces (EXXON MOBIL, EXXONMOBIL), or the same words with some cut short (LEASE FIN, LEASE FINANCE).

    Every word has to have a partner: SOUTHERN is not SOUTHERN STATES BANCSHARES.
    """
    if not a or not b:
        return False
    if a.replace(" ", "") == b.replace(" ", ""):
        return True
    x, y = a.split(), b.split()
    return len(x) == len(y) and x[0] == y[0] and all(len(min(u, v, key=len)) >= 3 and (u.startswith(v) or v.startswith(u)) for u, v in zip(x, y))


def split_calendar(start, end):
    """[(name key, shares after / shares before)] of US-listed splits after `start` up to `end`, from Yahoo. None if it cannot be read."""
    try:
        import yfinance as yf
        cal, out = yf.Calendars(session=yf_session()), []
        for page in range(60):
            df = cal.get_splits_calendar(start=start, end=end, limit=100, offset=100 * page)
            if df is None or df.empty:
                break
            df = df.reset_index()
            for _, r in df.iterrows():
                row = {str(k).lower(): v for k, v in r.items()}
                sym = str(row.get("symbol") or row.get("ticker") or "")
                old, new = float(row["old share worth"]), float(row["share worth"])
                if "." not in sym and old > 0 and new > 0 and abs(math.log(new / old)) > MIN_SPLIT:
                    out.append((name_key(row.get("company") or row.get("company name") or ""), new / old))
            if len(df) < 100:
                break
        return out
    except Exception as e:
        print(f"  split calendar not available ({e.__class__.__name__}: {str(e)[:80]})")
        return None


def corporate_actions(pairs, calendar):
    """Splits and identifier changes between two quarters, from all funds together.

    pairs: {fund: (holdings now, holdings before)}. Returns (factor, moved, unclear): factor[cusip] = shares now per share
    before; moved[old cusip] = new cusip; unclear = names whose identifier changed at a price that does not compare.

    A split counts only with evidence: it is in the calendar, or a fund holds exactly the multiple; and the price must fit.
    Share counts and prices alone cannot tell a 2-for-1 split from a stock that fell by a third while funds bought it.
    """
    m = pd.concat([c.merge(p, on="cusip", how="outer", suffixes=("", "_p")) for c, p in pairs.values()], ignore_index=True)
    m["name"] = m["name"].fillna(m["name_p"])
    m = m.fillna({"shares": 0.0, "shares_p": 0.0, "value": 0.0, "value_p": 0.0})
    g = m.groupby("cusip").agg(name=("name", "first"), now=("shares", lambda x: int((x > 0).sum())), before=("shares_p", lambda x: int((x > 0).sum())))
    px_now = (m.value / m.shares.where(m.shares > 0)).groupby(m.cusip).median()
    px_before = (m.value_p / m.shares_p.where(m.shares_p > 0)).groupby(m.cusip).median()
    g["key"] = g["name"].map(name_key)
    g["joined"] = g["key"].str.replace(" ", "")

    def listed(key, px):
        hits = [f for k, f in calendar or [] if same_company(k, key) and abs(math.log(px * f)) < FIT]
        return min(hits, key=lambda f: abs(math.log(px * f))) if hits else None

    factor, moved, unclear = {}, {}, []
    both = m[(m.shares >= 100) & (m.shares_p >= 100)]
    exact = {}
    for n in SPLITS:
        for f in (float(n), 1.0 / n):
            for c in both.cusip[(both.shares - both.shares_p * f).abs() < 1]:
                exact.setdefault(c, []).append(f)
    for c, px in (px_now / px_before).dropna().items():
        if px <= 0:
            continue
        f = listed(g.key[c], px)
        if f is None:
            # 1.3: without a calendar entry the price has to fit more closely
            hits = [x for x in exact.get(c, []) if abs(math.log(px * x)) < math.log(1.3) and abs(math.log(x)) > math.log(1.45)]
            f = hits[0] if hits and abs(math.log(px)) > math.log(1.3) else None
        if f:
            factor[c] = f
    # an identifier that every fund dropped, and one with the same name that every fund started with
    gone, new = g[(g.now == 0) & (g.before > 0)], g[(g.before == 0) & (g.now > 0)]
    g1, n1 = gone.groupby("joined").filter(lambda x: len(x) == 1), new.groupby("joined").filter(lambda x: len(x) == 1)
    new_by_key = {k: c for c, k in n1.joined.items() if len(k) >= 4}
    for c, k in g1.joined.items():
        d = new_by_key.get(k)
        if d is None or min(g.before[c], g.now[d]) < min(2, len(pairs)):
            continue
        px = px_now[d] / px_before[c]
        f = listed(g.key[d], px)
        if f is None and abs(math.log(px)) >= FIT:
            unclear.append(g["name"][d])
            continue
        moved[c] = d
        if f:
            factor[d] = f
    return factor, moved, unclear


def compare(cur, prev, factor=None, moved=None):
    if moved:
        prev = prev.assign(cusip=prev["cusip"].replace(moved)).groupby("cusip", as_index=False).agg(
            name=("name", "first"), value=("value", "sum"), shares=("shares", "sum"))
    m = cur.merge(prev, on="cusip", how="outer", suffixes=("", "_p"))
    m["name"] = m["name"].fillna(m["name_p"])
    for c in ("value", "shares", "value_p", "shares_p"):
        m[c] = m[c].fillna(0.0)
    # filings are not split adjusted: without this a 10-for-1 split reads as a 900% purchase
    m["split"] = m["cusip"].map(factor or {}).fillna(1.0)
    m["shares_p"] = m["shares_p"] * m["split"]
    px = m["value"] / m["shares"].where(m["shares"] > 0)
    px = px.fillna(m["value_p"] / m["shares_p"].where(m["shares_p"] > 0))
    m["trade"] = (m["shares"] - m["shares_p"]) * px.fillna(0)  # estimated dollars bought (+) or sold (-)
    m["chg_pct"] = (m["shares"] / m["shares_p"].where(m["shares_p"] > 0) - 1) * 100
    m["kind"] = "hold"
    m.loc[(m.shares_p == 0) & (m.shares > 0), "kind"] = "NEW"
    m.loc[(m.shares == 0) & (m.shares_p > 0), "kind"] = "EXIT"
    return m


def show_fund(label, f_cur, f_prev, m, top):
    head(f"{label}: {f_cur['period']} vs {f_prev['period']}  (filed {f_cur['filed']})")
    tot, totp = m["value"].sum(), m["value_p"].sum()
    print(f"Long stock positions {int((m.shares > 0).sum()):,}  value {money(tot)}  (prior quarter {money(totp)})")
    def block(title, d, cols):
        print(f"\n{title}")
        if d.empty:
            print("  none")
            return
        v = d[cols].copy()
        v["name"] = v["name"].str.slice(0, 28)
        for c in ("value", "trade", "value_p"):
            if c in v:
                v[c] = v[c].map(money)
        if "chg_pct" in v:
            v["chg_pct"] = v["chg_pct"].map(lambda x: "-" if x != x else f"{x:+.0f}%")
        v = v.rename(columns={"value": "value_now", "value_p": "value_prev", "trade": "est_traded", "chg_pct": "shares_chg"})
        print(table(v))
    block(f"Top {top} by value", m.sort_values("value", ascending=False).head(top), ["name", "value", "chg_pct"])
    block(f"New positions (top {top} by value)", m[m.kind == "NEW"].sort_values("value", ascending=False).head(top), ["name", "value"])
    adds = m[(m.kind == "hold") & (m.trade > 0)].sort_values("trade", ascending=False).head(top)
    block(f"Biggest adds (est. dollars bought)", adds, ["name", "trade", "chg_pct", "value"])
    cuts = m[(m.kind == "hold") & (m.trade < 0)].sort_values("trade").head(top)
    block(f"Biggest cuts (est. dollars sold)", cuts, ["name", "trade", "chg_pct", "value"])
    block(f"Full exits (top {top} by prior value)", m[m.kind == "EXIT"].sort_values("value_p", ascending=False).head(top), ["name", "value_p"])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--funds", default="all", help="comma list of fund labels (default all): " + ", ".join(FUNDS))
    ap.add_argument("--top", type=int, default=10, help="rows per table")
    ap.add_argument("--detail", default="", help="print full per-fund tables only for these funds (default: first 2 funds)")
    ap.add_argument("--verify-only", action="store_true", help="only check CIKs against EDGAR")
    a = ap.parse_args()
    require_sec_contact()
    labels = list(FUNDS) if a.funds == "all" else [x.strip() for x in a.funds.split(",")]
    bad = [x for x in labels if x not in FUNDS]
    if bad:
        sys.exit(f"unknown fund(s): {bad}")
    detail = [x.strip() for x in a.detail.split(",") if x.strip()] or labels[:2]

    head("CIK check against SEC EDGAR")
    plans = {}
    for lab in labels:
        cik, expect = FUNDS[lab]
        try:
            fl = latest_filings(cik, expect)
            plans[lab] = (cik, fl)
            print(f"  OK  {lab:<18} CIK {cik:<8} registered as {fl[0]['name']}  latest 13F-HR period {fl[0]['period']}")
        except Exception as e:
            print(f"  FAIL {lab:<17} CIK {cik}: {e}")
    if a.verify_only:
        return
    results, flat, loaded = {}, [], {}
    for lab, (cik, fl) in plans.items():
        if len(fl) < 2:
            print(f"{lab}: fewer than two 13F-HR filings, skipped")
            continue
        try:
            loaded[lab] = (holdings(cik, fl[0]), holdings(cik, fl[1]), fl)
        except Exception as e:
            print(f"{lab}: could not load holdings: {e}")
    if not loaded:
        sys.exit("no fund could be processed")
    latest = max(v[2][0]["period"] for v in loaded.values())
    before = max(v[2][1]["period"] for v in loaded.values() if v[2][0]["period"] == latest)
    current = {k: v[:2] for k, v in loaded.items() if (v[2][0]["period"], v[2][1]["period"]) == (latest, before)}
    calendar = split_calendar(before, latest)
    factor, moved, unclear = corporate_actions(current, calendar)
    for lab, (cur, prev, fl) in loaded.items():
        m = compare(cur, prev, factor, moved) if lab in current else compare(cur, prev)
        results[lab] = (fl[0], fl[1], m)
        m2 = m.copy()
        m2.insert(0, "fund", lab)
        m2.insert(1, "period", fl[0]["period"])
        flat.append(m2)
        if lab in detail:
            show_fund(lab, fl[0], fl[1], m, a.top)

    if not results:
        sys.exit("no fund could be processed")
    late = [k for k in results if k not in current]
    allm = pd.concat(flat)
    every = allm
    allm = allm[allm.fund.isin(list(current)) & ~allm["name"].isin(unclear)]
    head("Consensus: funds that moved the same way (latest quarter vs prior)")
    print(f"Quarter {latest}. Funds compared: " + ", ".join(k for k in results if k not in late))
    if late:
        print("Left out, other quarters: " + ", ".join(f"{k} ({results[k][0]['period']})" for k in late))
    names = allm.drop_duplicates("cusip").set_index("cusip")["name"]
    if factor:
        print("Adjusted for stock splits: " + ", ".join(f"{names.get(c, c)} (x{f:g})" for c, f in sorted(factor.items(), key=lambda x: str(names.get(x[0], x[0])))))
    if calendar is None:
        print("The split calendar could not be read: an unadjusted split may look like a purchase. Check big changes by hand.")
    if moved:
        print("Same company, new identifier, joined: " + ", ".join(sorted(str(names.get(d, d)) for d in moved.values())))
    if unclear:
        print("New identifier and a price that does not compare, left out of the tables below: " + ", ".join(sorted(unclear)))
    for title, mask, order in (
        ("Most funds ADDED (new position or more shares, over $1M est.)", allm.trade > 1e6, False),
        ("Most funds CUT or EXITED (over $1M est.)", allm.trade < -1e6, True),
    ):
        g = allm[mask].groupby("cusip").agg(name=("name", "first"), funds=("fund", "nunique"), traded=("trade", "sum"), who=("fund", lambda s: ", ".join(sorted(s)[:4])))
        g = g.sort_values(["funds", "traded"], ascending=[False, order]).head(a.top + 5)
        g["name"] = g["name"].str.slice(0, 28)
        g["traded"] = g["traded"].map(money)
        g = g.reset_index(drop=True).rename(columns={"traded": "est_traded", "who": "first_funds"})
        print(f"\n{title}")
        print(table(g))
    out = every[every.kind.isin(["NEW", "EXIT"]) | (every.trade.abs() > 0)].sort_values(["fund", "trade"], ascending=[True, False])
    write_out("sec-13f-tracker", df=out[["fund", "period", "cusip", "name", "kind", "shares", "shares_p", "value", "value_p", "trade", "chg_pct", "split"]])


if __name__ == "__main__":
    t = time.time()
    main()
    print(f"done in {time.time() - t:.0f}s")
