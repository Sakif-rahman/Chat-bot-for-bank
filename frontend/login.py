"""Demo login page.

The login is hard-coded and shown on the page on purpose: it is a front door for
the demo, not security. Customer data is protected by the account number and OTP
check in `backend/agent/tools.py`, whether or not someone is logged in here.
"""

import streamlit as st

USERNAME = "admin"
PASSWORD = "admin_pass"

# "Nodi" means river: a pale page with two layers of water along the bottom.
_STYLE = """
<style>
[data-testid="stAppViewContainer"] {
  background:
    url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1440 220' preserveAspectRatio='none'%3E%3Cpath fill='%230B6E6E' fill-opacity='.22' d='M0 90C240 20 420 20 720 80s480 60 720 0v140H0z'/%3E%3Cpath fill='%230B6E6E' fill-opacity='.85' d='M0 140c260 50 460 40 740 0s480-40 700 10v70H0z'/%3E%3C/svg%3E")
      bottom / 100% 200px no-repeat,
    #EEF5F4;
}
[data-testid="stHeader"] { background: transparent; }
.st-key-login_card { background: #FFFFFF; box-shadow: 0 12px 32px rgba(18, 48, 47, .12); }
</style>
"""


def show_login() -> None:
    """Draw the login page. Sets st.session_state.logged_in after a correct login."""
    st.html(_STYLE)
    with st.container(horizontal_alignment="center"):
        with st.container(key="login_card", border=True, width=420, gap="small"):
            st.markdown("## :material/water_drop: Nodi Bank")
            st.markdown("Log in to chat with customer support.")
            with st.form("login", border=False):
                username = st.text_input("Username", autocomplete="username")
                password = st.text_input("Password", type="password", autocomplete="current-password")
                submitted = st.form_submit_button("Log in", type="primary", width="stretch")
            if submitted:
                if username.strip() == USERNAME and password == PASSWORD:
                    st.session_state.logged_in = True
                    st.rerun()
                st.error("Wrong username or password. Use the demo login below.")
            st.info(f"**Demo login**  \nUsername: `{USERNAME}`  \nPassword: `{PASSWORD}`", icon=":material/key:")
