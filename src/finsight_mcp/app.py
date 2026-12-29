"""FinSight web interface.   uv run streamlit run src/finsight_mcp/app.py"""
import asyncio
from pathlib import Path

import streamlit as st

import agent
import report
import ui
import viz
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
    "Risk drivers": "What is driving the risk in my portfolio?",
}

CARDS = [  # title, short quote, icon, question
    ("Portfolio risk", "How risky is my portfolio?", ":material/pie_chart:", EXAMPLES["Portfolio risk"]),
    ("Compare companies", "How does INFY compare with its peers?", ":material/compare_arrows:",
     EXAMPLES["Peer comparison"]),
    ("Annual report", "What does it say about currency risk?", ":material/description:",
     EXAMPLES["Annual report"]),
]


def ask_later(question: str):
    st.session_state.pending = question


def new_chat():
    st.session_state.turns = []


def show_welcome():
    ui.hero(agent.MODEL)
    with st.container(key="cards"):
        columns = st.columns(len(CARDS))
        for column, (title, quote, icon, question) in zip(columns, CARDS):
            column.button(f"{icon} **{title}**  \n“{quote}”", width="stretch",
                          on_click=ask_later, args=(question,))
    with st.expander("More examples"):
        columns = st.columns(2)
        for number, (name, question) in enumerate(EXAMPLES.items()):
            columns[number % 2].button(name, key=f"example_{number}", help=question, width="stretch",
                                       on_click=ask_later, args=(question,))


def show_turn(number: int, turn: dict):
    question, answer, results, stats = turn["question"], turn["answer"], turn["results"], turn["stats"]
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(safe_markdown(question))
    with st.chat_message("assistant", avatar=":material/insights:"):
        st.markdown(safe_markdown(answer))  # no links or images: outside text can influence the model
        viz.show_results(results, f"turn{number}")
        if not results:
            failed = any(" failed after " in line for line in turn["steps"])
            reason = "A tool call failed (see Steps)" if failed else "No tool was called"
            st.warning(f"{reason}, so this answer is not checked against any data.")
        if stats:
            count_of_tools = stats.get('tools', '?')
            st.caption(f"Took {stats.get('total', '?')} s: tool start-up {stats.get('startup', '?')} s, "
                       f"{count_of_tools} tool{'' if count_of_tools == 1 else 's'} from "
                       f"{', '.join(stats.get('servers', []))}.")

        checks = report.run_checks(answer, [text for _, _, text in results])
        problems = {
            "Figures not in evidence": checks["figures_unmatched"],
            "Amounts in your question that no tool received": report.missing_amounts(question, results),
            "Quotations not in evidence": checks["quotes_unmatched"],
            "Pages not in evidence": checks["pages_unmatched"],
            "Currency symbols not in evidence": checks["symbols_unmatched"],
            "Cause wording to review": checks["cause_phrases"],
            "Verdict words to review": checks["verdict_words"],
        }
        flagged = {label: items for label, items in problems.items() if items}
        count = sum(len(items) for items in flagged.values())

        check_tab, evidence_tab, steps_tab, report_tab = st.tabs(
            [f"Checks ({count} to review)" if count else "Checks",
             f"Evidence ({len(results)})", "Steps", "Report"])
        with check_tab:
            columns = st.columns(3)
            matched = checks["figures_checked"] - len(checks["figures_unmatched"])
            columns[0].metric("Figures found", f"{matched} of {checks['figures_checked']}")
            columns[1].metric("Quotations found",
                              f"{checks['quotes'] - len(checks['quotes_unmatched'])} of {checks['quotes']}"
                              if checks["quotes"] else "None")
            columns[2].metric("Cited pages found",
                              f"{checks['pages'] - len(checks['pages_unmatched'])} of {checks['pages']}"
                              if checks["pages"] else "None")
            for label, items in flagged.items():
                st.warning(safe_markdown(f"{label}: {', '.join(str(i) for i in items)}"))
            if not results:
                st.info("Nothing to check against: no tool returned data.")
            elif not flagged:
                st.success("No automatic flags.")
            st.info("These checks do not catch wrong wording, reversed comparisons or missing context. "
                    "Read the answer against the evidence.")
        with evidence_tab:
            viz.evidence(results)
        with steps_tab:
            st.text("\n".join(turn["steps"]))
        with report_tab:
            st.download_button("Download report", report.build_report(question, answer, results),
                               file_name="finsight_report.md", mime="text/markdown",
                               key=f"download_{number}", on_click="ignore")
            st.caption("Copy the answer with the button on the box below.")
            st.code(safe_markdown(answer), language=None, wrap_lines=True)


