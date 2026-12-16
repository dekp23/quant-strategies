"""Futures contracts used by the tools: size, Yahoo symbols, listed months and the matching ETF.

Sizes and months as listed by CME Group, ICE and broker specification pages in December 2026. Check the exchange page
before relying on one: exchanges change them. `unit` turns the quoted price into dollars (grains are quoted in cents).
"""
from collections import namedtuple

Contract = namedtuple("Contract", "root name group suffix months mult unit micro micro_mult etf")
M = "FGHJKMNQUVXZ"
MONTHS = {c: i + 1 for i, c in enumerate(M)}
_C = [
    # root, name, group, Yahoo suffix, months, size, dollars per quoted unit, micro root, micro size, ETF
    ("ES", "S&P 500", "equity", "CME", "HMUZ", 50, 1, "MES", 5, "SPY"),
    ("NQ", "Nasdaq-100", "equity", "CME", "HMUZ", 20, 1, "MNQ", 2, "QQQ"),
    ("RTY", "Russell 2000", "equity", "CME", "HMUZ", 50, 1, "M2K", 5, "IWM"),
    ("CL", "WTI crude oil", "energy", "NYM", M, 1000, 1, "MCL", 100, "USO"),
    ("NG", "Natural gas", "energy", "NYM", M, 10000, 1, "MNG", 1000, "UNG"),
    ("RB", "Gasoline", "energy", "NYM", M, 42000, 1, None, None, "UGA"),
    ("HO", "Heating oil", "energy", "NYM", M, 42000, 1, None, None, None),
    ("GC", "Gold", "metals", "CMX", "GJMQVZ", 100, 1, "MGC", 10, "GLD"),
    ("SI", "Silver", "metals", "CMX", "FHKNUZ", 5000, 1, "SIL", 1000, "SLV"),
    ("HG", "Copper", "metals", "CMX", "HKNUZ", 25000, 1, "MHG", 2500, "CPER"),
    ("PL", "Platinum", "metals", "NYM", "FJNV", 50, 1, None, None, "PPLT"),
    ("ZC", "Corn", "grains", "CBT", "HKNUZ", 5000, 0.01, "MZC", 500, "CORN"),
    ("ZS", "Soybeans", "grains", "CBT", "FHKNQUX", 5000, 0.01, "MZS", 500, "SOYB"),
    ("ZW", "Wheat", "grains", "CBT", "HKNUZ", 5000, 0.01, "MZW", 500, "WEAT"),
    ("KC", "Coffee", "softs", "NYB", "HKNUZ", 37500, 0.01, None, None, None),
    ("SB", "Sugar", "softs", "NYB", "HKNV", 112000, 0.01, None, None, "CANE"),
    ("CC", "Cocoa", "softs", "NYB", "HKNUZ", 10, 1, None, None, None),
    ("CT", "Cotton", "softs", "NYB", "HKNVZ", 50000, 0.01, None, None, None),
    ("ZN", "10-year Treasury", "rates", "CBT", "HMUZ", 1000, 1, None, None, "IEF"),
    ("ZB", "30-year Treasury", "rates", "CBT", "HMUZ", 1000, 1, None, None, "TLT"),
    ("6E", "Euro", "fx", "CME", "HMUZ", 125000, 1, "M6E", 12500, "FXE"),
    ("BTC", "Bitcoin", "crypto", "CME", M, 5, 1, "MBT", 0.1, "BTC-USD"),
    ("ETH", "Ether", "crypto", "CME", M, 50, 1, "MET", 0.1, "ETH-USD"),
]
CONTRACTS = {r[0]: Contract(*r) for r in _C}
MICRO = {c.micro: c for c in CONTRACTS.values() if c.micro}
BY_ETF = {c.etf: c for c in CONTRACTS.values() if c.etf}


def lookup(symbol):
    """(contract, dollars per 1.0 of quoted price, Yahoo symbol of the front month) for a full-size or micro root, else None."""
    s = symbol.upper()
    if s in CONTRACTS:
        c = CONTRACTS[s]
        return c, c.mult * c.unit, f"{c.root}=F"
    if s in MICRO:
        c = MICRO[s]
        return c, c.micro_mult * c.unit, f"{c.root}=F"        # a micro trades at the price of its big contract
    return None
