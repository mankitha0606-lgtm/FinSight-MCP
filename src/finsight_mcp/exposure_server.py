"""MCP server: risks the portfolio shares that are hard to see stock by stock."""
import csv
from datetime import date
from itertools import combinations

import pandas as pd
from fastmcp import FastMCP

import storage
from analytics_server import daily_returns
from fundamentals import fetch_profile, now_text
from market_server import fetch_prices
from portfolio_server import load_all

mcp = FastMCP("exposure")
FACTORS = {  # name: (Yahoo symbol, "pct" change or "points" change, what the beta means)
    "Nifty 50 market": ("^NSEI", "pct", "% move per 1% market move"),
    "US dollar in rupees": ("INR=X", "pct", "% move per 1% rise in USD/INR (weaker rupee)"),
    "Brent crude oil": ("BZ=F", "pct", "% move per 1% rise in oil"),
    "US 10-year yield": ("^TNX", "points", "% move per 1 point rise in the US 10-year yield"),
}
STOCK_LIMIT, SECTOR_LIMIT, CORRELATION_LIMIT = 30.0, 40.0, 0.6
USER_CATEGORIES = {"geography", "currency", "commodity"}


def concentration(weights: dict, labels: dict) -> list:
    totals = {}
    for ticker, weight in weights.items():
        totals[labels[ticker]] = totals.get(labels[ticker], 0) + weight * 100
    return [{"name": n, "weight_pct": round(v, 2)} for n, v in sorted(totals.items(), key=lambda x: -x[1])]


def effective_holdings(weights: dict) -> float:
    """1 / sum of squared weights: how many equal-sized holdings this behaves like."""
    return round(1 / sum(w * w for w in weights.values()), 2)


def weekly_changes(prices: dict, kind: str = "pct") -> pd.Series:
    """Week-to-week change, completed weeks only. Weeks absorb time-zone differences."""
    series = pd.Series(prices, dtype=float)
    series.index = pd.to_datetime(series.index)
    weekly = series.sort_index().resample("W-FRI").last().dropna()
    weekly = weekly[weekly.index < pd.Timestamp(date.today())]
    return (weekly.diff() if kind == "points" else weekly.pct_change()).dropna()


def sensitivity(stock: pd.Series, factor: pd.Series, kind: str) -> dict:
    table = pd.concat([stock, factor], axis=1, join="inner").dropna()
    n = len(table)
    if n < 30 or table.iloc[:, 1].var() == 0:
        return {"beta": None, "correlation": None, "weeks": n, "clear": False}
    s, f = table.iloc[:, 0], table.iloc[:, 1]
    r = float(s.corr(f))
    t = abs(r) * ((n - 2) / max(1 - r * r, 1e-12)) ** 0.5
    beta = float(s.cov(f) / f.var())
    if kind == "points":
        beta *= 100  # stock change is a fraction; express it in percent per 1 point
    return {"beta": round(beta, 3), "correlation": round(r, 2), "weeks": n, "clear": bool(t >= 2)}


def shared_dependencies(rows: list) -> list:
    """Factors with a clear link, in the same direction, to two or more holdings."""
    found = []
    for factor in FACTORS:
        for sign, word in ((1, "positively"), (-1, "negatively")):
            names = [r["ticker"] for r in rows
                     if r["factor"] == factor and r["clear"] and r["beta"] * sign > 0]
            if len(names) >= 2:
                found.append({"factor": factor, "direction": word, "tickers": names})
    return found