def run(question: str, turns: list):
    """Ask the question, showing each real step as it happens, then keep the result."""
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(safe_markdown(question))
    with st.chat_message("assistant", avatar=":material/insights:"):
        steps = []
        status = st.status("Working. A local model can take a minute or two...", expanded=True)

        def on_step(text):
            steps.append(text)
            status.text(text)

        agent.latest.stats.clear()
        agent.latest.on_step = on_step
        try:
            history = [(turn["question"], turn["answer"]) for turn in turns]
            answer, results = asyncio.run(report.run_question(question, history))
        except Exception as exc:
            status.update(label="Something went wrong", state="error")
            st.error(safe_markdown(f"Something went wrong: {exc}"))
            st.stop()
        finally:
            agent.latest.on_step = None
    turns.append({"question": question, "answer": answer, "results": results,
                  "stats": dict(agent.latest.stats), "steps": steps})
    st.rerun()


def ask_from_landing():
    ask_later(st.session_state.landing_input)


def assistant():
    """The chat page. An empty chat shows the landing panel with its own input box."""
    turns = st.session_state.setdefault("turns", [])
    pending = st.session_state.pop("pending", None)

    if not turns and not pending:
        with st.container(key="landing"):
            show_welcome()
            st.chat_input("Ask about your finances...", key="landing_input", on_submit=ask_from_landing)
        return

    prompt = st.chat_input("Ask about your finances") or pending
    for number, turn in enumerate(turns):
        show_turn(number, turn)
    if prompt and prompt.strip():
        run(prompt.strip(), turns)


def page(file: str, title: str, icon: str):
    return st.Page(f"pages/{file}.py", title=title, icon=f":material/{icon}:")


PAGES = {  # sidebar heading: its pages
    "": [page("0_Overview", "Overview", "dashboard"),
         st.Page(assistant, title="Assistant", icon=":material/chat:", default=True)],
    "Portfolio": [page("3_Hidden_Exposure", "Hidden exposure", "hub"),
                  page("7_Liquidity_Risk", "Liquidity risk", "water_drop"),
                  page("4_Event_Simulator", "Event simulator", "science"),
                  page("9_Contagion", "Contagion", "share")],
    "Research": [page("5_Claim_Investigation", "Claim investigation", "search"),
                 page("6_Earnings_Surprise", "Earnings surprise", "trending_up"),
                 page("10_Analyst_Debate", "Analyst debate", "forum"),
                 page("12_India_Market", "India market", "public")],
    "Monitoring": [page("2_Thesis_Monitor", "Thesis monitor", "fact_check"),
                   page("11_Monitoring", "Change monitor", "notifications"),
                   page("8_Decision_Journal", "Decision journal", "book")],
    "Trust": [page("14_Trust_Center", "Trust Center", "verified_user"),
              page("13_MCP_Activity", "MCP activity", "timeline"),
              page("1_Data_Reliability", "Data reliability", "verified")],
}

st.set_page_config(page_title="FinSight", page_icon=":material/insights:", layout="centered")
ui.style()  # applies to every page
st.logo(str(Path(__file__).parent / "logo.svg"), size="large")
navigation = st.navigation(PAGES, position="hidden")  # the sidebar is drawn below instead
chat_page = PAGES[""][1]

with st.sidebar:
    with st.container(key="newchat"):
        if st.button("New chat", icon=":material/add_comment:", width="stretch"):
            new_chat()
            st.switch_page(chat_page)

    st.markdown(":material/history: **Recent**")
    with st.container(key="recent"):
        recent = st.session_state.get("turns", [])[-5:]
        if not recent:
            st.caption("No questions yet")
        for turn in reversed(recent):
            asked = turn["question"]
            st.caption(safe_markdown(asked if len(asked) <= 34 else asked[:33].rstrip() + "…"))

    for heading, pages in PAGES.items():
        if heading:
            is_open = navigation.title in [item.title for item in pages]
            with st.expander(heading, expanded=is_open):
                for item in pages:
                    st.page_link(item)
        else:
            for item in pages:
                st.page_link(item)
    st.caption("Read-only and educational, not financial advice.")

navigation.run()
