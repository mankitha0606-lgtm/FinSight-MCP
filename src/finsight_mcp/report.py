"""Ask the agent, check the answer against the tool results, and save a report."""
import asyncio
import json
import re
from datetime import datetime
from pathlib import Path

import agent

QUESTION = "What does the annual report say about currency risk? Cite PDF page numbers."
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


def build_report(question: str, answer: str, results: list) -> str:
    outputs = [text for _, _, text in results]
    checked, unmatched = check_grounding(answer, outputs)
    rate = f"{(checked - len(unmatched)) / checked:.0%}" if checked else "no figures to check"
    quotes, bad_quotes = check_quotes(answer, outputs)
    pages, bad_pages = check_pages(answer, outputs)
    bad_symbols = check_symbols(answer, outputs)
    flagged = [w for w in VERDICT_WORDS if re.search(w, answer, re.I)]
    evidence = "\n".join(f"### {name} {args}\n```\n{text}\n```" for name, args, text in results)
    return (f"# FinSight report\nCreated: {datetime.now():%Y-%m-%d %H:%M}\n\n"
            f"**Question:** {question}\n\n## Answer\n{answer}\n\n"
            f"## Checks\n"
            f"- Figures found in evidence: {rate} ({checked} checked). "
            f"Not found: {', '.join(unmatched) or 'none'}\n"
            f"- Quotations found in evidence: {quotes - len(bad_quotes)} of {quotes}. "
            f"Not found: {'; '.join(q[:60] + '...' for q in bad_quotes) or 'none'}\n"
            f"- Pages cited that appear in evidence: {pages - len(bad_pages)} of {pages}. "
            f"Not found: {', '.join(map(str, bad_pages)) or 'none'}\n"
            f"- Currency symbols not found in evidence: {', '.join(bad_symbols) or 'none'}\n"
            f"- Cause wording (each must be backed by evidence): {', '.join(cause_phrases(answer)) or 'none'}\n"
            f"- Verdict words: {', '.join(flagged) or 'none'}\n"
            "- These checks do not catch wrong wording, wrong table columns or missing context. "
            "Read the answer against the evidence.\n\n"
            f"## Evidence\n{evidence}\n\n"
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