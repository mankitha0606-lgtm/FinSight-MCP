"""MCP server: check a financial claim against evidence.

Code reads the claim with fixed patterns and compares it with reported figures. It never calls
anything false: the strongest result is that a claim differs from the figures we have.
"""
import re
from datetime import date

from fastmcp import FastMCP

from fundamentals import fetch_profile, fetch_quarters, now_text
from news_server import fetch_headlines, mentions_company
from thesis_server import filing_evidence, quarterly_series

mcp = FastMCP("investigation")
TOLERANCE_POINTS = 1.0
STALE_AFTER_DAYS = 150  # by then the next quarter has normally been reported
UP = r"\b(rose|rises?|grew|grows?|growth|up|jump(?:s|ed)?|increas(?:e|es|ed)|surg(?:e|es|ed)|gain(?:s|ed)?)\b"
DOWN = r"\b(fell|falls?|drop(?:s|ped)?|declin(?:e|es|ed)|down|slump(?:s|ed)?|decreas(?:e|es|ed))\b"
UNCHECKABLE = [
    (r"\b(expect\w*|may|might|could|forecast\w*|estimat\w*|guidance|likely|target\w*|preview)\b",
     "It is about what might happen, so there is no reported figure to compare."),
    (r"\b(sequential\w*|qoq|quarter[- ]on[- ]quarter|constant[- ]currency|operating profit|margin\w*)\b",
     "It uses a measure this check does not calculate."),
]
STOP_WORDS = {"the", "a", "an", "of", "in", "to", "for", "and", "on", "by", "its", "is", "at", "as", "with"}


def parse_claim(text: str) -> dict:
    lowered = text.lower()
    claim = {"metric": None, "percent": None, "direction": None, "problem": None}
    metrics = [name for name, pattern in (("revenue", r"\b(revenue|sales)\b"),
                                          ("net_income", r"\b(net profit|net income|profit|pat)\b"))
               if re.search(pattern, lowered)]
    percents = re.findall(r"(\d+(?:\.\d+)?)\s*(?:%|per ?cent\b)", lowered)
    up, down = bool(re.search(UP, lowered)), bool(re.search(DOWN, lowered))
    for pattern, reason in UNCHECKABLE:
        if re.search(pattern, lowered):
            claim["problem"] = reason
            return claim
    if len(metrics) != 1 or len(percents) != 1 or up == down:
        claim["problem"] = ("A checkable claim names one of revenue or profit, one percentage and one "
                            "direction, for example 'revenue rose 5%'.")
        return claim
    claim.update(metric=metrics[0], percent=float(percents[0]), direction=1 if up else -1)
    return claim


def check_figures(claim: dict, quarters: list, statement_currency, price_currency, today=None) -> dict:
    if claim["problem"]:
        return {"verdict": "not_checkable", "reason": claim["problem"], "figures": []}
    metric = "revenue_yoy_growth_pct" if claim["metric"] == "revenue" else "net_income_yoy_growth_pct"
    figures = [{"period_end": p, "yoy_growth_pct": v}
               for p, v in quarterly_series(metric, quarters)[:4] if v is not None]
    if not figures:
        return {"verdict": "cannot_confirm", "figures": [],
                "reason": "The source lacks the figures for a year-on-year comparison."}
    said = claim["percent"] * claim["direction"]
    match = next((f for f in figures if abs(f["yoy_growth_pct"] - said) <= TOLERANCE_POINTS), None)
    if match:
        return {"verdict": "matches_reported_figure", "figures": figures,
                "reason": f"Year-on-year change for the quarter ending {match['period_end']} was "
                          f"{match['yoy_growth_pct']:+}%, close to the claimed {said:+g}%."}
    latest = figures[0]
    difference = (f"The claim says {said:+g}%. The latest comparable quarter ({latest['period_end']}) "
                  f"shows {latest['yoy_growth_pct']:+}%.")
    if ((today or date.today()) - date.fromisoformat(latest["period_end"])).days > STALE_AFTER_DAYS:
        return {"verdict": "cannot_confirm", "figures": figures,
                "reason": f"{difference} A newer quarter has probably been reported that the source does "
                          "not have yet, so check the company's latest results."}
    if statement_currency != price_currency:
        return {"verdict": "cannot_confirm", "figures": figures,
                "reason": f"{difference} These figures are in {statement_currency}; the claim may use "
                          f"{price_currency}, which gives a different growth rate."}
    return {"verdict": "differs_from_reported_figures", "figures": figures,
            "reason": f"{difference} The claim may refer to a full year or one business segment."}


