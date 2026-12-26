"""MCP server: if one company or sector index is in trouble, what else might be hit?

Two kinds of link are kept apart. Statistical links are past co-movement. Documented links are
relationships the user has recorded with a source, such as a customer named in an annual report.
"""
import pandas as pd
from fastmcp import FastMCP

import storage
from exposure_server import FACTORS, sensitivity, weekly_changes
from fundamentals import fetch_profile, now_text
from market_server import fetch_prices
from portfolio_server import load_all

mcp = FastMCP("contagion")
FILE = "links.json"
KINDS = ["supplier or customer", "lender or borrower", "owner or subsidiary", "other"]
MINIMUM_WEEKS = 40


@mcp.tool
def record_link(from_company: str, to_ticker: str, kind: str, description: str, source: str) -> dict:
    """Save a documented dependency: trouble at from_company could reach the holding to_ticker."""
    from_company, to_ticker = from_company.strip().upper(), to_ticker.strip().upper()
    if kind not in KINDS:
        raise ValueError(f"kind must be one of: {', '.join(KINDS)}")
    if not from_company or not to_ticker or from_company == to_ticker or not source.strip():
        raise ValueError("Need two different companies and a source")
    items = storage.read(FILE, [])
    items.append({"from": from_company[:40], "to": to_ticker[:40], "kind": kind,
                  "description": description.strip()[:300], "source": source.strip()[:200],
                  "recorded_at": now_text()})
    storage.write(FILE, items)
    return {"saved": True}


def statistics(source: pd.Series, holding: pd.Series, market: pd.Series, shock_pct: float) -> dict:
    table = pd.concat([source.rename("s"), holding.rename("h"), market.rename("m")],
                      axis=1, join="inner").dropna()
    if len(table) < MINIMUM_WEEKS or table["s"].var() == 0 or table["h"].var() == 0:
        return {"correlation": None, "correlation_without_market": None, "estimated_move_pct": None,
                "move_in_worst_weeks_pct": None, "weeks": len(table), "clear": False}
    link = sensitivity(table["h"], table["s"], "pct")
    # What is left after removing each one's market-driven part.
    left = [table[c] - table[c].cov(table["m"]) / table["m"].var() * table["m"] for c in ("s", "h")]
    worst = table[table["s"] <= table["s"].quantile(0.10)]
    return {"correlation": link["correlation"],
            "correlation_without_market": round(float(left[0].corr(left[1])), 2),
            "estimated_move_pct": round(link["beta"] * shock_pct, 2),
            "move_in_worst_weeks_pct": round(float(worst["h"].mean()) * 100, 2),
            "weeks": len(table), "clear": link["clear"]}


@mcp.tool
def analyze_contagion(source: str, shock_pct: float = -10) -> dict:
    """How a fall in one company or index (e.g. INFY.NS or ^CNXIT) has related to each holding."""
    source = source.strip().upper()
    if not -60 <= shock_pct < 0:
        raise ValueError("shock_pct must be a fall between -60 and 0")
    weights, prices = load_all("2y")
    stocks = {t: weekly_changes(p) for t, p in prices.items()}
    origin = stocks.get(source)
    if origin is None:
        origin = weekly_changes(fetch_prices(source, "2y"))
    market = weekly_changes(fetch_prices("^NSEI", "2y"))
    links = [link for link in storage.read(FILE, []) if link["to"] in weights]
    problems, factor_changes = [], {}
    for name, (symbol, kind, _) in FACTORS.items():
        if symbol == "^NSEI":
            continue
        try:
            factor_changes[name] = (weekly_changes(fetch_prices(symbol, "2y"), kind), kind)
        except ValueError as exc:
            problems.append(f"{name}: {exc}")

    holdings = []
    for ticker, series in stocks.items():
        try:
            profile = fetch_profile(ticker)
        except Exception as exc:
            problems.append(f"{ticker}: company profile unavailable ({exc})")
            profile = {}
        factors = []
        for name, (changes, kind) in factor_changes.items():
            found = sensitivity(series, changes, kind)
            if found["clear"]:
                factors.append({"factor": name, "direction": "with" if found["beta"] > 0 else "against"})
        stats = {} if ticker == source else statistics(origin, series, market, shock_pct)
        holdings.append({"ticker": ticker, "weight_pct": round(weights[ticker] * 100, 2),
                         "sector": profile.get("sector") or "Unknown",
                         "debt_to_equity_pct": profile.get("debtToEquity"), "shared_factors": factors,
                         "documented_links": [link for link in links if link["to"] == ticker
                                              and link["from"] == source],
                         **stats})

    total, missing = 0.0, []
    for row in holdings:
        move = shock_pct if row["ticker"] == source else row["estimated_move_pct"] if row["clear"] else 0
        if row["ticker"] != source and row["estimated_move_pct"] is None:
            missing.append(row["ticker"])
        total += weights[row["ticker"]] * (move or 0)
    if missing:
        problems.append(f"Not enough history for {', '.join(missing)}; they are left out of the total.")
    documented = sum(bool(r["documented_links"]) for r in holdings)
    return {"source": source, "shock_pct": shock_pct, "holdings": holdings,
            "portfolio_move_pct": round(total, 2), "all_documented_links": links,
            "problems": problems, "calculated_at": now_text(),
            "summary_text": f"If {source} falls {abs(shock_pct):g}%, past co-movement suggests about "
                            f"{total:+.2f}% for the portfolio. {documented} holding(s) have a documented link.",
            "meaning": "Co-movement is correlation, not causation: both may react to a third thing. "
                       "'Without market' removes the Nifty 50's share of each move. The total counts only "
                       "clear statistical links, and documented links are not given a number. Supply-chain "
                       "and credit data are not available from Yahoo. Source: Yahoo Finance (unofficial)."}


if __name__ == "__main__":
    mcp.run()
