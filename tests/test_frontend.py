"""Runs the real Streamlit page against a real HTTP backend with a scripted model."""

import pytest
from streamlit.testing.v1 import AppTest

import backend.main
from backend.main import create_app
from frontend.login import PASSWORD, USERNAME
from tests.conftest import OTP, RAHIM, verify


@pytest.fixture
def login_page(make_service, monkeypatch):
    def open_page(*script):
        monkeypatch.setenv("GROQ_API_KEY", "test")
        monkeypatch.delenv("BACKEND_URL", raising=False)
        monkeypatch.setattr(backend.main, "app", create_app(make_service(*script)))
        import streamlit as st

        st.cache_resource.clear()
        return AppTest.from_file("../streamlit_app.py", default_timeout=30).run()

    return open_page


@pytest.fixture
def page(login_page):
    def open_page(*script):
        return log_in(login_page(*script))

    return open_page


def log_in(at, username=USERNAME, password=PASSWORD):
    at.text_input[0].set_value(username)
    at.text_input[1].set_value(password)
    return button(at, "Log in").click().run()


def button(at, label):
    return next(b for b in at.button if b.label.startswith(label))


def text_of(at):
    return "\n".join(element.value for element in at.markdown)


def test_login_page_shows_the_hint_and_hides_the_chat(login_page):
    at = login_page()
    assert not at.exception and len(at.chat_input) == 0
    assert USERNAME in at.info[0].value and PASSWORD in at.info[0].value


@pytest.mark.parametrize("username, password", [("admin", "wrong"), ("someone", PASSWORD), ("", "")])
def test_wrong_login_is_refused(login_page, username, password):
    at = log_in(login_page(), username, password)
    assert at.error[0].value.startswith("Wrong username or password") and len(at.chat_input) == 0


def test_log_out_ends_the_verified_session(page):
    at = page(verify(), "Thank you, you are verified.")
    at.chat_input[0].set_value(f"{RAHIM} {OTP}").run()
    old_session = at.session_state.session_id
    button(at, "Log out").click().run()
    assert old_session and at.session_state.session_id is None and len(at.chat_input) == 0
    log_in(at)
    assert not at.exception and at.session_state.turns == []


def test_starter_question_shows_answer_and_source(page):
    at = page("You need your NID, two photographs and your nominee's photograph and NID [F01].")
    button(at, "What documents").click().run()
    assert not at.exception
    assert "two photographs" in text_of(at)
    assert any("F01" in e.label for e in at.expander)


def test_block_card_confirmation_buttons(page):
    block = ("block_card", {"account_id": RAHIM, "reason": "lost"})
    at = page(verify(), block, "Block the card ending 4521? (yes/no)", block, "Your card is blocked.")
    at.chat_input[0].set_value(f"Block my card {RAHIM} {OTP}").run()
    button(at, "Yes").click().run()
    assert not at.exception
    assert "Your card is blocked." in text_of(at)


def test_handoff_card(page):
    args = {"reason": "human_request", "summary": "Wants a person.", "your_reply": "A human agent is taking over."}
    at = page(("handoff_to_human", args))
    at.chat_input[0].set_value("I want to talk to a real person").run()
    assert not at.exception
    assert "Passed to a human agent" in text_of(at)
