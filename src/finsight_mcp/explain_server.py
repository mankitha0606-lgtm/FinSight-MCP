"""MCP server: check return claims and look into big price moves. All numbers come from code."""
from datetime import date, datetime
from statistics import median

from fastmcp import FastMCP

from market_server import fetch_prices
from peer_server import PEER_GROUPS
from news_server import fetch_headlines, mentions_company, score_titles, summarize

mcp = FastMCP("explain")
MARKET = "^NSEI"  # the Nifty 50 index
PERIODS = {"1mo", "3mo", "6mo", "1y"}


def closed_prices(ticker: str, period: str) -> dict:
    """Completed trading days only, oldest first. Today is left out (the market may be open)."""
    prices = fetch_prices(ticker, period)
    return {day: prices[day] for day in sorted(prices) if day < str(date.today())}


def pct_change(old: float, new: float) -> float:
    return round((new - old) / old * 100, 2)


def daily_changes(prices: dict) -> dict:
    days = sorted(prices)
    return {days[i]: pct_change(prices[days[i - 1]], prices[days[i]]) for i in range(1, len(days))}


def judge(claimed: float, actual: float) -> str:
    gap = abs(claimed - actual)
    if gap <= 2:
        return "consistent"
    return "roughly consistent" if gap <= 5 else "not consistent"


def compare_text(stock_move: float, other_move, label: str):
    """A plain sentence so the model never has to work out better/worse itself."""
    if other_move is None:
        return None
    gap = round(stock_move - other_move, 2)
    if gap == 0:
        return f"the same as {label}"
    return f"{abs(gap)} points {'better' if gap > 0 else 'worse'} than {label}"


def pattern(stock_move: float, market_move, peer_median) -> str:
    near_market = market_move is not None and abs(stock_move - market_move) <= 1
    near_peers = peer_median is not None and abs(stock_move - peer_median) <= 1
    if near_market and near_peers:
        return "similar to both the market and its peers"
    if near_market:
        return "similar to the market, but not its peers"
    if near_peers:
        return "similar to its peers, but not the market"
    return "different from both the market and its peers"


def peer_moves(ticker: str, move_date: str):
    """The same day's change for the stock's peers (None for a peer with no data)."""
    group = next((g for g in PEER_GROUPS.values() if ticker in g), None)
    if group is None:
        return None
    moves = {}
    for peer in group:
        if peer != ticker:
            try:
                moves[peer] = daily_changes(closed_prices(peer, "1y")).get(move_date)
            except ValueError:
                moves[peer] = None
    return moves


def is_near(published, when: date, window_days: int) -> bool:
    try:
        posted = datetime.fromisoformat(published.replace("Z", "+00:00")).date()
    except (AttributeError, ValueError):
        return False
    return abs((posted - when).days) <= window_days


@mcp.tool
def check_return_claim(ticker: str, claimed_return_pct: float, period: str = "1y") -> dict:
    """Test a claim such as 'INFY gave 40% last year' against actual price data."""
    if period not in PERIODS:
        raise ValueError("period must be 1mo, 3mo, 6mo or 1y")
    prices = closed_prices(ticker.strip().upper(), period)
    days = sorted(prices)
    actual = pct_change(prices[days[0]], prices[days[-1]])
    return {
        "ticker": ticker.strip().upper(), "period": period,
        "start_date": days[0], "end_date": days[-1],
        "start_price": prices[days[0]], "end_price": prices[days[-1]],
        "actual_return_pct": actual, "claimed_return_pct": claimed_return_pct,
        "difference_points": round(claimed_return_pct - actual, 2),
        "verdict": judge(claimed_return_pct, actual),
        "meaning": "Price return only, without dividends. The period is the trailing window "
                   "ending on the last completed trading day, so 'last year' may not match a "
                   "calendar year. Verdict: within 2 points is consistent, within 5 is roughly.",
    }


