"""MCP server: do the news and the price tell the same story? Every judgement is made in code."""
from datetime import date, datetime, timedelta

from fastmcp import FastMCP

from explain_server import closed_prices, pct_change
from news_server import fetch_headlines, is_recent, mentions_company, score_titles, summarize

mcp = FastMCP("signals")
MIN_HEADLINES = 3      # fewer headlines than this is not enough to judge sentiment
MIN_SENTIMENT = 0.2    # average net score closer to zero than this is "no clear lean"
MIN_PRICE_MOVE = 3.0   # a price change smaller than this (in %) is "no clear trend"


def assess(count: int, avg_net, price_move: float):
    """Return (status, sentence). All the thresholds are above, so results are reproducible."""
    if count < MIN_HEADLINES:
        return ("insufficient_evidence",
                f"Only {count} headline(s) named the company; at least {MIN_HEADLINES} are needed.")
    if abs(avg_net) < MIN_SENTIMENT:
        return "no_clear_signal", "The headlines do not lean clearly positive or negative."
    if abs(price_move) < MIN_PRICE_MOVE:
        return "no_clear_signal", f"The price moved only {price_move}%, which is not a clear trend."
    lean = "positive" if avg_net > 0 else "negative"
    went = "rose" if price_move > 0 else "fell"
    agree = (avg_net > 0) == (price_move > 0)
    if agree:
        return "agree", f"Headlines lean {lean} and the price {went} {abs(price_move)}%."
    return "disagree", f"Headlines lean {lean}, but the price {went} {abs(price_move)}%."


@mcp.tool
def compare_news_and_price(ticker: str, days: int = 30) -> dict:
    """Check whether recent news sentiment and the price trend point the same way."""
    if not 7 <= days <= 30:
        raise ValueError("days must be between 7 and 30")
    ticker = ticker.strip().upper()
    window_start = str(date.today() - timedelta(days=days))
    prices = {d: p for d, p in closed_prices(ticker, "3mo").items() if d >= window_start}
    if len(prices) < 5:
        raise ValueError("Not enough completed trading days in that window")

    found = [h for h in fetch_headlines(ticker, 20)
             if is_recent(h["published"], days) and mentions_company(h["title"], ticker)][:10]
    rows = [{**h, **s} for h, s in zip(found, score_titles([h["title"] for h in found]))] if found else []

    # Measure the price over the same span as the headlines: from the close before the
    # earliest headline to the last close. Otherwise a month of price is compared with a week of news.
    days_list = sorted(prices)
    first = days_list[0]
    earliest = None
    if rows:
        earliest = min(datetime.fromisoformat(r["published"].replace("Z", "+00:00")).date() for r in rows)
        before = [d for d in days_list if d < str(earliest)]
        first = before[-1] if before else days_list[0]
    last = days_list[-1]
    price_move = pct_change(prices[first], prices[last])
    summary = summarize(rows)
    avg_net = summary.get("average_net_score", 0.0)
    status, sentence = assess(len(rows), avg_net, price_move)
    return {
        "ticker": ticker, "days": days, "price_start_date": first, "price_end_date": last,
        "price_change_pct": price_move,
        "headlines_span": None if not rows else f"{earliest} to {max(r['published'][:10] for r in rows)}",
        "headline_count": len(rows),
        "average_net_score": avg_net if len(rows) >= MIN_HEADLINES else None,
        "status": status, "summary_text": sentence,
        "rules": f"Needs at least {MIN_HEADLINES} headlines, an average net score beyond "
                 f"+/-{MIN_SENTIMENT}, and a price change beyond +/-{MIN_PRICE_MOVE}%.",
        "headlines": [{k: r[k] for k in ("title", "published", "sentiment", "net_score")} for r in rows],
        "meaning": "The price change is measured over the same span as the headlines. A disagreement is a reason to look closer, not proof that either signal is "
                   "wrong. Sentiment is FinBERT's reading of headlines only. Headlines can lag or "
                   "lead the price. Do not state a cause.",
    }


if __name__ == "__main__":
    mcp.run()