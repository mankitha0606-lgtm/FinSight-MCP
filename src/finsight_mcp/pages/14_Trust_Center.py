"""Trust Center: what the automatic checks found, and what they cannot find."""
import json
from pathlib import Path

import streamlit as st

import report
from safety import safe_markdown

EVALUATIONS = Path(__file__).resolve().parents[3] / "evaluation"
LABELS = {"figures_unmatched": "Figures not in evidence", "quotes_unmatched": "Quotations not in evidence",
          "pages_unmatched": "Pages not in evidence", "symbols_unmatched": "Currency symbols not in evidence",
          "cause_phrases": "Cause wording to review", "verdict_words": "Verdict words to review"}

st.set_page_config(page_title="FinSight - Trust Center", layout="wide")
st.title("Trust Center")
st.warning("Passing these checks does not prove an answer is correct. They cannot catch a wrong tool input "
           "they do not look for, a reversed comparison or a conclusion the data does not support.")

st.subheader("Answers in this session")
checked_answers, figures, found = [], 0, 0
for turn in st.session_state.get("turns", []):
    checks = report.run_checks(turn["answer"], [text for _, _, text in turn["results"]])
    flagged = {label: checks[key] for key, label in LABELS.items() if checks[key]}
    missing = report.missing_amounts(turn["question"], turn["results"])
    if missing:
        flagged["Amounts in your question that no tool received"] = missing
    if turn["results"]:
        figures += checks["figures_checked"]
        found += checks["figures_checked"] - len(checks["figures_unmatched"])
        status = "Review" if flagged else "No flags"
    else:
        status = "Not checked: no tool data"
    checked_answers.append((turn["question"], status, flagged))

if not checked_answers:
    st.info("Ask the Assistant a question, then come back to see its checks.")
else:
    first, second, third = st.columns(3)
    first.metric("Answers", len(checked_answers), border=True)
    second.metric("To review", sum(s == "Review" for _, s, _ in checked_answers), border=True)
    third.metric("Not checked", sum(s.startswith("Not") for _, s, _ in checked_answers), border=True)
    if figures:
        st.progress(found / figures, text=f"{found} of {figures} figures found in tool results")
    for question, status, flagged in reversed(checked_answers):
        color = "orange" if status == "Review" else "green" if status == "No flags" else "red"
        with st.container(border=True):
            st.markdown(f":{color}-badge[{status}] {safe_markdown(question)}")
            for label, items in flagged.items():
                st.caption(safe_markdown(f"{label}: {', '.join(str(i) for i in items)}"))

st.subheader("Latest evaluation run")
files = sorted(EVALUATIONS.glob("eval_*.json"))
if not files:
    st.info("No saved run. Create one with: uv run python src/finsight_mcp/evaluate.py")
else:
    try:
        rows = json.loads(files[-1].read_text(encoding="utf-8"))
        st.caption(f"From {files[-1].name}. Automatic scores only; correctness needs your manual review.")
        st.dataframe([{"Case": r["case"], "Right tool": "yes" if r["right_tool_called"] else "no",
                       "Figures found": f"{r['figures_checked'] - len(r['figures_unmatched'])}/{r['figures_checked']}",
                       "Flags": r["flags"], "Seconds": r["seconds"]} for r in rows], hide_index=True)
    except (ValueError, KeyError, TypeError):
        st.error("The latest evaluation file could not be read.")
