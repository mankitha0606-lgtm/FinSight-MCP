"""MCP server: did results beat what was expected?

Yahoo gives past EPS estimates, but only the *upcoming* revenue estimate. So that estimate is
saved while the quarter is unreported and compared once the result appears.
"""
import math
from datetime import date

import pandas as pd
import yfinance as yf
from fastmcp import FastMCP

import storage
from fundamentals import fetch_profile, fetch_quarters, now_text
from market_server import cache

mcp = FastMCP("earnings")
METRICS = {"revenue": "money", "net_profit": "money", "operating_margin_pct": "percent"}
MONEY_BAND_PCT, MARGIN_BAND_POINTS = 1.0, 0.5  # smaller differences count as "in line"
FILE = "expectations.json"


def finite(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


@cache.memoize(expire=21600)
def fetch_consensus(ticker: str) -> dict:
    stock = yf.Ticker(ticker)
    past = stock.earnings_history
    history = []
    if past is not None and not past.empty:
        for day, row in past.sort_index().iterrows():
            surprise = finite(row.get("surprisePercent"))
            history.append({"period_end": str(pd.Timestamp(day).date()),
                            "eps_estimate": finite(row.get("epsEstimate")),
                            "eps_actual": finite(row.get("epsActual")),
                            "surprise_pct": None if surprise is None else round(surprise * 100, 2)})
    upcoming = None
    revenue = stock.revenue_estimate
    if history and revenue is not None and not revenue.empty and "0q" in revenue.index:
        last = pd.Timestamp(history[-1]["period_end"])
        row = revenue.loc["0q"]
        upcoming = {"period_end": str((last + pd.offsets.MonthEnd(3)).date()),
                    "revenue": finite(row.get("avg")), "analysts": finite(row.get("numberOfAnalysts")),
                    "currency": row.get("currency") if isinstance(row.get("currency"), str) else None}
    return {"history": history, "upcoming": upcoming, "retrieved_at": now_text()}


def same_quarter(period_end: str, quarters: list):
    target = date.fromisoformat(period_end)
    return next((q for q in quarters
                 if abs((date.fromisoformat(q["period_end"]) - target).days) <= 7), None)


def compare(record: dict, quarters: list, statement_currency) -> dict:
    result = {**record, "actual": record.get("actual_value"), "difference": None}
    metric = record["metric"]
    if result["actual"] is None:
        quarter = same_quarter(record["period_end"], quarters)
        if quarter is None:
            return {**result, "status": "waiting", "explanation": "No reported result for this quarter yet."}
        if metric == "operating_margin_pct":
            if quarter["operating_income"] is not None and quarter["revenue"]:
                result["actual"] = round(quarter["operating_income"] / quarter["revenue"] * 100, 2)
        elif record["currency"] != statement_currency:
            return {**result, "status": "not_comparable",
                    "explanation": f"Expectation is in {record['currency']} but results are in "
                                   f"{statement_currency}. Enter the actual figure in "
                                   f"{record['currency']}, with its source, to compare."}
        else:
            result["actual"] = quarter["revenue" if metric == "revenue" else "net_income"]
    if result["actual"] is None:
        return {**result, "status": "not_comparable", "explanation": "The source has no actual figure."}
    expected = record["value"]
    if METRICS[metric] == "percent":
        gap, band, unit = result["actual"] - expected, MARGIN_BAND_POINTS, " points"
    else:
        if not expected:
            return {**result, "status": "not_comparable", "explanation": "Expected value is zero."}
        gap, band, unit = (result["actual"] - expected) / abs(expected) * 100, MONEY_BAND_PCT, "%"
    status = "positive" if gap > band else "negative" if gap < -band else "in_line"
    return {**result, "difference": round(gap, 2), "status": status,
            "explanation": f"Actual is {gap:+.2f}{unit} against the expectation."}


def save_record(records: list, record: dict) -> None:
    key = ("ticker", "period_end", "metric", "origin")
    records[:] = [r for r in records if any(r[k] != record[k] for k in key)]
    records.append(record)
    storage.write(FILE, records)


@mcp.tool
def track_earnings(ticker: str) -> dict:
    """Past EPS surprises, saved expectations against results, and guidance changes."""
    ticker = ticker.strip().upper()
    consensus = fetch_consensus(ticker)
    quarters, profile = fetch_quarters(ticker), fetch_profile(ticker)
    saved = storage.read(FILE, [])
    upcoming = consensus["upcoming"]
    # Only snapshot while unreported, so an expectation is never written after the fact.
    if upcoming and upcoming["revenue"] and not same_quarter(upcoming["period_end"], quarters):
        save_record(saved, {"ticker": ticker, "period_end": upcoming["period_end"], "metric": "revenue",
                            "value": upcoming["revenue"], "currency": upcoming["currency"],
                            "origin": "consensus", "recorded_at": consensus["retrieved_at"],
                            "source": f"Yahoo analyst average ({upcoming['analysts']:.0f} analysts)"
                                      if upcoming["analysts"] else "Yahoo analyst average"})
    comparisons = [compare(r, quarters, profile.get("financialCurrency"))
                   for r in saved if r["ticker"] == ticker]
    guidance = [g for g in storage.read("guidance.json", []) if g["ticker"] == ticker]
    reported = [h for h in consensus["history"] if h["surprise_pct"] is not None]
    beats = sum(h["surprise_pct"] > 0 for h in reported)
    return {"ticker": ticker, "eps_history": consensus["history"],
            "comparisons": sorted(comparisons, key=lambda c: c["period_end"], reverse=True),
            "guidance": guidance, "statement_currency": profile.get("financialCurrency"),
            "retrieved_at": consensus["retrieved_at"],
            "summary_text": f"{ticker}: EPS was above the estimate in {beats} of the last "
                            f"{len(reported)} quarters." if reported else f"{ticker}: no EPS estimates found.",
            "meaning": "Estimates are Yahoo's analyst averages (unofficial), not a licensed consensus "
                       "feed. EPS is Yahoo's normalised figure and can differ from reported EPS."}


@mcp.tool
def record_expectation(ticker: str, period_end: str, metric: str, value: float, currency: str,
                       source: str, actual_value: float | None = None) -> dict:
    """Save an expectation from a named source. metric: revenue, net_profit or operating_margin_pct.
    actual_value is optional, for when the reported currency differs from the expectation."""
    ticker, currency = ticker.strip().upper(), currency.strip().upper()
    date.fromisoformat(period_end)
    if metric not in METRICS:
        raise ValueError(f"metric must be one of: {', '.join(METRICS)}")
    if not math.isfinite(value) or (actual_value is not None and not math.isfinite(actual_value)):
        raise ValueError("Values must be numbers")
    if not ticker or not source.strip():
        raise ValueError("A ticker and a source are required")
    save_record(storage.read(FILE, []), {
        "ticker": ticker, "period_end": period_end, "metric": metric, "value": value,
        "currency": currency[:3], "origin": "you", "source": source.strip()[:200],
        "actual_value": actual_value, "recorded_at": now_text()})
    return {"saved": True}


@mcp.tool
def record_guidance(ticker: str, fiscal_period: str, low_pct: float, high_pct: float, source: str) -> dict:
    """Save management's growth guidance, e.g. fiscal_period 'FY27', low 4, high 7, with its source."""
    ticker, period = ticker.strip().upper(), fiscal_period.strip().upper()[:20]
    if not (math.isfinite(low_pct) and math.isfinite(high_pct) and low_pct <= high_pct):
        raise ValueError("low_pct must not be above high_pct")
    if not ticker or not period or not source.strip():
        raise ValueError("A ticker, fiscal period and source are required")
    items = storage.read("guidance.json", [])
    earlier = [g for g in items if g["ticker"] == ticker and g["fiscal_period"] == period]
    change = "first entry"
    if earlier:
        gap = (low_pct + high_pct) / 2 - (earlier[-1]["low_pct"] + earlier[-1]["high_pct"]) / 2
        change = "raised" if gap > 0 else "lowered" if gap < 0 else "unchanged"
    items.append({"ticker": ticker, "fiscal_period": period, "low_pct": low_pct, "high_pct": high_pct,
                  "source": source.strip()[:200], "change": change, "recorded_at": now_text()})
    storage.write("guidance.json", items)
    return {"saved": True, "change": change}


if __name__ == "__main__":
    mcp.run()
