"""MCP server: are the original reasons for an investment still true?

Theses are saved in data/theses.json. Status is decided by code from reported figures.
Nothing here places trades.
"""
import json
import math
import re
import uuid
from datetime import date

from fastmcp import FastMCP

import filings_server
import storage
from fundamentals import fetch_history, fetch_profile, fetch_quarters, now_text, number
from news_server import NAME_HINTS, fetch_headlines, mentions_company

mcp = FastMCP("thesis")
TOLERANCE = 0.5  # a smaller change than this (percentage points) is "holding"
STALE_AFTER_DAYS = 200  # same limit the reliability server marks as failed
OPERATORS = (">=", "<=")
MANUAL_STATUSES = ("strengthening", "holding", "weakening", "invalidated")
QUARTERLY = {"revenue_yoy_growth_pct", "net_income_yoy_growth_pct",
             "operating_margin_pct", "net_margin_pct"}
SNAPSHOT = {"return_on_equity_pct": ("returnOnEquity", 100), "debt_to_equity_pct": ("debtToEquity", 1)}
METRICS = sorted(QUARTERLY | set(SNAPSHOT) | {"price_change_since_start_pct", "manual"})


def year_before(quarter: dict, quarters: list):
    target = date.fromisoformat(quarter["period_end"])
    for other in quarters:
        if 350 <= (target - date.fromisoformat(other["period_end"])).days <= 380:
            return other
    return None


def quarterly_series(metric: str, quarters: list) -> list:
    """[(period_end, value or None), ...], newest first."""
    series = []
    for q in quarters:
        value = None
        if metric.endswith("yoy_growth_pct"):
            key = "revenue" if metric.startswith("revenue") else "net_income"
            old = year_before(q, quarters)
            if old and q[key] is not None and old[key] and old[key] > 0:
                value = (q[key] / old[key] - 1) * 100
        else:
            key = "operating_income" if metric.startswith("operating") else "net_income"
            if q[key] is not None and q["revenue"]:
                value = q[key] / q["revenue"] * 100
        series.append((q["period_end"], None if value is None else round(value, 2)))
    return series


def judge(value, previous, operator: str, threshold: float):
    """Return (status, sentence)."""
    if value is None:
        return "insufficient_data", "The source has no figure for this, so it cannot be judged."
    meets = value >= threshold if operator == ">=" else value <= threshold
    wanted = f"{'at least' if operator == '>=' else 'at most'} {threshold:g}"
    if not meets:
        return "invalidated", f"Latest value {value:g} fails the condition '{wanted}'."
    if previous is None:
        return "holding", f"Latest value {value:g} meets '{wanted}'. No earlier value to compare."
    change = round((value - previous) * (1 if operator == ">=" else -1), 2)
    moved = f"Latest value {value:g} meets '{wanted}'; earlier value was {previous:g}."
    if change > TOLERANCE:
        return "strengthening", moved
    if change < -TOLERANCE:
        return "weakening", moved
    return "holding", moved


def health(statuses: list) -> str:
    if not statuses or all(s == "insufficient_data" for s in statuses):
        return "unknown"
    if "invalidated" in statuses:
        return "red"
    if "weakening" in statuses or "insufficient_data" in statuses:
        return "yellow"
    return "green"


def price_change(ticker: str, since: str):
    days = [(d, p) for d, p in fetch_history(ticker, "5y") if p is not None and d < str(date.today())]
    before = [(d, p) for d, p in days if d <= since]
    if not before or days[-1][0] <= before[-1][0]:
        return None, None, None
    start, end = before[-1], days[-1]
    return round((end[1] / start[1] - 1) * 100, 2), start[0], end[0]


def filing_evidence(ticker: str, keywords: str) -> list:
    """Excerpts from a PDF whose file name names this company."""
    hints = NAME_HINTS.get(ticker, [ticker.split(".")[0].lower()])
    for path in filings_server.list_files():
        if not any(h.replace(" ", "") in path.name.lower().replace("_", "") for h in hints):
            continue
        name, pages = filings_server.load(path.name)
        hits = filings_server.rank(keywords, filings_server.make_chunks(pages), 2)
        return [{"filing": name, "pdf_page": c["page"], "excerpt": c["text"][:500]} for c, _ in hits]
    return []