def user_exposures(weights: dict) -> dict:
    """Revenue exposure the user has copied from company reports, each row with its source."""
    path = storage.DATA_DIR / "exposures.csv"
    totals, sources, covered, rejected = {}, [], {}, 0
    if path.exists():
        with path.open(newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                ticker = (row.get("ticker") or "").strip().upper()
                category = (row.get("category") or "").strip().lower()
                name, source = (row.get("name") or "").strip(), (row.get("source") or "").strip()
                try:
                    share = float(row.get("revenue_share_pct") or "")
                except ValueError:
                    share = -1.0
                if ticker not in weights or category not in USER_CATEGORIES or not name \
                        or not source or not 0 <= share <= 100:
                    rejected += 1
                    continue
                key = (category, name)
                totals[key] = totals.get(key, 0) + weights[ticker] * share
                covered.setdefault(category, set()).add(ticker)
                sources.append({"ticker": ticker, "category": category, "name": name,
                                "revenue_share_pct": share, "source": source})
    return {
        "exposures": [{"category": c, "name": n, "portfolio_share_pct": round(v, 2)}
                      for (c, n), v in sorted(totals.items(), key=lambda x: -x[1])],
        "portfolio_covered_pct": {c: round(sum(weights[t] for t in ts) * 100, 2) for c, ts in covered.items()},
        "rows_rejected": rejected, "sources": sources,
        "file": "src/finsight_mcp/data/exposures.csv",
    }


@mcp.tool
def save_revenue_exposure(ticker: str, category: str, name: str,
                          revenue_share_pct: float, source: str) -> dict:
    """Save a revenue exposure taken from a company report. category is geography, currency
    or commodity. source must say where the figure came from, e.g. 'Annual report p. 214'."""
    ticker, category = ticker.strip().upper(), category.strip().lower()
    name, source = name.strip()[:80], source.strip()[:200]
    if category not in USER_CATEGORIES or not name or not source or not 0 <= revenue_share_pct <= 100:
        raise ValueError("Need a category, a name, a share from 0 to 100 and a source")
    path = storage.folder() / "exposures.csv"
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new:
            writer.writerow(["ticker", "category", "name", "revenue_share_pct", "source"])
        writer.writerow([ticker, category, name, revenue_share_pct, source])
    return {"saved": True}


@mcp.tool
def analyze_exposure() -> dict:
    """Sector, country, currency, factor sensitivity and correlation exposure of the user's portfolio."""
    weights, prices = load_all("2y")
    profiles, problems = {}, []
    for ticker in weights:
        try:
            profiles[ticker] = fetch_profile(ticker)
        except Exception as exc:
            problems.append(f"{ticker}: company profile unavailable ({exc})")
            profiles[ticker] = {}
    label = lambda field: {t: profiles[t].get(field) or "Unknown" for t in weights}
    sectors = concentration(weights, label("sector"))
    currencies = concentration(weights, label("currency"))

    daily = pd.DataFrame({t: daily_returns(p) for t, p in prices.items()}).dropna()
    daily = daily.tail(252)
    matrix = daily.corr().round(2)
    pairs = [{"pair": [a, b], "correlation": float(matrix.at[a, b])} for a, b in combinations(weights, 2)]

    stock_weekly = {t: weekly_changes(p) for t, p in prices.items()}
    table = pd.DataFrame(stock_weekly).dropna()
    stock_weekly["PORTFOLIO"] = (table * pd.Series(weights)).sum(axis=1)
    rows = []
    for factor, (symbol, kind, meaning) in FACTORS.items():
        try:
            changes = weekly_changes(fetch_prices(symbol, "2y"), kind)
        except ValueError as exc:
            problems.append(f"{factor}: {exc}")
            continue
        for ticker, series in stock_weekly.items():
            rows.append({"ticker": ticker, "factor": factor, "beta_meaning": meaning,
                         **sensitivity(series, changes, kind)})

    holdings_rows = [r for r in rows if r["ticker"] != "PORTFOLIO"]
    shared = shared_dependencies(holdings_rows)
    alerts = []
    for ticker, weight in weights.items():
        if weight * 100 > STOCK_LIMIT:
            alerts.append(f"{ticker} is {weight * 100:.1f}% of the portfolio (limit used: {STOCK_LIMIT:g}%).")
    for s in sectors:
        if s["weight_pct"] > SECTOR_LIMIT:
            alerts.append(f"{s['name']} is {s['weight_pct']}% of the portfolio (limit used: {SECTOR_LIMIT:g}%).")
    for p in pairs:
        if p["correlation"] >= CORRELATION_LIMIT:
            alerts.append(f"{p['pair'][0]} and {p['pair'][1]} have moved together "
                          f"(correlation {p['correlation']}).")
    for s in shared:
        alerts.append(f"{', '.join(s['tickers'])} have all been {s['direction']} linked to {s['factor']}.")
    if len(currencies) > 1:
        problems.append("Holdings trade in different currencies and weights are not currency-converted.")

    return {
        "weights_pct": {t: round(w * 100, 2) for t, w in weights.items()},
        "effective_number_of_holdings": effective_holdings(weights),
        "sector": sectors,
        "industry": concentration(weights, label("industry")),
        "listing_country": concentration(weights, label("country")),
        "trading_currency": currencies,
        "statement_currency": concentration(weights, label("financialCurrency")),
        "reported_revenue_exposure": user_exposures(weights),
        "correlation_matrix": matrix.to_dict(),
        "correlation_days": len(daily),
        "factor_sensitivity": rows,
        "shared_dependencies": shared,
        "alerts": alerts,
        "problems": problems,
        "calculated_at": now_text(),
        "summary_text": (f"{len(weights)} holdings behave like {effective_holdings(weights)} equal-sized ones. "
                         f"Largest sector: {sectors[0]['name']} at {sectors[0]['weight_pct']}%. "
                         f"{len(alerts)} alert(s)."),
        "meaning": "Sensitivities are weekly co-movement over about 2 years, one factor at a time. "
                   "'clear' means the link is unlikely to be pure noise (t-statistic of 2 or more). "
                   "This is correlation, not proof of cause. Country and currency of listing are not "
                   "where revenue is earned. Source: Yahoo Finance (unofficial).",
    }


if __name__ == "__main__":
    mcp.run()
