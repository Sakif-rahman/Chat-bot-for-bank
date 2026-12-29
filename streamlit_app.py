"""Nodi Bank support chat - the web page.

    streamlit run streamlit_app.py
"""

import os

import httpx
import streamlit as st

from frontend.backend_client import BackendClient, connect
from frontend.login import show_login

USER_ICON, BOT_ICON = ":material/person:", ":material/water_drop:"
LANGUAGES = {"en": "English", "bn": "বাংলা", "banglish": "Banglish"}
STARTERS = [
    "What documents do I need to open a savings account?",
    "আমার ক্রেডিট কার্ডের বিল কবে দিতে হবে?",
    "amar card hariye geche, ki korbo?",
    "What is my balance?",
]
HANDOFF_REASONS = {
    "complaint": "Complaint",
    "suspected_fraud": "Suspected fraud",
    "human_request": "You asked for a person",
    "verification_failed": "Verification failed",
    "cannot_answer": "Needs a specialist",
}


def load_secrets() -> None:
    """Streamlit Cloud keeps settings in st.secrets; the backend reads environment variables."""
    try:
        for key, value in st.secrets.items():
            os.environ.setdefault(key, str(value))
    except FileNotFoundError:
        pass  # local run: .env is used instead


@st.cache_resource(show_spinner="Starting the assistant. The first start can take a minute.")
def backend() -> BackendClient:
    return connect()


def new_chat() -> None:
    if st.session_state.get("session_id"):
        try:
            backend().end_session(st.session_state.session_id)
        except httpx.HTTPError:
            pass  # the old session is unreachable anyway
    st.session_state.session_id = None
    st.session_state.turns = []  # [{"user": str, "bot": response dict | None}]


def log_out() -> None:
    new_chat()  # also ends the verified session, so the next person starts clean
    st.session_state.logged_in = False


def show_sidebar() -> None:
    last = next((t["bot"] for t in reversed(st.session_state.turns) if t["bot"]), None)
    with st.sidebar:
        st.subheader("Your session")
        if last and last["verified"]:
            st.badge("Identity verified", icon=":material/verified_user:", color="green")
        else:
            st.badge("Not verified", icon=":material/lock:", color="gray")
        st.caption(f"Language: {LANGUAGES[last['language']] if last else 'detected from your message'}")
        st.button("Start a new chat", icon=":material/refresh:", on_click=new_chat, width="stretch")
        st.button("Log out", icon=":material/logout:", on_click=log_out, width="stretch")
        with st.expander("Demo account"):
            st.markdown("Account `1234567890`  \nOTP `482916`")
            st.caption("Fictional data. Changes such as a blocked card last until you start a new chat.")
        st.divider()
        st.caption("Nodi Bank is fictional. Do not enter real account numbers, OTPs or personal data.")


def show_bot_turn(bot: dict) -> None:
    st.markdown(bot["reply"])
    if handoff := bot["handoff"]:
        with st.container(border=True):
            st.markdown(f":material/support_agent: **Passed to a human agent** · {HANDOFF_REASONS[handoff['reason']]}")
            st.caption(f"Note for the agent: {handoff['summary']}")
            with st.expander("Handoff record"):
                st.json(handoff)
    if bot["citations"]:
        with st.expander("Sources: " + ", ".join(c["id"] for c in bot["citations"])):
            for source in bot["citations"]:
                st.markdown(f"**{source['id']} · {source['question']}**  \n{source['answer']}")
    steps = ", ".join(f"{t['name']} ({t['outcome'].replace('_', ' ')})" for t in bot["tool_calls"])
    model = f"{bot['model']}{' (fallback)' if bot['fallback_used'] else ''}" if bot["model"] else "no model"
    st.caption(f"{model} · {bot['latency_ms'] / 1000:.1f} s" + (f" · {steps}" if steps else ""))


def send(message: str) -> None:
    with st.chat_message("user", avatar=USER_ICON):
        st.markdown(message)
    with st.chat_message("assistant", avatar=BOT_ICON), st.spinner("Checking…"):
        try:
            bot = backend().chat(message, st.session_state.session_id)
            st.session_state.session_id = bot["session_id"]
        except httpx.HTTPError:
            bot = None
    st.session_state.turns.append({"user": message, "bot": bot})
    st.rerun()


st.set_page_config(page_title="Nodi Bank support", page_icon=BOT_ICON)
load_secrets()
if not st.session_state.get("logged_in"):
    show_login()
    st.stop()
if "turns" not in st.session_state:
    new_chat()
show_sidebar()

st.title("Nodi Bank support")
st.markdown("Ask in English, বাংলা or Banglish.")

if not os.getenv("BACKEND_URL"):
    from backend.config import Settings

    if not Settings().groq_api_key:
        st.error("GROQ_API_KEY is missing. Add it to `.env` locally, or to the app's Secrets on Streamlit Cloud.")
        st.stop()
backend()  # start now, so the first question is not slow

for turn in st.session_state.turns:
    with st.chat_message("user", avatar=USER_ICON):
        st.markdown(turn["user"])
    with st.chat_message("assistant", avatar=BOT_ICON):
        if turn["bot"]:
            show_bot_turn(turn["bot"])
        else:
            st.error("The assistant could not be reached. Please send your message again.")

typed = st.chat_input("Type your question", max_chars=1000)
clicked = None
if not st.session_state.turns:
    st.markdown("**Try one of these**")
    for starter in STARTERS:
        if st.button(starter, width="stretch"):
            clicked = starter
elif (last := st.session_state.turns[-1]["bot"]) and last["tool_calls"]:
    if last["tool_calls"][-1] == {"name": "block_card", "outcome": "needs_confirmation"}:
        yes, no = st.columns(2)
        if yes.button("Yes, block my card", type="primary", width="stretch"):
            clicked = {"en": "Yes, block my card", "bn": "হ্যাঁ, কার্ড ব্লক করুন", "banglish": "ha, card block korun"}[last["language"]]
        if no.button("No, keep it active", width="stretch"):
            clicked = {"en": "No, keep it active", "bn": "না, ব্লক করবেন না", "banglish": "na, block korben na"}[last["language"]]

if message := typed or clicked:
    send(message)
