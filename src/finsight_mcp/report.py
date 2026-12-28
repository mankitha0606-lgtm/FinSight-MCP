"""Ask the agent, check the answer against the tool results, and save a report."""
import asyncio
import json
import re
from datetime import datetime
from pathlib import Path

import agent
from safety import safe_markdown

QUESTION = "Summarise my spending for the latest month and list any unusual payments."
REPORTS = Path(__file__).parent / "reports"
METHOD_LABELS = {95.0, 5.0}  # "95% VaR" and "5% of days" are definitions, not results
VERDICT_WORDS = ["undervalued", "overvalued", "attractive", "favorabl", "superior",
                 "outstanding", "compelling", "stronger", "weaker", "recommend",
                 "strong", "stands out", "effective"]
CAUSE_PHRASES = ["driven by", "caused by", "due to", "because of", "as a result of",
                 "attributed to", "suggesting", "implies", "appears to reflect",
                 "rather than", "could indicate", "may be driving"]
NUMBER = r"\d[\d,]*(?:\.\d+)?"
# Figures worth checking: decimals, percentages, rupee amounts, and amounts in crore etc.
FIGURE = (r"\d[\d,]*\.\d+%?|\d+%|(?<=₹)\s?\d[\d,]*(?:\.\d+)?"
          r"|\d[\d,]*(?:\.\d+)?(?=\s*(?:crore|lakh|million|billion))")


def parse(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return text


def numbers_in(value) -> set:
    """Every number in a tool result, whether stored as a number or written in text."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return set().union(*[numbers_in(item) for item in value])
    if isinstance(value, bool):
        return set()
    if isinstance(value, (int, float)):
        return {abs(float(value))}
    if isinstance(value, str):
        return {float(n.replace(",", "")) for n in re.findall(NUMBER, value)}
    return set()


def strings_in(value):
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from strings_in(item)
    elif isinstance(value, str):
        yield value


def known_numbers(outputs: list) -> set:
    return set().union(*[numbers_in(parse(text)) for text in outputs])


def check_grounding(answer: str, outputs: list):
    """Check each figure in the answer against numbers found in the tool results."""
    known = known_numbers(outputs)
    items = dict.fromkeys(i.strip() for i in re.findall(FIGURE, answer))
    checked, unmatched = 0, []
    for item in items:
        number = float(item.rstrip("%").replace(",", ""))
        if number in METHOD_LABELS:
            continue
        checked += 1
        decimals = len(item.rstrip("%").split(".")[1]) if "." in item else 0
        if not any(round(k, decimals) == number for k in known):
            unmatched.append(item)
    return checked, unmatched


def normal(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def check_quotes(answer: str, outputs: list):
    """Every longer quotation in the answer must appear in the tool results."""
    evidence = normal(" ".join(strings_in([parse(t) for t in outputs])))
    quotes = re.findall(r'["“]([^"”]{30,}?)["”]', answer)
    return len(quotes), [q for q in quotes if normal(q) not in evidence]


def check_pages(answer: str, outputs: list):
    """Every page number cited in the answer must appear in the tool results."""
    known, cited = known_numbers(outputs), set()
    for match in re.finditer(r"\b[Pp]ages?\s+(\d+(?:\s*[/,&–-]\s*\d+)*)", answer):
        cited |= {int(n) for n in re.findall(r"\d+", match.group(1))}
    return len(cited), sorted(p for p in cited if float(p) not in known)


def cause_phrases(answer: str) -> list:
    return [p for p in CAUSE_PHRASES if p in answer.lower()]


def check_symbols(answer: str, outputs: list) -> list:
    """Dollar, euro or pound signs in the answer must appear in the tool results."""
    evidence = " ".join(strings_in([parse(t) for t in outputs]))
    return [s for s in sorted(set(re.findall(r"[$€£]", answer))) if s not in evidence]


def missing_amounts(question: str, results: list) -> list:
    """Rupee amounts in the question that no tool call received. A model can drop a zero from a
    target, and the answer then matches the evidence while answering a different question."""
    sent = numbers_in([args for _, args, _ in results])
    amounts = re.findall(r"(?:\bRs\.?|₹)\s?(\d[\d,]*)(?![\d,.]*\s*(?:lakh|crore|million))", question)
    return [a.rstrip(",") for a in amounts if float(a.replace(",", "")) not in sent]


def run_checks(answer: str, outputs: list) -> dict:
    """All automatic checks on an answer, as one dictionary."""
    checked, unmatched = check_grounding(answer, outputs)
    quotes, bad_quotes = check_quotes(answer, outputs)
    pages, bad_pages = check_pages(answer, outputs)
    return {
        "figures_checked": checked, "figures_unmatched": unmatched,
        "quotes": quotes, "quotes_unmatched": bad_quotes,
        "pages": pages, "pages_unmatched": bad_pages,
        "symbols_unmatched": check_symbols(answer, outputs),
        "cause_phrases": cause_phrases(answer),
        "verdict_words": [w for w in VERDICT_WORDS if re.search(w, answer, re.I)],
    }


def build_report(question: str, answer: str, results: list) -> str:
    c = run_checks(answer, [text for _, _, text in results])
    checked, unmatched = c["figures_checked"], c["figures_unmatched"]
    rate = f"{(checked - len(unmatched)) / checked:.0%}" if checked else "no figures to check"
    evidence = "\n".join(f"### {name} {args}\n```\n{text}\n```" for name, args, text in results)
    return (f"# FinSight report\nCreated: {datetime.now():%Y-%m-%d %H:%M}\n\n"
            f"**Question:** {question}\n\n## Answer\n{safe_markdown(answer)}\n\n"
            f"## Checks\n"
            f"- Figures found in evidence: {rate} ({checked} checked). "
            f"Not found: {', '.join(unmatched) or 'none'}\n"
            f"- Quotations found in evidence: {c['quotes'] - len(c['quotes_unmatched'])} of {c['quotes']}. "
            f"Not found: {'; '.join(q[:60] + '...' for q in c['quotes_unmatched']) or 'none'}\n"
            f"- Pages cited that appear in evidence: {c['pages'] - len(c['pages_unmatched'])} of {c['pages']}. "
            f"Not found: {', '.join(map(str, c['pages_unmatched'])) or 'none'}\n"
            f"- Currency symbols not found in evidence: {', '.join(c['symbols_unmatched']) or 'none'}\n"
            f"- Cause wording (each must be backed by evidence): {', '.join(c['cause_phrases']) or 'none'}\n"
            f"- Verdict words: {', '.join(c['verdict_words']) or 'none'}\n"
            f"- Amounts in the question that no tool received: "
            f"{', '.join(missing_amounts(question, results)) or 'none'}\n"
            "- These checks do not catch wrong wording, wrong table columns or missing context. "
            "Read the answer against the evidence.\n\n"
            f"## Evidence\n{evidence}\n\n"
            "Educational only, not financial advice.\n")


async def run_question(question: str, history=()):
    """Ask the agent one question. history is the earlier (question, answer) pairs of this chat.
    Returns (answer, tool results of this question only)."""
    agent.latest.tool_results.clear()  # results from an earlier question must not leak in
    answer = await agent.ask(question, history=history)
    return answer, list(agent.latest.tool_results)


async def main():
    answer, results = await run_question(QUESTION)
    report = build_report(QUESTION, answer, results)
    REPORTS.mkdir(exist_ok=True)
    path = REPORTS / f"report_{datetime.now():%Y%m%d_%H%M%S}.md"
    path.write_text(report, encoding="utf-8")
    print(report)
    print("Saved to", path)


if __name__ == "__main__":
    asyncio.run(main())