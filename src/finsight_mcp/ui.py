"""Look of the chat screen. Only fixed markup goes through unsafe_allow_html, never outside text."""
import streamlit as st

CSS = """<style>
[data-testid="stAppViewContainer"] { background:
  radial-gradient(900px 500px at 75% -10%, rgba(124,92,255,.28), transparent 70%),
  radial-gradient(700px 420px at 0% 100%, rgba(34,211,238,.12), transparent 70%), #0B0F1F; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stBottom"] > div, [data-testid="stBottomBlockContainer"] { background: #0B0F1F; }
[data-testid="stChatMessage"], [data-testid="stExpander"] details {
  background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.08); border-radius: 16px; }
[data-testid="stChatMessage"] { padding: 1rem 1.1rem; }
.st-key-cards button { min-height: 7rem; justify-content: flex-start; text-align: left;
  padding: 1rem; border-radius: 18px; border: 1px solid rgba(255,255,255,.1);
  background: linear-gradient(145deg, rgba(124,92,255,.18), rgba(255,255,255,.02));
  transition: transform .15s, border-color .15s; }
.st-key-cards button:hover { transform: translateY(-2px); border-color: #22D3EE; }
.st-key-cards button * { white-space: normal !important; overflow: visible !important;
  text-overflow: clip !important; }
.hero { text-align: center; padding: 2.5rem 0 1.5rem; }
.hero h1 { font-size: clamp(1.6rem, 3vw, 2.2rem) !important; text-wrap: balance;
  background: linear-gradient(90deg, #fff, #A78BFA, #22D3EE);
  -webkit-background-clip: text; background-clip: text; color: transparent; }
.hero p { color: #9AA4C4; }
</style>"""

HERO = """<div class="hero"><h1>What would you like to look into?</h1>
<p>Numbers come from tools, and every answer is checked against them.</p></div>"""


def style():
    st.markdown(CSS, unsafe_allow_html=True)


def hero():
    st.markdown(HERO, unsafe_allow_html=True)
