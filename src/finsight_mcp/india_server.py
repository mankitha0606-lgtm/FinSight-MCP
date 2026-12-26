"""MCP server: India-specific information.

Automatic: sector indices and company calendars (Yahoo, unofficial) and RBI's public press
release feed. NSE has no free licensed feed, so FII/DII flows, bulk and block deals and
announcements come from CSV files you download from nseindia.com yourself. Promoter holding
and pledge figures are ones you record from the quarterly shareholding filing.
"""
import csv
import io
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime

import yfinance as yf
from fastmcp import FastMCP

import storage
from fundamentals import now_text
from market_server import cache, fetch_prices
from portfolio_server import load_holdings

mcp = FastMCP("india")
RBI_FEED = "https://rbi.org.in/pressreleases_rss.xml"
RBI_WORDS = ("monetary policy", "repo", "policy rate", "cash reserve", "liquidity adjustment")
SECTORS = {"IT": "^CNXIT", "Bank": "^NSEBANK", "PSU Bank": "^CNXPSUBANK", "Pharma": "^CNXPHARMA",
           "Auto": "^CNXAUTO", "FMCG": "^CNXFMCG", "Metal": "^CNXMETAL", "Energy": "^CNXENERGY",
           "Realty": "^CNXREALTY", "Infrastructure": "^CNXINFRA"}
WINDOWS = {"1 month": 21, "3 months": 63}
IMPORTS = {  # kind: {our name: words that must all appear in the column header}
    "fii_dii": {"category": ["category"], "date": ["date"], "buy": ["buy"], "sell": ["sell"], "net": ["net"]},
    "deals": {"date": ["date"], "symbol": ["symbol"], "client": ["client"], "side": ["buy", "sell"],
              "quantity": ["quantity"], "price": ["price"]},
    "announcements": {"symbol": ["symbol"], "subject": ["subject"], "date": ["date"]},
}


def symbol_of(ticker: str) -> str:
    return ticker.split(".")[0].upper()


def rotation(sector: dict, market: dict) -> dict | None:
    """Sector return minus Nifty return over each window, and which way it is turning."""
    days = sorted(d for d in set(sector) & set(market) if d < str(date.today()))
    if len(days) <= max(WINDOWS.values()):
        return None
    relative = {}
    for name, length in WINDOWS.items():
        start, end = days[-length - 1], days[-1]
        relative[name] = round((sector[end] / sector[start] - market[end] / market[start]) * 100, 2)
    short, long = relative["1 month"], relative["3 months"]
    phase = ("Leading" if short > 0 else "Weakening") if long > 0 else ("Improving" if short > 0 else "Lagging")
    return {"ahead_of_nifty_pct": relative, "phase": phase, "data_to": days[-1]}


@mcp.tool
def sector_rotation() -> dict:
    """Which NSE sector indices are beating or trailing the Nifty 50."""
    market, rows, problems = fetch_prices("^NSEI", "1y"), [], []
    for name, symbol in SECTORS.items():
        try:
            found = rotation(fetch_prices(symbol, "1y"), market)
        except ValueError as exc:
            problems.append(f"{name}: {exc}")
            continue
        if found:
            rows.append({"sector": name, **found})
        else:
            problems.append(f"{name}: not enough history")
    rows.sort(key=lambda r: -r["ahead_of_nifty_pct"]["3 months"])
    leading = [r["sector"] for r in rows if r["phase"] == "Leading"]
    return {"sectors": rows, "problems": problems, "calculated_at": now_text(),
            "summary_text": f"Leading the Nifty over 1 and 3 months: {', '.join(leading) or 'none'}.",
            "meaning": "Past relative returns, not a forecast. Source: Yahoo Finance (unofficial)."}


@cache.memoize(expire=3600)
def fetch_calendar(ticker: str) -> dict:
    stock = yf.Ticker(ticker)
    calendar = stock.calendar or {}
    earnings = calendar.get("Earnings Date") or []
    actions = stock.actions
    past = []
    if actions is not None and not actions.empty:
        for day, row in actions.tail(6).iterrows():
            for column, kind in (("Dividends", "dividend"), ("Stock Splits", "split")):
                if row.get(column):
                    past.append({"date": str(day.date()), "kind": kind, "value": float(row[column])})
    ex_date = calendar.get("Ex-Dividend Date")
    return {"earnings_dates": [str(d) for d in earnings], "ex_dividend_date": str(ex_date) if ex_date else None,
            "actions": past}


@mcp.tool
def company_events() -> dict:
    """Upcoming results dates and recent dividends and splits for each holding."""
    rows, problems, today = [], [], str(date.today())
    for ticker in load_holdings():
        try:
            data = fetch_calendar(ticker)
        except Exception as exc:
            problems.append(f"{ticker}: {exc}")
            continue
        upcoming = sorted(d for d in data["earnings_dates"] if d >= today)
        rows.append({"ticker": ticker, "next_results": upcoming[0] if upcoming else None,
                     "ex_dividend_date": data["ex_dividend_date"], "recent_actions": data["actions"]})
    return {"companies": rows, "problems": problems, "calculated_at": now_text(),
            "meaning": "Dates from Yahoo Finance (unofficial) can change. Confirm them on the exchange."}


def parse_rbi(xml: bytes) -> list:
    items = []
    for item in ET.fromstring(xml).iter("item"):
        title = " ".join((item.findtext("title") or "").split())
        items.append({"title": title[:250], "link": item.findtext("link"), "published": item.findtext("pubDate"),
                      "about_policy": any(word in title.lower() for word in RBI_WORDS)})
    return items


