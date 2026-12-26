"""Multi-agent analyst debate."""
import streamlit as st

import storage
from debate import ANALYSTS, run_debate
from portfolio_server import load_holdings

st.set_page_config(page_title="FinSight - Analyst Debate", layout="wide")
st.title("Analyst Debate")
st.caption("Five analysts and a skeptic, all running on your local model. Ollama must be running.")

try:
    holdings = list(load_holdings())
except Exception as exc:
    st.error(str(exc))
    st.stop()
ticker = st.selectbox("Holding", holdings)
if st.button("Start debate", type="primary"):
    with st.status("Debating. This can take several minutes on a laptop.", expanded=True) as status:
        try:
            st.session_state.debate = run_debate(ticker, progress=st.write)
            status.update(label="Debate finished", state="complete", expanded=False)
        except Exception as exc:
            st.session_state.pop("debate", None)
            status.update(label="Debate failed", state="error")
            st.error(str(exc))

if "debate" not in st.session_state:
    past = storage.read("debates.json", [])
    if past:
        st.session_state.debate = past[-1]
data = st.session_state.get("debate")
if not data:
    st.stop()


def cite(ids: list):
    for i in ids:
        if i in data["evidence"]:
            st.text(f"[{i}] {data['evidence'][i]['text']}")


st.subheader(f"{data['ticker']} report")
st.caption(f"Run {data['at']} (UTC)")
st.write(data["summary_text"])
for item in data["missing"]:
    st.warning(f"Missing: {item}")
if data["disagreements"]:
    st.info("Bull and bear read the same evidence differently: "
            + "; ".join(f"{d['evidence_id']} ({', '.join(d['claims'])})" for d in data["disagreements"]))
for name, tab in zip(ANALYSTS, st.tabs(list(ANALYSTS))):
    with tab:
        mine = [c for c in data["claims"] if c["analyst"] == name]
        if not mine:
            st.write("No claim passed the evidence check.")
        for claim in mine:
            with st.container(border=True):
                badge = ":orange-badge[Challenged]" if claim["challenges"] else ":green-badge[Unchallenged]"
                st.markdown(f"**{claim['id']}** {badge}")
                st.text(claim["text"])
                for challenge in claim["challenges"]:
                    st.markdown("**Skeptic**")
                    st.text(challenge["reason"])
                with st.expander("Evidence"):
                    cite(claim["evidence_ids"])
                    for challenge in claim["challenges"]:
                        cite(challenge["evidence_ids"] + challenge["extra_ids"])
with st.expander(f"Rejected by the evidence check ({len(data['rejected'])})"):
    for row in data["rejected"]:
        st.text(f"{row['analyst']}: {row['text']}\n  Rejected: {row['reason']}")
with st.expander("All evidence"):
    cite(list(data["evidence"]))
st.caption(data["meaning"])
