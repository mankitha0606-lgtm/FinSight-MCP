"""MCP server: record why you bought, then compare with what happened.

Covers buy decisions. The original entry is never edited; closing only adds the exit.
Behaviour flags are fixed rules over your own records, not a language model's opinion.
"""
import math
from datetime import date, timedelta

from fastmcp import FastMCP

import storage
from fundamentals import now_text
from market_server import fetch_prices

mcp = FastMCP("journal")
FILE = "journal.json"
EMOTIONS = ["calm", "confident", "fear", "fear of missing out", "excitement", "frustration"]
STRONG_EMOTIONS = set(EMOTIONS[2:])
RUN_UP_PCT, STOP_DELAY_DAYS, TRADES_PER_30_DAYS = 10.0, 5, 5
FLAG_NAMES = {"late_entry": "Bought after a sharp rise", "stop_ignored": "Stayed in below the stop price",
              "early_exit": "Sold early, target reached later", "past_horizon": "Held past the planned date"}


def positive(value: float, name: str) -> float:
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be above zero")
    return value


@mcp.tool
def record_decision(ticker: str, entry_date: str, entry_price: float, quantity: float, rationale: str,
                    target_price: float, stop_price: float, horizon_date: str,
                    risk_factors: str = "", exit_conditions: str = "", emotion: str = "calm") -> dict:
    """Save a buy decision with the plan behind it. Dates are YYYY-MM-DD."""
    ticker, rationale = ticker.strip().upper(), rationale.strip()
    bought, horizon = date.fromisoformat(entry_date), date.fromisoformat(horizon_date)
    entry_price = positive(entry_price, "entry_price")
    if not ticker or not rationale:
        raise ValueError("A ticker and a rationale are required")
    if bought > date.today() or horizon <= bought:
        raise ValueError("The entry date cannot be in the future and the horizon must be after it")
    if not positive(stop_price, "stop_price") < entry_price < positive(target_price, "target_price"):
        raise ValueError("Stop price must be below the entry price, and target price above it")
    if emotion not in EMOTIONS:
        raise ValueError(f"emotion must be one of: {', '.join(EMOTIONS)}")
    items = storage.read(FILE, [])
    items.append({"id": len(items) + 1, "ticker": ticker, "entry_date": entry_date,
                  "entry_price": entry_price, "quantity": positive(quantity, "quantity"),
                  "rationale": rationale[:2000], "target_price": target_price, "stop_price": stop_price,
                  "horizon_date": horizon_date, "risk_factors": risk_factors.strip()[:1000],
                  "exit_conditions": exit_conditions.strip()[:1000], "emotion": emotion,
                  "recorded_at": now_text(), "exit": None})
    storage.write(FILE, items)
    return {"saved": True, "id": len(items)}


@mcp.tool
def close_decision(decision_id: int, exit_date: str, exit_price: float, reason: str) -> dict:
    """Record the sale that ended a decision. A closed decision cannot be changed."""
    items = storage.read(FILE, [])
    item = next((i for i in items if i["id"] == decision_id), None)
    if item is None or item["exit"]:
        raise ValueError("No open decision with that id")
    sold = date.fromisoformat(exit_date)
    if sold < date.fromisoformat(item["entry_date"]) or sold > date.today():
        raise ValueError("Exit date must be between the entry date and today")
    if not reason.strip():
        raise ValueError("Say why you sold")
    item["exit"] = {"date": exit_date, "price": positive(exit_price, "exit_price"),
                    "reason": reason.strip()[:1000], "recorded_at": now_text()}
    storage.write(FILE, items)
    return {"saved": True}


def price_on(prices: dict, day: str):
    """Last close on or before a date."""
    earlier = [d for d in prices if d <= day]
    return prices[max(earlier)] if earlier else None


