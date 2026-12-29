"""Look of the app. Only fixed or escaped text goes through unsafe_allow_html, never outside text."""
from html import escape

import streamlit as st

CSS = """<style>
[data-testid="stAppViewContainer"] { background:
  radial-gradient(900px 500px at 75% -10%, rgba(124,92,255,.28), transparent 70%),
  radial-gradient(700px 420px at 0% 100%, rgba(168,85,247,.16), transparent 70%), #0B0F1F; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stBottom"] > div, [data-testid="stBottomBlockContainer"] { background: #0B0F1F; }
[data-testid="stChatMessage"], [data-testid="stExpander"] details {
  background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.08); border-radius: 16px; }
[data-testid="stChatMessage"] { padding: 1rem 1.1rem; }
[data-testid="stMetric"], [data-testid="stForm"] {
  background: rgba(255,255,255,.035); border-radius: 16px; padding: .8rem 1rem; }
[data-testid="stDataFrame"], [data-testid="stPlotlyChart"] { border-radius: 16px; overflow: hidden; }
h1 { letter-spacing: -.02em; }

/* landing panel */
[data-testid="stMainBlockContainer"]:has(.st-key-landing) { max-width: 980px; padding-top: 3rem; }
.st-key-landing { border: 1px solid rgba(255,255,255,.12); border-radius: 28px; padding: 1.3rem 1.6rem 1.6rem;
  background: radial-gradient(620px 300px at 50% 40%, rgba(124,92,255,.22), transparent 70%), rgba(12,14,30,.75);
  box-shadow: 0 30px 80px rgba(0,0,0,.45); }
.model-pill { display: inline-block; padding: .35rem .95rem; border-radius: 999px; font-size: .85rem;
  border: 1px solid rgba(255,255,255,.16); background: rgba(255,255,255,.04); }
.orb { width: 70px; height: 70px; margin: 1.6rem auto 1rem; border-radius: 50%;
  background: radial-gradient(circle at 32% 28%, #fff, #C4B5FD 16%, #7C5CFF 46%, #1E1B4B 82%);
  box-shadow: 0 0 40px rgba(124,92,255,.65); }
.hero { text-align: center; padding-bottom: 1rem; }
.hero h1 { font-size: clamp(1.6rem, 3.2vw, 2.4rem) !important; font-weight: 600; text-wrap: balance; }
.hero p { color: #B4BCD8; }
.st-key-cards button { min-height: 7.5rem; justify-content: flex-start; text-align: left;
  padding: 1rem 1.1rem; border-radius: 20px; border: 1px solid rgba(196,181,253,.22);
  background: linear-gradient(150deg, rgba(124,92,255,.22), rgba(255,255,255,.03));
  transition: transform .15s, border-color .15s; }
.st-key-cards button:hover { transform: translateY(-2px); border-color: #A78BFA; }
.st-key-cards button * { white-space: normal !important; overflow: visible !important;
  text-overflow: clip !important; }
.st-key-cards button { align-items: flex-start; }
.st-key-cards button > div { width: 100%; justify-content: flex-start; }
.st-key-cards button p { text-align: left; line-height: 1.7; }
.st-key-landing [data-testid="stChatInput"] div:has(> [data-testid="stChatInputSubmitButton"]) {
  align-self: flex-end; margin-top: auto; }
.st-key-landing [data-testid="stChatInput"] > div { min-height: 7rem; border-radius: 22px;
  background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.14); align-items: flex-end; }
[data-testid="stChatInputSubmitButton"] { background: #5B21B6; border-radius: 50%; }

/* sidebar */
.st-key-newchat button { min-height: 2.9rem; border-radius: 14px; border-color: rgba(167,139,250,.35);
  background: linear-gradient(90deg, rgba(124,92,255,.45), rgba(76,29,149,.45)); }
.st-key-recent { border-left: 1px solid rgba(255,255,255,.16); padding-left: .9rem; }
</style>"""


def style():
    st.markdown(CSS, unsafe_allow_html=True)


def hero(model: str):
    st.markdown(f"""<span class="model-pill">{escape(model)} · runs locally</span>
<div class="hero"><div class="orb"></div><h1>Welcome to your financial co-pilot</h1>
<p>I am FinSight. Ask about your portfolio, companies, news or annual reports.</p></div>""",
                unsafe_allow_html=True)
