"""Choose which MCP servers to start for a question, using plain keywords (no model involved).

Every server is a separate Python process, and every tool adds its description to the model's
prompt. Starting only the servers a question needs saves memory, start-up time and prompt size.
"""

ROUTES = {
    "market": ["price", "closing"],
    "analytics": ["value at risk", "correlation", "sharpe", "how risky is"],
    "portfolio": ["portfolio", "holdings", "allocat", "stress test"],
    "peers": ["peer", "valuation", "profitab"],
    "news": ["news", "headline", "sentiment"],
    "filings": ["annual report", "filing", "pdf"],
    "explain": ["returned", "is that true", " move", "moved", "why did", "big move", "claim"],
    "signals": ["same story", "news and the price", "news and price"],
    "expenses": ["spending", "expense", "spent", "payment", "budget", "month-end", "bank"],
    "goal": ["invest", "sip", "savings goal", "how likely"],
    "tax": ["tax", "capital gain"],
    "forecast": ["forecast", "expected volatility"],
    "regime": ["regime", "calm", "turbulent"],
    "reliability": ["data quality", "reliab", "trust the data", "stale"],
    "investigation": ["investigat", "fact check", "claim", "revenue", "net profit", "net income"],
}


def select_servers(question: str, available: dict, earlier=()) -> dict:
    """The subset of `available` (name -> config) whose keywords appear in the question.
    A follow-up such as "and TCS?" has no keyword of its own, so then the newest earlier question
    that has one decides. If nothing matches, return everything: slower, but never leaves the model
    without tools."""
    for asked in [question, *reversed(list(earlier))]:
        text = " " + asked.lower()
        chosen = {name: config for name, config in available.items()
                  if any(word in text for word in ROUTES.get(name, []))}
        if chosen:
            return chosen
    return dict(available)