def evaluate_assumption(item: dict, thesis: dict, quarters: list, profile: dict) -> dict:
    ticker, metric = thesis["ticker"], item["metric"]
    result = {"id": item["id"], "text": item["text"], "metric": metric,
              "operator": item["operator"], "threshold": item["threshold"],
              "value": None, "previous_value": None, "period": None, "series": []}
    if metric == "manual":
        review = item["reviews"][-1] if item["reviews"] else None
        result["status"] = review["status"] if review else "insufficient_data"
        result["explanation"] = (f"Your review of {review['reviewed_at'][:10]}: {review['note']} "
                                 f"(source: {review['source']})" if review
                                 else "Qualitative assumption waiting for your review and a source.")
    else:
        if metric in QUARTERLY:
            series = quarterly_series(metric, quarters)
            known = [(p, v) for p, v in series if v is not None]
            latest_missing = bool(series) and series[0][1] is None
            if known and not latest_missing:
                result["period"], result["value"] = known[0]
                result["previous_value"] = known[1][1] if len(known) > 1 else None
            result["series"] = [{"period": p, "value": v} for p, v in reversed(known)]
        elif metric in SNAPSHOT:
            field, scale = SNAPSHOT[metric]
            raw = number(profile.get(field))
            result["value"] = None if raw is None else round(raw * scale, 2)
            result["period"] = profile.get("retrieved_at", "")[:10]
            earlier = [a["value"] for snap in thesis["history"] for a in snap["assumptions"]
                       if a["id"] == item["id"] and a["value"] is not None
                       and a["period"] != result["period"]]
            result["previous_value"] = earlier[-1] if earlier else None
        else:
            result["value"], start, end = price_change(ticker, thesis["created_at"][:10])
            result["period"] = end
            if start:
                result["measured_from"] = start
        result["status"], result["explanation"] = judge(
            result["value"], result["previous_value"], item["operator"], item["threshold"])
        if metric in QUARTERLY and quarters:
            latest = quarters[0]["period_end"]
            if (date.today() - date.fromisoformat(latest)).days > STALE_AFTER_DAYS:
                result["value"], result["previous_value"] = None, None
                result["status"] = "insufficient_data"
                result["explanation"] = (f"The newest statement from the source ends {latest}, "
                                         "which is too old to judge this assumption.")
            elif metric.endswith("growth_pct") and profile.get("financialCurrency"):
                result["explanation"] += f" Growth is measured in {profile['financialCurrency']}."
    result["filing_evidence"] = filing_evidence(ticker, item["keywords"]) if item["keywords"] else []
    return result


def find(theses: list, thesis_id: str) -> dict:
    for thesis in theses:
        if thesis["id"] == thesis_id:
            return thesis
    raise ValueError(f"No thesis with id {thesis_id}")


def clean_assumption(raw: dict) -> dict:
    text = str(raw.get("text", "")).strip()
    metric = raw.get("metric", "manual")
    if not 3 <= len(text) <= 300:
        raise ValueError("Each assumption needs a description of 3 to 300 characters")
    if metric not in METRICS:
        raise ValueError(f"Unknown metric {metric}. Choose from: {', '.join(METRICS)}")
    operator, threshold = None, None
    if metric != "manual":
        operator = raw.get("operator")
        if operator not in OPERATORS:
            raise ValueError("operator must be >= or <=")
        threshold = float(raw.get("threshold"))
        if not math.isfinite(threshold):
            raise ValueError("threshold must be a number")
    return {"id": uuid.uuid4().hex[:8], "text": text, "metric": metric, "operator": operator,
            "threshold": threshold, "keywords": str(raw.get("keywords", "")).strip()[:100],
            "reviews": []}


