"""Run a fixed set of questions and record how the checks score each answer.

    uv run python src/finsight_mcp/evaluate.py            # one run of each question
    uv run python src/finsight_mcp/evaluate.py --repeat 2 # also tests consistency

The automatic scores are NOT a measure of correctness. Fill in the manual column of the
saved table by reading each answer against its evidence.
"""
import argparse
import asyncio
import json
import time
from datetime import datetime
from pathlib import Path

import report

OUT = Path(__file__).resolve().parent.parent.parent / "evaluation"

# (name, question, tool the question should lead to)
CASES = [
    ("portfolio", "How is my portfolio allocated, and how risky is it over 1 year?", "portfolio_get_risk"),
    ("stress", "What happens to my portfolio if the market falls 10%, and which stock drives most of its risk?", "portfolio_stress_test"),
    ("peers", "How does INFY.NS compare with its peers on valuation and profitability?", "peers_compare_peers"),
    ("news", "What is the recent news sentiment for INFY.NS over the last 30 days?", "news_get_news_sentiment"),
    ("filings", "What does the annual report say about currency risk? Cite PDF page numbers.", "filings_search_filings"),
    ("claim", "Someone says INFY.NS returned 40% over the last year. Is that true?", "explain_check_return_claim"),
    ("move", "How did INFY.NS move on 2026-12-16 compared with the market and its peers?", "explain_explain_move"),
    ("signals", "Do the news and the price tell the same story for RELIANCE.NS over the last 30 days?", "signals_compare_news_and_price"),
]


def score_case(expected_tool: str, answer: str, results: list) -> dict:
    """Automatic scores for one answer."""
    checks = report.run_checks(answer, [text for _, _, text in results])
    flags = (len(checks["figures_unmatched"]) + len(checks["quotes_unmatched"])
             + len(checks["pages_unmatched"]) + len(checks["symbols_unmatched"])
             + len(checks["cause_phrases"]) + len(checks["verdict_words"]))
    return {
        "right_tool_called": any(name == expected_tool for name, _, _ in results),
        "tools_called": [name for name, _, _ in results],
        "figures_checked": checks["figures_checked"],
        "figures_unmatched": checks["figures_unmatched"],
        "flags": flags, "checks": checks,
    }


async def evaluate(repeat: int) -> list:
    rows = []
    for name, question, expected in CASES:
        answers = []
        for run in range(repeat):
            started = time.time()
            try:
                answer, results = await report.run_question(question)
                row = score_case(expected, answer, results)
                row["error"] = None
            except Exception as exc:  # a failed run is a result too
                answer, row = "", {"right_tool_called": False, "tools_called": [], "figures_checked": 0,
                                   "figures_unmatched": [], "flags": 0, "checks": {}, "error": repr(exc)}
            row.update(case=name, run=run + 1, seconds=round(time.time() - started), answer=answer)
            answers.append(answer)
            rows.append(row)
        if repeat > 1:
            for row in rows[-repeat:]:
                row["identical_across_runs"] = len(set(answers)) == 1
    return rows


def to_markdown(rows: list) -> str:
    lines = [f"# Evaluation run {datetime.now():%Y-%m-%d %H:%M}", "",
             "Automatic checks only. The last column must be filled in by reading each answer "
             "against its evidence.", "",
             "| Case | Run | Right tool | Figures matched | Flags | Identical runs | Seconds | Error | Manual review (correct? notes) |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        matched = f"{r['figures_checked'] - len(r['figures_unmatched'])}/{r['figures_checked']}"
        same = r.get("identical_across_runs", "n/a")
        lines.append(f"| {r['case']} | {r['run']} | {'yes' if r['right_tool_called'] else 'NO'} | {matched} "
                     f"| {r['flags']} | {same} | {r['seconds']} | {r['error'] or ''} |  |")
    called = sum(r["right_tool_called"] for r in rows)
    lines += ["", f"Right tool called in {called} of {len(rows)} runs."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=1, choices=[1, 2, 3])
    args = parser.parse_args()
    results = asyncio.run(evaluate(args.repeat))
    OUT.mkdir(exist_ok=True)
    stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
    (OUT / f"eval_{stamp}.md").write_text(to_markdown(results), encoding="utf-8")
    (OUT / f"eval_{stamp}.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    print(to_markdown(results))
    print("Saved to", OUT)