def words(text: str) -> set:
    return set(re.findall(r"[a-z]{3,}", text.lower())) - STOP_WORDS


def related_headlines(claim_text: str, ticker: str, claim: dict, headlines: list) -> list:
    """Headlines about the same thing, oldest first, flagged if their number disagrees."""
    company = words(ticker.split(".")[0])
    related = []
    for item in headlines:
        if not mentions_company(item["title"], ticker):
            continue
        other = parse_claim(item["title"])
        same_metric = claim["metric"] is not None and other["metric"] == claim["metric"]
        if not same_metric and len((words(claim_text) & words(item["title"])) - company) < 2:
            continue
        conflicts = same_metric and (abs(other["percent"] * other["direction"]
                                         - claim["percent"] * claim["direction"]) > TOLERANCE_POINTS)
        related.append({**item, "conflicts": conflicts})
    return sorted(related, key=lambda h: h["published"] or "")


@mcp.tool
def find_claims(ticker: str) -> dict:
    """Recent headlines about a company that contain a number, and whether each can be checked."""
    ticker = ticker.strip().upper()
    found = [{**h, "checkable": parse_claim(h["title"])["problem"] is None}
             for h in fetch_headlines(ticker, 30)
             if re.search(r"\d", h["title"]) and mentions_company(h["title"], ticker)]
    return {"ticker": ticker, "claims": found}


@mcp.tool
def investigate_claim(ticker: str, claim: str) -> dict:
    """Compare one claim about a company with reported figures, other headlines and saved filings."""
    ticker, text = ticker.strip().upper(), claim.strip()
    if not 8 <= len(text) <= 300:
        raise ValueError("The claim needs 8 to 300 characters")
    parsed = parse_claim(text)
    problems = []

    def attempt(label, load, fallback):
        try:
            return load()
        except Exception as exc:
            problems.append(f"{label} unavailable: {exc}")
            return fallback

    profile = attempt("Company profile", lambda: fetch_profile(ticker), {})
    quarters = attempt("Quarterly figures", lambda: fetch_quarters(ticker), [])
    headlines = attempt("Headlines", lambda: fetch_headlines(ticker, 30), [])
    excerpts = attempt("Filings", lambda: filing_evidence(ticker, text), [])
    result = check_figures(parsed, quarters, profile.get("financialCurrency"), profile.get("currency"))
    related = related_headlines(text, ticker, parsed, headlines)
    conflicting = sum(h["conflicts"] for h in related)
    return {"ticker": ticker, "claim": text, **result, "related_headlines": related[:10],
            "conflicting_reports": conflicting, "filing_excerpts": excerpts, "problems": problems,
            "checked_at": now_text(),
            "summary_text": f"{ticker}: {result['verdict'].replace('_', ' ')}. {result['reason']} "
                            f"{conflicting} headline(s) report a different number.",
            "meaning": "Figures are from Yahoo Finance (unofficial). NSE and BSE announcements are not "
                       "fetched; only PDFs in your filings folder are searched, by keyword. Headlines "
                       "are third-party text. The earliest one listed is not proof of the original source. "
                       "A difference is not evidence that anyone intended to mislead."}


if __name__ == "__main__":
    mcp.run()
