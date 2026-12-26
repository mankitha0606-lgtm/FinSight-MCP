"""MCP server: notice what changed since the last check, and write daily or weekly reports.

Every line comes from code. It runs when you press the button or schedule monitor.py.
"""
import hashlib
from datetime import date, datetime, timedelta, timezone

import pandas as pd
from fastmcp import FastMCP

import storage
from digest import closed, pct, portfolio_values
from fundamentals import now_text
from india_server import company_events, exchange_activity, rbi_updates
from market_server import fetch_prices
from news_server import fetch_headlines, is_recent, mentions_company
from portfolio_server import load_holdings

mcp = FastMCP("monitor")
MOVE_PCT, VOLATILITY_RATIO, RESULTS_WITHIN_DAYS = 3.0, 1.3, 14
INDICATORS = {"Nifty 50": ("^NSEI", 2.0), "USD/INR": ("INR=X", 1.0), "Brent crude": ("BZ=F", 5.0),
              "US 10-year yield": ("^TNX", 4.0)}  # name: (symbol, weekly % move worth reporting)


def event(category: str, text: str, key: str, link: str | None = None) -> dict:
    """The same key is only reported once."""
    return {"id": hashlib.sha1(f"{category}|{key}".encode()).hexdigest()[:12], "category": category,
            "text": text, "link": link, "found_at": now_text()}


def annualised(returns: pd.Series) -> float:
    return float(returns.std() * 252 ** 0.5 * 100)


def price_events(name: str, prices: dict, threshold: float) -> list:
    series = pd.Series(closed(prices))
    if len(series) < 6:
        return []
    day, last = series.index[-1], series.iloc[-1]
    found = []
    one_day = pct(series.iloc[-2], last)
    if abs(one_day) >= MOVE_PCT:
        found.append(event("Price", f"{name} moved {one_day:+}% on {day}.", f"{name}|day|{day}"))
    week = pct(series.iloc[-6], last)
    if abs(week) >= threshold:
        year, number, _ = date.fromisoformat(day).isocalendar()
        found.append(event("Price", f"{name} moved {week:+}% over 5 trading days to {day}.",
                           f"{name}|week|{year}-{number}"))
    returns = series.pct_change().dropna()
    if len(returns) >= 80:
        recent, before = annualised(returns.tail(20)), annualised(returns.iloc[-80:-20])
        if before and recent / before >= VOLATILITY_RATIO:
            found.append(event("Risk", f"{name} volatility rose to {recent:.1f}% a year from {before:.1f}%.",
                               f"{name}|volatility|{day[:7]}"))
    return found


def holding_changes(old: dict, new: dict) -> list:
    found = []
    for ticker in sorted(set(old) | set(new)):
        before, after = old.get(ticker, 0), new.get(ticker, 0)
        if before != after:
            found.append(event("Portfolio", f"{ticker} changed from {before:g} to {after:g} shares.",
                               f"{ticker}|{before}|{after}|{date.today()}"))
    return found


@mcp.tool
def run_monitor() -> dict:
    """Check the portfolio, companies, markets and RBI for anything new."""
    holdings, state = load_holdings(), storage.read("monitor.json", {})
    found, problems, checked = [], [], []

    def check(name, work):
        try:
            found.extend(work())
            checked.append(name)
        except Exception as exc:
            problems.append(f"{name}: {str(exc)[:200]}")

    if "holdings" in state:
        check("portfolio changes", lambda: holding_changes(state["holdings"], holdings))
    prices = {}

    def holding_prices(ticker):
        prices[ticker] = closed(fetch_prices(ticker, "1y"))
        return price_events(ticker, prices[ticker], MOVE_PCT * 1.5)

    def headlines(ticker):
        return [event("News", f"{ticker}: {h['title']} ({h['source']})", h["link"] or h["title"], h["link"])
                for h in fetch_headlines(ticker, 20)
                if is_recent(h["published"], 7) and mentions_company(h["title"], ticker)]

    for ticker in holdings:
        check(f"{ticker} prices", lambda: holding_prices(ticker))
        check(f"{ticker} news", lambda: headlines(ticker))
    for name, (symbol, threshold) in INDICATORS.items():
        check(name, lambda: price_events(name, fetch_prices(symbol, "1y"), threshold))

    def portfolio_risk():
        values = portfolio_values(holdings, prices)
        return price_events("Your portfolio", values, MOVE_PCT)

    if len(prices) == len(holdings):
        check("portfolio risk", portfolio_risk)

    def results():
        limit = str(date.today() + timedelta(days=RESULTS_WITHIN_DAYS))
        data = company_events()
        problems.extend(data["problems"])
        items = [event("Earnings", f"{c['ticker']} results expected on {c['next_results']}.",
                       f"{c['ticker']}|{c['next_results']}")
                 for c in data["companies"] if c["next_results"] and c["next_results"] <= limit]
        recent = str(date.today() - timedelta(days=30))
        items += [event("Corporate action", f"{c['ticker']}: {a['kind']} {a['value']:g} dated {a['date']}.",
                        f"{c['ticker']}|{a['kind']}|{a['date']}")
                  for c in data["companies"] for a in c["recent_actions"] if a["date"] >= recent]
        return items

    def announcements():
        return [event("Announcement", f"{a['symbol']}: {a['subject']} ({a['date']})",
                      f"{a['symbol']}|{a['date']}|{a['subject']}")
                for a in exchange_activity()["announcements"]]

    def policy():
        return [event("RBI", r["title"], r["link"] or r["title"], r["link"])
                for r in rbi_updates()["releases"] if r["about_policy"]]

    check("results and corporate actions", results)
    check("imported announcements", announcements)
    check("RBI releases", policy)

    log = storage.read("events.json", [])
    seen = {e["id"] for e in log}
    new = []
    for item in found:
        if item["id"] not in seen:
            seen.add(item["id"])
            new.append(item)
    storage.write("events.json", (log + new)[-2000:])
    storage.write("monitor.json", {"holdings": holdings, "last_run": now_text(), "checked": checked,
                                   "problems": problems})
    return {"new_events": new, "checked": checked, "problems": problems, "calculated_at": now_text(),
            "summary_text": f"{len(new)} new item(s) from {len(checked)} checks, {len(problems)} problem(s)."}


def report_text(period: str, events: list, state: dict, now: datetime) -> str:
    since = now - timedelta(days=1 if period == "daily" else 7)
    recent = [e for e in events if datetime.fromisoformat(e["found_at"]) >= since]
    lines = [f"# FinSight {period} report: {now.date()}", "",
             "Educational only, not financial advice. Items are listed by when FinSight first found them.", ""]
    for category in sorted({e["category"] for e in recent}):
        lines.append(f"## {category}")
        lines += [f"- {e['text']}" + (f" ({e['link']})" if e["link"] else "")
                  for e in recent if e["category"] == category]
        lines.append("")
    if not recent:
        lines += ["No new items in this period.", ""]
    lines.append(f"Last check: {state.get('last_run', 'never')} (UTC).")
    if state.get("problems"):
        lines.append(f"Could not check: {'; '.join(state['problems'])}")
    return "\n".join(lines) + "\n"


@mcp.tool
def monitoring_report(period: str = "daily") -> dict:
    """A daily or weekly report of what monitoring has found."""
    if period not in ("daily", "weekly"):
        raise ValueError("period must be daily or weekly")
    state = storage.read("monitor.json", {})
    events = storage.read("events.json", [])
    return {"report": report_text(period, events, state, datetime.now(timezone.utc)),
            "events": list(reversed(events[-100:])), "last_run": state.get("last_run")}


if __name__ == "__main__":
    mcp.run()
