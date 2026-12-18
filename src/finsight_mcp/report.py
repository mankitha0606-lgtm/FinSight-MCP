"""Ask the agent, check the numbers in its answer, and save a report."""
import asyncio
import json
import re
from datetime import datetime
from pathlib import Path

import agent

QUESTION = "How does INFY.NS compare with its peers on valuation and profitability?"
REPORTS = Path(__file__).parent / "reports"
METHOD_LABELS = {95.0, 5.0}  # "95% VaR" and "5% of days" are definitions, not results
VERDICT_WORDS = ["undervalued", "overvalued", "attractive", "favorabl", "superior",
                 "outstanding", "compelling", "stronger", "weaker", "recommend","strong", "stands out", "effective"]


def numbers_in(value) -> set:
    """All numeric values inside a tool result."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return set().union(*[numbers_in(item) for item in value])
    return {abs(float(value))} if isinstance(value, (int, float)) else set()


def check_grounding(answer: str, outputs: list):
    """Check every percentage or decimal in the answer against the tool results."""
    known = set().union(*[numbers_in(json.loads(text)) for text in outputs])
    found = re.findall(r"\d[\d,]*\.\d+%?|\d+%", answer)
    checked, unmatched = 0, []
    for item in found:
        number = float(item.rstrip("%").replace(",", ""))
        if number in METHOD_LABELS:
            continue
        checked += 1
        decimals = len(item.rstrip("%").split(".")[1]) if "." in item else 0
        if not any(round(k, decimals) == number for k in known):
            unmatched.append(item)
    return checked, unmatched


def build_report(question: str, answer: str, results: list) -> str:
    checked, unmatched = check_grounding(answer, [text for _, _, text in results])
    flagged = [w for w in VERDICT_WORDS if re.search(w, answer, re.I)]
    rate = f"{(checked - len(unmatched)) / checked:.0%}" if checked else "no numbers to check"
    evidence = "\n".join(f"### {name} {args}\n```\n{text}\n```" for name, args, text in results)
    return (f"# FinSight report\nCreated: {datetime.now():%Y-%m-%d %H:%M}\n\n"
            f"**Question:** {question}\n\n## Answer\n{answer}\n\n"
            f"## Grounding check\nRate: {rate} ({checked} numbers checked)\n"
            f"Unmatched: {', '.join(unmatched) or 'none'}\n\n"
            f"Verdict words: {', '.join(flagged) or 'none'}\n\n"
            f"## Evidence (price data from Yahoo Finance)\n{evidence}\n\n"
            "Educational only, not financial advice.\n")


async def main():
    answer = await agent.ask(QUESTION)
    report = build_report(QUESTION, answer, agent.TOOL_RESULTS)
    REPORTS.mkdir(exist_ok=True)
    path = REPORTS / f"report_{datetime.now():%Y%m%d_%H%M%S}.md"
    path.write_text(report, encoding="utf-8")
    print(report)
    print("Saved to", path)


if __name__ == "__main__":
    asyncio.run(main())