def review(item: dict, prices: dict, market: dict, today: str) -> dict:
    """Compare one decision with its own plan. prices and market map date to close."""
    exit_ = item["exit"]
    end = exit_["date"] if exit_ else today
    final = exit_["price"] if exit_ else price_on(prices, today)
    result = {**item, "status": "closed" if exit_ else "open", "return_pct": None,
              "market_return_pct": None, "outcome": "No price data", "flags": [], "warnings": []}
    if final is None:
        return result
    entry = item["entry_price"]
    result["return_pct"] = round((final / entry - 1) * 100, 2)
    start_level, end_level = price_on(market, item["entry_date"]), price_on(market, end)
    if start_level and end_level:
        result["market_return_pct"] = round((end_level / start_level - 1) * 100, 2)
    if final >= item["target_price"]:
        result["outcome"] = "Target reached"
    elif final <= item["stop_price"]:
        result["outcome"] = "At or below stop"
    else:
        result["outcome"] = "Gain, short of target" if final > entry else "Loss, above stop"

    close = price_on(prices, item["entry_date"])
    if close is None or abs(close / entry - 1) > 0.25:
        result["warnings"].append("Entry price is far from the recorded close (a split, or a typing "
                                  "error), or history does not reach back. Price-based checks skipped.")
    else:
        before = [prices[d] for d in sorted(prices) if d <= item["entry_date"]][-21:]
        if len(before) == 21 and (before[-1] / before[0] - 1) * 100 > RUN_UP_PCT:
            result["flags"].append("late_entry")
        held = [d for d in sorted(prices) if item["entry_date"] < d <= end]
        breach = next((i for i, d in enumerate(held) if prices[d] < item["stop_price"]), None)
        if breach is not None and len(held) - 1 - breach > STOP_DELAY_DAYS:
            result["flags"].append("stop_ignored")
        if (exit_ and end < item["horizon_date"] and item["stop_price"] < final < item["target_price"]
                and any(end < d <= item["horizon_date"] and p >= item["target_price"]
                        for d, p in prices.items())):
            result["flags"].append("early_exit")
    if end > item["horizon_date"]:
        result["flags"].append("past_horizon")
    return result


def most_in_30_days(dates: list) -> int:
    days = sorted(date.fromisoformat(d) for d in dates)
    return max((sum(start <= d < start + timedelta(days=30) for d in days) for start in days), default=0)


def patterns(reviews: list) -> list:
    found = []
    for key, name in FLAG_NAMES.items():
        ids = [r["id"] for r in reviews if key in r["flags"]]
        if len(ids) >= 2:
            found.append(f"{name}: {len(ids)} times (decisions {', '.join(map(str, ids))}).")
    busiest = most_in_30_days([r["entry_date"] for r in reviews])
    if busiest > TRADES_PER_30_DAYS:
        found.append(f"Possible overtrading: {busiest} buys within 30 days.")
    closed = [r for r in reviews if r["status"] == "closed" and r["return_pct"] is not None]
    strong = [r["return_pct"] for r in closed if r["emotion"] in STRONG_EMOTIONS]
    steady = [r["return_pct"] for r in closed if r["emotion"] not in STRONG_EMOTIONS]
    if len(strong) >= 3 and len(steady) >= 3:
        found.append(f"Average return: {sum(strong) / len(strong):+.2f}% for {len(strong)} decisions tagged "
                     f"with a strong emotion, {sum(steady) / len(steady):+.2f}% for {len(steady)} calm or "
                     "confident ones.")
    return found


@mcp.tool
def review_journal() -> dict:
    """Compare every recorded decision with its plan and list repeated behaviour."""
    items, problems, histories = storage.read(FILE, []), [], {}

    def history(ticker):
        if ticker not in histories:
            try:
                histories[ticker] = fetch_prices(ticker, "5y")
            except Exception as exc:
                problems.append(f"{ticker}: {exc}")
                histories[ticker] = {}
        return histories[ticker]

    today = str(date.today())
    reviews = [review(i, history(i["ticker"]), history("^NSEI"), today) for i in items]
    closed = [r for r in reviews if r["status"] == "closed"]
    wins = sum(1 for r in closed if r["return_pct"] is not None and r["return_pct"] > 0)
    return {"decisions": reviews, "patterns": patterns(reviews), "flag_names": FLAG_NAMES,
            "problems": problems, "calculated_at": now_text(),
            "summary_text": f"{len(reviews)} decisions, {len(closed)} closed, {wins} of them with a gain.",
            "meaning": "Returns ignore fees, tax and dividends paid to you. Market return is the Nifty 50 "
                       "over the same dates. A few decisions cannot show a reliable habit."}


if __name__ == "__main__":
    mcp.run()
