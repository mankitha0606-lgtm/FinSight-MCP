"""MCP server: how far can the data be trusted? Every status is decided by code."""
from datetime import date, datetime, timezone

import numpy as np
from fastmcp import FastMCP

from fundamentals import fetch_history, fetch_profile, fetch_quarters, now_text, number
from portfolio_server import load_holdings

mcp = FastMCP("reliability")
SEVERITY = {"green": 0, "unknown": 1, "yellow": 2, "red": 3}
SOURCE_NOTE = ("All figures come from Yahoo Finance through the unofficial yfinance library. "
               "It is not an exchange or company source, and no independent second source is configured.")


def check(name: str, status: str, detail: str) -> dict:
    return {"name": name, "status": status, "detail": detail}


def overall(checks: list) -> str:
    return max((c["status"] for c in checks), key=SEVERITY.get, default="unknown")


def price_checks(history: list, today: date) -> list:
    """history is [[date, close or None], ...], oldest first."""
    days = [d for d, price in history if price is not None]
    if not days:
        return [check("Price data", "red", "No usable closing prices.")]
    last = date.fromisoformat(days[-1])
    age = int(np.busday_count(last, today))
    freshness = "green" if age <= 1 else "yellow" if age <= 3 else "red"
    missing = len(history) - len(days)
    gaps = [(a, b) for a, b in zip(days, days[1:])
            if (date.fromisoformat(b) - date.fromisoformat(a)).days > 7]
    repeated = len(history) - len({d for d, _ in history})
    future = sum(1 for d in days if date.fromisoformat(d) > today)
    years = (last - date.fromisoformat(days[0])).days / 365.25
    return [
        check("Price freshness", freshness,
              f"Last close is dated {days[-1]}, {age} weekday(s) before today. "
              "Exchange holidays are not known to this check."),
        check("Missing prices", "green" if missing == 0 else "yellow" if missing / len(history) <= 0.02 else "red",
              f"{missing} of {len(history)} rows have no closing price."),
        check("Gaps in history", "green" if not gaps else "yellow",
              "No gap longer than 7 calendar days." if not gaps
              else f"{len(gaps)} gap(s) longer than 7 days, latest {gaps[-1][0]} to {gaps[-1][1]}."),
        check("Timestamps", "red" if future or repeated else "green",
              f"{future} future-dated and {repeated} duplicated date(s)."),
        check("Historical coverage", "green" if years >= 3 else "yellow" if years >= 1 else "red",
              f"{years:.1f} years of daily prices, from {days[0]} (up to 5 requested)."),
    ]


def fundamental_checks(profile: dict, quarters: list, today: date) -> list:
    checks = []
    fields = ["trailingPE", "trailingEps", "returnOnEquity", "debtToEquity", "totalRevenue"]
    missing = [f for f in fields if number(profile.get(f)) is None]
    checks.append(check("Company ratios", "green" if not missing else "yellow" if len(missing) <= 2 else "red",
                        "All core ratios present." if not missing else f"Missing: {', '.join(missing)}."))

    quoted, reported = profile.get("currency"), profile.get("financialCurrency")
    if not quoted or not reported:
        checks.append(check("Currency consistency", "unknown", "Yahoo does not state both currencies."))
    elif quoted != reported:
        checks.append(check("Currency consistency", "yellow",
                            f"Price is in {quoted} but statements are in {reported}. "
                            "Do not mix price and statement amounts without converting."))
    else:
        checks.append(check("Currency consistency", "green", f"Price and statements are both in {quoted}."))

    if not quarters:
        checks.append(check("Quarterly statements", "red", "No quarterly income statement available."))
        return checks
    latest = date.fromisoformat(quarters[0]["period_end"])
    age = (today - latest).days
    checks.append(check("Statement freshness", "green" if age <= 135 else "yellow" if age <= 200 else "red",
                        f"Latest quarter ended {latest}, {age} days ago."))
    usable = sum(1 for q in quarters if q["revenue"] is not None)
    checks.append(check("Statement coverage", "green" if usable >= 5 else "yellow" if usable >= 2 else "red",
                        f"{usable} quarter(s) with revenue. 5 are needed for a year-on-year comparison."))
    holes = sum(1 for q in quarters[:5] for k in ("revenue", "operating_income", "net_income") if q[k] is None)
    checks.append(check("Missing statement figures", "green" if holes == 0 else "yellow",
                        f"{holes} missing figure(s) in the latest 5 quarters."))
    return checks


def agreement(name: str, stated, derived, basis: str) -> dict:
    if stated is None or derived is None or stated == 0:
        return check(name, "unknown", f"Cannot compare: {basis}.")
    gap = abs(derived - stated) / abs(stated) * 100
    status = "green" if gap <= 2 else "yellow" if gap <= 10 else "red"
    return check(name, status, f"Stated {stated:,.2f}, derived {derived:,.2f} ({gap:.1f}% apart). Basis: {basis}.")


def agreement_checks(profile: dict, quarters: list) -> list:
    """Do separately supplied figures agree with each other?"""
    price, eps = number(profile.get("currentPrice")), number(profile.get("trailingEps"))
    last_four = [q["revenue"] for q in quarters[:4]]
    total = sum(last_four) if len(last_four) == 4 and None not in last_four else None
    return [
        agreement("P/E consistency", number(profile.get("trailingPE")),
                  price / eps if price and eps else None, "price divided by trailing EPS"),
        agreement("Revenue consistency", number(profile.get("totalRevenue")), total,
                  "sum of the last four quarters"),
    ]


def assess(ticker: str) -> dict:
    today = datetime.now(timezone.utc).date()
    checks, sources = [], []
    loaders = [("price history", lambda: fetch_history(ticker, "5y")),
               ("company profile", lambda: fetch_profile(ticker)),
               ("quarterly statements", lambda: fetch_quarters(ticker))]
    data = {}
    for label, load in loaders:
        try:
            data[label] = load()
            sources.append({"data": label, "provider": "Yahoo Finance (yfinance)", "status": "received"})
        except Exception as exc:  # one failed feed must not hide the others
            checks.append(check(label.capitalize(), "red", f"Could not be fetched: {exc}"))
            sources.append({"data": label, "provider": "Yahoo Finance (yfinance)", "status": "failed"})
    if "price history" in data:
        checks += price_checks(data["price history"], today)
    if "company profile" in data:
        quarters = data.get("quarterly statements", [])
        checks += fundamental_checks(data["company profile"], quarters, today)
        checks += agreement_checks(data["company profile"], quarters)
    status = overall(checks)
    warnings = [f"{c['name']}: {c['detail']}" for c in checks if c["status"] != "green"]
    counts = {s: sum(c["status"] == s for c in checks) for s in SEVERITY}
    return {
        "ticker": ticker, "overall_status": status, "counts": counts,
        "sufficient_evidence": status != "red", "checks": checks, "warnings": warnings,
        "sources": sources, "source_note": SOURCE_NOTE, "checked_at": now_text(),
        "summary_text": (f"{ticker}: {counts['green']} check(s) passed, {counts['yellow']} warning(s), "
                         f"{counts['red']} failure(s), {counts['unknown']} could not be judged."),
    }


@mcp.tool
def check_data_quality(ticker: str) -> dict:
    """Freshness, missing values, currency, coverage and agreement checks for one stock's data."""
    return assess(ticker.strip().upper())


@mcp.tool
def check_portfolio_data_quality() -> dict:
    """Run the data quality checks for every stock in the user's portfolio."""
    return {"holdings": [assess(ticker) for ticker in load_holdings()]}


if __name__ == "__main__":
    mcp.run()