@cache.memoize(expire=3600)
def fetch_rbi() -> list:
    request = urllib.request.Request(RBI_FEED, headers={"User-Agent": "FinSight student project"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return parse_rbi(response.read(3_000_000))


@mcp.tool
def rbi_updates() -> dict:
    """Latest RBI press releases, with those about monetary policy marked."""
    items = fetch_rbi()
    policy = [i for i in items if i["about_policy"]]
    return {"releases": items[:25], "calculated_at": now_text(),
            "summary_text": f"{len(policy)} of {len(items)} recent RBI releases mention monetary policy.",
            "meaning": "Titles from RBI's public feed, matched by keyword. Read the release itself. "
                       "To estimate the effect of a rate change, use the Event Simulator."}


def parse_csv(kind: str, text: str) -> list:
    if kind not in IMPORTS:
        raise ValueError(f"kind must be one of: {', '.join(IMPORTS)}")
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    headers = reader.fieldnames or []
    columns = {}
    for ours, words in IMPORTS[kind].items():
        match = next((h for h in headers if all(w in h.lower() for w in words)), None)
        if match is None:
            raise ValueError(f"No column for '{ours}'. The file has: {', '.join(h.strip() for h in headers)}")
        columns[ours] = match
    rows = [{ours: (row.get(theirs) or "").strip()[:300] for ours, theirs in columns.items()} for row in reader]
    rows = [r for r in rows if any(r.values())]
    if not rows:
        raise ValueError("The file has no rows")
    return rows


@mcp.tool
def import_exchange_file(kind: str, text: str) -> dict:
    """Add rows from an NSE CSV download. kind is fii_dii, deals or announcements."""
    if len(text) > 2_000_000:
        raise ValueError("File is too large; download a shorter date range")
    rows = parse_csv(kind, text)
    saved = storage.read(f"nse_{kind}.json", [])
    fresh = [r for r in rows if r not in saved]
    storage.write(f"nse_{kind}.json", (saved + fresh)[-5000:])
    return {"added": len(fresh), "already_saved": len(rows) - len(fresh)}


def amount(text: str):
    try:
        return float(re.sub(r"[,\s]", "", text))
    except ValueError:
        return None


def day_of(text: str) -> str:
    """ISO date from the formats NSE files use, or an empty string."""
    for pattern in ("%d-%b-%Y", "%d-%b-%y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y"):
        try:
            return datetime.strptime(text.split(" ")[0] if pattern != "%d %b %Y" else text, pattern).date().isoformat()
        except ValueError:
            continue
    return ""


def flows(rows: list) -> list:
    groups = {}
    for row in rows:
        name = "FII" if "FII" in row["category"].upper() or "FPI" in row["category"].upper() else \
               "DII" if "DII" in row["category"].upper() else None
        net, day = amount(row["net"]), day_of(row["date"])
        if name and net is not None and day:
            groups.setdefault(name, {})[day] = net
    result = []
    for name, by_day in sorted(groups.items()):
        days = sorted(by_day)
        result.append({"investor": name, "days": len(days), "from": days[0], "to": days[-1],
                       "net_crore": round(sum(by_day.values()), 2),
                       "buying_days": sum(v > 0 for v in by_day.values()),
                       "daily": {d: by_day[d] for d in days}})
    return result


@mcp.tool
def record_shareholding(ticker: str, quarter_end: str, promoter_pct: float, pledged_pct: float,
                        source: str) -> dict:
    """Save promoter holding and pledged share of promoter holding from a shareholding filing."""
    ticker = ticker.strip().upper()
    date.fromisoformat(quarter_end)
    if not ticker or not source.strip() or not 0 <= promoter_pct <= 100 or not 0 <= pledged_pct <= 100:
        raise ValueError("Need a ticker, percentages from 0 to 100 and a source")
    items = [i for i in storage.read("shareholding.json", [])
             if (i["ticker"], i["quarter_end"]) != (ticker, quarter_end)]
    items.append({"ticker": ticker, "quarter_end": quarter_end, "promoter_pct": promoter_pct,
                  "pledged_pct": pledged_pct, "source": source.strip()[:200], "recorded_at": now_text()})
    storage.write("shareholding.json", items)
    return {"saved": True}


def promoter_changes(items: list) -> list:
    result = []
    for ticker in sorted({i["ticker"] for i in items}):
        history = sorted((i for i in items if i["ticker"] == ticker), key=lambda i: i["quarter_end"])
        latest, previous = history[-1], history[-2] if len(history) > 1 else None
        change = lambda field: round(latest[field] - previous[field], 2) if previous else None
        result.append({**latest, "promoter_change": change("promoter_pct"),
                       "pledge_change": change("pledged_pct")})
    return result


@mcp.tool
def exchange_activity() -> dict:
    """FII/DII flows, and deals, announcements and promoter changes for the user's holdings."""
    symbols = {symbol_of(t) for t in load_holdings()}
    mine = lambda kind: [r for r in storage.read(f"nse_{kind}.json", []) if r["symbol"].upper() in symbols]
    newest = lambda rows: sorted(rows, key=lambda r: day_of(r["date"]), reverse=True)[:30]
    return {"flows": flows(storage.read("nse_fii_dii.json", [])), "deals": newest(mine("deals")),
            "announcements": newest(mine("announcements")),
            "promoters": promoter_changes(storage.read("shareholding.json", [])), "calculated_at": now_text(),
            "meaning": "Only what you have imported or recorded is shown, so gaps mean missing data, "
                       "not that nothing happened. Flow amounts are rupees crore."}


if __name__ == "__main__":
    mcp.run()