@mcp.tool
def record_thesis(ticker: str, statement: str, assumptions: list[dict]) -> dict:
    """Save why the user holds a stock. Each assumption has: text, metric, operator (>= or <=),
    threshold, and optional keywords to search the annual report. metric 'manual' needs no numbers."""
    ticker = ticker.strip().upper()
    if not re.fullmatch(r"[A-Z0-9&.\-^]{1,20}", ticker):
        raise ValueError("That is not a valid ticker")
    statement = statement.strip()
    if not 10 <= len(statement) <= 1000:
        raise ValueError("The thesis statement needs 10 to 1000 characters")
    if not 1 <= len(assumptions) <= 10:
        raise ValueError("Give 1 to 10 assumptions")
    fetch_profile(ticker)  # fails early for a ticker that does not exist
    thesis = {"id": uuid.uuid4().hex[:8], "ticker": ticker, "statement": statement,
              "created_at": now_text(), "assumptions": [clean_assumption(a) for a in assumptions],
              "history": [], "latest": None}
    theses = storage.read("theses.json", [])
    theses.append(thesis)
    storage.write("theses.json", theses)
    return thesis


@mcp.tool
def list_theses() -> dict:
    """All saved investment theses with their latest evaluation and history."""
    return {"theses": storage.read("theses.json", []), "metrics": METRICS}


@mcp.tool
def evaluate_thesis(thesis_id: str) -> dict:
    """Check every assumption of a saved thesis against the latest figures and record changes."""
    theses = storage.read("theses.json", [])
    thesis = find(theses, thesis_id)
    ticker = thesis["ticker"]
    quarters, profile = fetch_quarters(ticker), fetch_profile(ticker)
    results = [evaluate_assumption(a, thesis, quarters, profile) for a in thesis["assumptions"]]

    last = thesis["history"][-1] if thesis["history"] else None
    before = {a["id"]: a for a in last["assumptions"]} if last else {}
    changes = [f"'{r['text']}': {before[r['id']]['status']} -> {r['status']}"
               for r in results if r["id"] in before and before[r["id"]]["status"] != r["status"]]
    snapshot = {"evaluated_at": now_text(), "health": health([r["status"] for r in results]),
                "assumptions": [{k: r[k] for k in ("id", "status", "value", "period")} for r in results],
                "changes": changes}
    if not last or last["assumptions"] != snapshot["assumptions"]:
        thesis["history"].append(snapshot)

    since = thesis["created_at"][:10]
    try:
        headlines = [h for h in fetch_headlines(ticker, 20)
                     if (h["published"] or "")[:10] >= since and mentions_company(h["title"], ticker)][:10]
    except Exception:
        headlines = []
    thesis["latest"] = {"evaluated_at": snapshot["evaluated_at"], "health": snapshot["health"],
                        "assumptions": results, "headlines_since_thesis": headlines}
    storage.write("theses.json", theses)
    counts = {s: sum(r["status"] == s for r in results) for s in {r["status"] for r in results}}
    return {**thesis["latest"], "thesis_id": thesis_id, "ticker": ticker, "changes": changes,
            "summary_text": f"{ticker}: " + ", ".join(f"{n} {s.replace('_', ' ')}" for s, n in sorted(counts.items())) + ".",
            "meaning": "Figures are from Yahoo Finance (unofficial). Headlines are third-party text "
                       "shown for reading; they do not change any status. A status is not advice."}


@mcp.tool
def review_assumption(thesis_id: str, assumption_id: str, status: str, note: str, source: str) -> dict:
    """Record the user's own judgement of a qualitative assumption, with its source."""
    if status not in MANUAL_STATUSES:
        raise ValueError(f"status must be one of: {', '.join(MANUAL_STATUSES)}")
    if not note.strip() or not source.strip():
        raise ValueError("A note and a source are both required")
    theses = storage.read("theses.json", [])
    thesis = find(theses, thesis_id)
    item = next((a for a in thesis["assumptions"] if a["id"] == assumption_id), None)
    if item is None or item["metric"] != "manual":
        raise ValueError("Only manual assumptions can be reviewed by hand")
    item["reviews"].append({"status": status, "note": note.strip()[:500],
                            "source": source.strip()[:500], "reviewed_at": now_text()})
    storage.write("theses.json", theses)
    return {"saved": True}


@mcp.tool
def delete_thesis(thesis_id: str) -> dict:
    """Permanently delete one saved thesis and its history."""
    theses = storage.read("theses.json", [])
    find(theses, thesis_id)
    storage.write("theses.json", [t for t in theses if t["id"] != thesis_id])
    return {"deleted": thesis_id}


if __name__ == "__main__":
    mcp.run()
