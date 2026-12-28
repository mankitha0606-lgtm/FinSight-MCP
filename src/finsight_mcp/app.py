"""FinSight web interface.   uv run streamlit run src/finsight_mcp/app.py"""
import asyncio

import streamlit as st

import agent
import report
from safety import safe_markdown

EXAMPLES = {
    "Portfolio risk": "How is my portfolio allocated, and how risky is it over 1 year?",
    "Stress test": "What happens to my portfolio if the market falls 10%, and which stock drives most of its risk?",
    "Peer comparison": "How does INFY.NS compare with its peers on valuation and profitability?",
    "News sentiment": "What is the recent news sentiment for INFY.NS over the last 30 days?",
    "Annual report": "What does the annual report say about currency risk? Cite PDF page numbers.",
    "Check a claim": "Someone says INFY.NS returned 40% over the last year. Is that true?",
    "Why did it move?": "How did INFY.NS move on 2026-12-16 compared with the market and its peers?",
    "News vs price": "Do the news and the price tell the same story for RELIANCE.NS over the last 30 days?",
    "My spending": "Summarise my spending for the latest month and list any unusual payments.",
    "Savings goal": "If I invest Rs 12000 a month for 15 years starting with Rs 100000, assuming 10% return and 15% volatility, how likely am I to reach Rs 5000000?",
    "Capital gains (indicative)": "What are my capital gains and indicative tax for the financial year 2025-26?",
    "Market regime": "Is the market calm or turbulent right now, and how has my portfolio behaved in each kind of market?",
    "Volatility outlook": "What is the expected volatility of my portfolio over the next 5 trading days?",
    "Data reliability": "How reliable is the data for INFY.NS?",
    "Investigate a revenue claim": "Investigate this claim about INFY.NS: revenue rose 8% in the latest quarter.",
}

st.set_page_config(page_title="FinSight", layout="wide")
st.title("FinSight")
st.caption("Read-only and educational, not financial advice. Numbers come from tools, "
           "and the checks below compare the answer with the tool results.")

choice = st.selectbox("Example questions", ["Write my own"] + list(EXAMPLES))
question = st.text_area("Question", value=EXAMPLES.get(choice, ""), height=90, key=f"question_{choice}")

if st.button("Ask", type="primary", disabled=not question.strip()):
    with st.spinner("Working. A local model can take a minute or two..."):
        try:
            answer, results = asyncio.run(report.run_question(question.strip()))
        except Exception as exc:
            st.error(f"Something went wrong: {exc}")
            st.stop()
    outputs = [text for _, _, text in results]
    checks = report.run_checks(answer, outputs)

    stats = agent.latest.stats
    if stats:
        st.caption(f"Took {stats.get('total', '?')} s: tool start-up {stats.get('startup', '?')} s, "
                   f"{stats.get('tools', '?')} tools from {', '.join(stats.get('servers', []))}.")
    st.subheader("Answer")
    st.markdown(safe_markdown(answer))  # no links or images: outside text can influence the model

    st.subheader("Checks")
    matched = checks["figures_checked"] - len(checks["figures_unmatched"])
    cols = st.columns(3)
    cols[0].metric("Figures found in evidence", f"{matched} of {checks['figures_checked']}")
    cols[1].metric("Quotations found", f"{checks['quotes'] - len(checks['quotes_unmatched'])} of {checks['quotes']}")
    cols[2].metric("Cited pages found", f"{checks['pages'] - len(checks['pages_unmatched'])} of {checks['pages']}")
    problems = {
        "Figures not in evidence": checks["figures_unmatched"],
        "Amounts in your question that no tool received": report.missing_amounts(question.strip(), results),
        "Quotations not in evidence": checks["quotes_unmatched"],
        "Pages not in evidence": checks["pages_unmatched"],
        "Currency symbols not in evidence": checks["symbols_unmatched"],
        "Cause wording to review": checks["cause_phrases"],
        "Verdict words to review": checks["verdict_words"],
    }
    flagged = {label: items for label, items in problems.items() if items}
    if flagged:
        for label, items in flagged.items():
            st.warning(safe_markdown(f"{label}: {', '.join(str(i) for i in items)}"))
    else:
        st.success("No automatic flags.")
    st.info("These checks do not catch wrong wording, reversed comparisons or missing context. "
            "Read the answer against the evidence.")

    with st.expander(f"Evidence: {len(results)} tool call(s)"):
        for name, args, text in results:
            st.markdown(f"**{name}**")
            st.text(args)  # chosen by the model, so shown as plain text
            st.code(text, language="json")

    st.download_button("Download report", report.build_report(question.strip(), answer, results),
                       file_name="finsight_report.md", mime="text/markdown")