@mcp.tool
def find_big_moves(ticker: str, period: str = "3mo", threshold_pct: float = 3) -> dict:
    """List the days when a stock moved by at least threshold_pct in a day."""
    if period not in PERIODS:
        raise ValueError("period must be 1mo, 3mo, 6mo or 1y")
    if not 0.5 <= threshold_pct <= 20:
        raise ValueError("threshold_pct must be between 0.5 and 20")
    changes = daily_changes(closed_prices(ticker.strip().upper(), period))
    big = sorted(((d, c) for d, c in changes.items() if abs(c) >= threshold_pct),
                 key=lambda item: abs(item[1]), reverse=True)[:10]
    return {"ticker": ticker.strip().upper(), "period": period, "threshold_pct": threshold_pct,
            "moves": [{"date": d, "change_pct": c} for d, c in big],
            "meaning": "Daily price change from the previous close. Up to the 10 largest."}


@mcp.tool
def explain_move(ticker: str, move_date: str, window_days: int = 2) -> dict:
    """Gather context for a price move: the stock's change, the Nifty 50's change that day,
    and headlines naming the company near that date. move_date is YYYY-MM-DD."""
    if not 0 <= window_days <= 7:
        raise ValueError("window_days must be between 0 and 7")
    ticker = ticker.strip().upper()
    stock = daily_changes(closed_prices(ticker, "1y"))
    market = daily_changes(closed_prices(MARKET, "1y"))
    if move_date not in stock:
        raise ValueError("Not a completed trading day in the last year. Use YYYY-MM-DD.")
    when = datetime.strptime(move_date, "%Y-%m-%d").date()
    found = [h for h in fetch_headlines(ticker, 20)
             if is_near(h["published"], when, window_days) and mentions_company(h["title"], ticker)]
    rows = [{**h, **s} for h, s in zip(found, score_titles([h["title"] for h in found]))] if found else []
    market_move = market.get(move_date)
    result = {
        "ticker": ticker, "date": move_date, "stock_change_pct": stock[move_date],
        "market_change_pct": market_move,
        "relative_to_market_pct": None if market_move is None else round(stock[move_date] - market_move, 2),
        "meaning": "Context only, not a cause. A stock move close to the market's move was "
                   "probably market-wide, and one close to its peers' median was probably sector-wide. Headlines near the date may be unrelated to the move. "
                   "Never state a cause as fact. Having no headlines says nothing about the cause.",
    }
    peers = peer_moves(ticker, move_date)
    known = [v for v in (peers or {}).values() if v is not None]
    if peers:
        result["peer_changes_pct"] = peers
    if len(known) >= 2:
        result["peer_median_change_pct"] = round(median(known), 2)
        result["relative_to_peers_pct"] = round(stock[move_date] - median(known), 2)
    result["vs_market_text"] = compare_text(stock[move_date], market_move, "the market")
    result["vs_peers_text"] = compare_text(stock[move_date], result.get("peer_median_change_pct"),
                                           "the peer median")
    result["pattern"] = pattern(stock[move_date], market_move, result.get("peer_median_change_pct"))
    peer_part = ("" if result.get("peer_median_change_pct") is None
                 else f"; the peer median changed {result['peer_median_change_pct']}%")
    market_part = "" if market_move is None else f"; the market changed {market_move}%"
    result["summary_text"] = (f"{ticker} changed {stock[move_date]}% on {move_date}{market_part}"
                              f"{peer_part}. Its move was {result['pattern']}. This describes "
                              "prices only, not a cause.")
    result["pattern_rule"] = "Within 1 percentage point counts as similar. This describes the price pattern only, not a cause."
    if rows:
        result["headline_summary"] = summarize(rows)
        result["headlines"] = rows
    else:
        result["note"] = ("No matching headlines were available, so news was not part of this "
                          "analysis. This is not evidence for or against any cause.")
    return result


if __name__ == "__main__":
    mcp.run()