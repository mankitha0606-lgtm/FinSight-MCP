"""Run a fixed set of questions and record how the checks score each answer.

    uv run python src/finsight_mcp/evaluate.py            # one run of each question
    uv run python src/finsight_mcp/evaluate.py --repeat 2 # also tests consistency
    uv run python src/finsight_mcp/evaluate.py --label round2_after_fixes
    uv run python src/finsight_mcp/evaluate.py --clean    # delete earlier runs after this one

Every run is kept in its own folder unless you ask for --clean.

The automatic scores are NOT a measure of correctness. Open each report file listed in the
saved table, read the answer against its evidence, and fill in the manual column.
"""
import argparse
import asyncio
import json
import re
import shutil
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
    ("spending", "Summarise my spending for the latest month and list any unusual payments.", "expenses_summarize_expenses"),
    ("goal", "If I invest Rs 12000 a month for 15 years starting with Rs 100000, assuming 10% return and 15% volatility, how likely am I to reach Rs 5000000?", "goal_plan_goal"),
    ("tax", "What are my capital gains and indicative tax for the financial year 2025-26?", "tax_summarize_capital_gains"),
    ("data_quality", "How reliable is the data for INFY.NS?", "reliability_check_data_quality"),
    ("investigate", "Investigate this claim about INFY.NS: revenue rose 8% in the latest quarter.", "investigation_investigate_claim"),
]


def score_case(expected_tool: str, answer: str, results: list, question: str = "") -> dict:
    """Automatic scores for one answer."""
    checks = report.run_checks(answer, [text for _, _, text in results])
    checks["amounts_not_sent"] = report.missing_amounts(question, results)
    flags = (len(checks["figures_unmatched"]) + len(checks["quotes_unmatched"])
             + len(checks["pages_unmatched"]) + len(checks["symbols_unmatched"])
             + len(checks["cause_phrases"]) + len(checks["verdict_words"])
             + len(checks["amounts_not_sent"]))
    return {
        "right_tool_called": any(name == expected_tool for name, _, _ in results),
        "tools_called": [name for name, _, _ in results],
        "figures_checked": checks["figures_checked"],
        "figures_unmatched": checks["figures_unmatched"],
        "flags": flags, "checks": checks,
    }


async def evaluate(repeat: int, folder=None) -> list:
    rows = []
    for name, question, expected in CASES:
        answers = []
        for run in range(repeat):
            started = time.time()
            try:
                answer, results = await report.run_question(question)
                row = score_case(expected, answer, results, question)
                row["error"] = None
                if folder:  # one file per answer: the answer, the checks and the evidence
                    (folder / f"{name}_run{run + 1}.md").write_text(
                        report.build_report(question, answer, results), encoding="utf-8")
            except Exception as exc:  # a failed run is a result too
                answer, row = "", {"right_tool_called": False, "tools_called": [], "figures_checked": 0,
                                   "figures_unmatched": [], "flags": 0, "checks": {}, "error": repr(exc)}
            row.update(case=name, run=run + 1, seconds=round(time.time() - started), answer=answer,
                       file=f"{name}_run{run + 1}.md")
            answers.append(answer)
            rows.append(row)
        if repeat > 1:
            for row in rows[-repeat:]:
                row["identical_across_runs"] = len(set(answers)) == 1
    return rows


def clear_previous(out: Path, keep_stamp: str) -> int:
    """Delete what earlier runs left in the evaluation folder. Only items this script creates
    (run_* folders and eval_* tables) are touched, and the current run's items are kept."""
    removed = 0
    if not out.exists():
        return removed
    for item in out.iterdir():
        if keep_stamp in item.name:
            continue
        if item.is_dir() and item.name.startswith("run_"):
            shutil.rmtree(item)
            removed += 1
        elif item.is_file() and item.name.startswith("eval_") and item.suffix in {".md", ".json"}:
            item.unlink()
            removed += 1
    return removed


def clean_label(label: str) -> str:
    """A label that is safe to use in a file name: letters, digits, dash and underscore."""
    return re.sub(r"[^A-Za-z0-9_-]", "", label)[:40]


def to_markdown(rows: list) -> str:
    lines = [f"# Evaluation run {datetime.now():%Y-%m-%d %H:%M}", "",
             "Automatic checks only. The last column must be filled in by reading each answer "
             "against its evidence.", "",
             "| Case | Run | Right tool | Figures matched | Flags | Identical runs | Seconds | Error | Report file | Manual review (correct? notes) |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        matched = f"{r['figures_checked'] - len(r['figures_unmatched'])}/{r['figures_checked']}"
        same = r.get("identical_across_runs", "n/a")
        lines.append(f"| {r['case']} | {r['run']} | {'yes' if r['right_tool_called'] else 'NO'} | {matched} "
                     f"| {r['flags']} | {same} | {r['seconds']} | {r['error'] or ''} | {r['file']} |  |")
    called = sum(r["right_tool_called"] for r in rows)
    lines += ["", f"Right tool called in {called} of {len(rows)} runs."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=1, choices=[1, 2, 3])
    parser.add_argument("--label", default="", help="name for this run, e.g. round1_before_fixes")
    parser.add_argument("--clean", action="store_true",
                        help="after this run, delete the results of all earlier runs")
    parser.add_argument("--only", default="", help="comma-separated case names, e.g. stress,portfolio")
    args = parser.parse_args()
    if args.only:
        wanted = {n.strip() for n in args.only.split(",")}
        unknown = wanted - {name for name, _, _ in CASES}
        if unknown:
            raise SystemExit(f"Unknown case(s): {', '.join(sorted(unknown))}")
        CASES[:] = [c for c in CASES if c[0] in wanted]
    stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
    label = clean_label(args.label)
    name = f"{stamp}_{label}" if label else stamp
    folder = OUT / f"run_{name}"
    folder.mkdir(parents=True, exist_ok=True)
    results = asyncio.run(evaluate(args.repeat, folder))
    (OUT / f"eval_{name}.md").write_text(to_markdown(results), encoding="utf-8")
    (OUT / f"eval_{name}.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    print(to_markdown(results))
    print("Table:", OUT / f"eval_{name}.md")
    print("One report per answer:", folder)
    if args.clean:
        removed = clear_previous(OUT, stamp)
        print(f"Removed {removed} item(s) from earlier runs.")