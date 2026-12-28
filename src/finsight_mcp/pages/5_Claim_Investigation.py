"""Claim investigation."""
import streamlit as st

from mcp_client import call_tool
from safety import safe_markdown, safe_url

VERDICTS = {"matches_reported_figure": ("green", "Matches a reported figure"),
            "differs_from_reported_figures": ("orange", "Differs from reported figures"),
            "cannot_confirm": ("gray", "Cannot confirm"),
            "not_checkable": ("gray", "Not checkable")}

st.set_page_config(page_title="FinSight - Claim Investigation", layout="wide")
st.title("Claim Investigation")
st.caption("Check a number you read somewhere against reported figures, other headlines and your filings.")


def plain(text: str) -> str:
    """Third-party text shown as text, never as Markdown."""
    return text.replace("\\", "").replace("[", "(").replace("]", ")").replace("*", "").replace("$", "\\$")


ticker = st.text_input("Ticker", value="INFY.NS").strip().upper()
if st.button("Find claims in recent headlines", disabled=not ticker):
    try:
        st.session_state.claims = call_tool("investigation", "find_claims", {"ticker": ticker})
    except Exception as exc:
        st.error(str(exc))

found = st.session_state.get("claims")
if found and found["ticker"] == ticker:
    if not found["claims"]:
        st.info("No recent headlines about this company contain a number.")
    for index, item in enumerate(found["claims"]):
        left, right = st.columns([5, 1], vertical_alignment="center")
        note = "can be checked" if item["checkable"] else "cannot be checked automatically"
        left.markdown(f"{plain(item['title'])}  \n:gray[{safe_markdown(item['source'])}, {(item['published'] or '')[:10]}, {note}]")
        if right.button("Use", key=f"use_{index}"):
            st.session_state.claim_text = item["title"]

claim = st.text_area("Claim", key="claim_text", max_chars=300, placeholder="Infosys revenue rose 8% this quarter")
if st.button("Investigate", type="primary", disabled=not (ticker and claim.strip())):
    with st.spinner("Collecting evidence..."):
        try:
            st.session_state.investigation = call_tool("investigation", "investigate_claim",
                                                       {"ticker": ticker, "claim": claim})
        except Exception as exc:
            st.session_state.pop("investigation", None)
            st.error(str(exc))

report = st.session_state.get("investigation")
if report:
    color, label = VERDICTS[report["verdict"]]
    st.subheader(f"{report['ticker']}  :{color}-badge[{label}]")
    st.markdown(f"> {plain(report['claim'])}")
    st.write(report["reason"])
    for problem in report["problems"]:
        st.warning(problem)
    if report["figures"]:
        st.markdown("**Reported year-on-year change**")
        st.dataframe(report["figures"], hide_index=True)

    st.markdown("**Related headlines, oldest first**")
    lines = []
    for headline in report["related_headlines"]:
        link = safe_url(headline["link"])
        title = plain(headline["title"])
        text = f"[{title}]({link})" if link else title
        flag = " :orange-badge[different number]" if headline["conflicts"] else ""
        lines.append(f"- {text} - {safe_markdown(headline['source'])}, {(headline['published'] or '')[:10]}{flag}")
    st.markdown("\n".join(lines) or "None found.")

    st.markdown("**Filing excerpts (keyword matches, not a judgement)**")
    if not report["filing_excerpts"]:
        st.write("No filing for this company matched.")
    for hit in report["filing_excerpts"]:
        with st.expander(f"{hit['filing']}, PDF page {hit['pdf_page']}"):
            st.text(hit["excerpt"])
    st.caption(f"{report['meaning']} Checked {report['checked_at']} (UTC).")

    body = [f"# Investigation: {report['ticker']}", "", f"Claim: {plain(report['claim'])}", "",
            f"Result: {label}. {report['reason']}", "", "## Figures"]
    body += [f"- {f['period_end']}: {f['yoy_growth_pct']:+}%" for f in report["figures"]] or ["- None"]
    body += ["", "## Headlines", *(lines or ["- None"]), "", "## Filing excerpts"]
    body += [f"- {h['filing']}, PDF page {h['pdf_page']}" for h in report["filing_excerpts"]] or ["- None"]
    body += ["", report["meaning"], f"Checked {report['checked_at']} (UTC)."]
    st.download_button("Download report", "\n".join(body), f"{report['ticker']}_investigation.md")
