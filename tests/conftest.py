"""Shared fixtures. Unit tests never call a real LLM: a scripted fake is used."""

import pytest

from backend.config import Settings
from backend.llm import AllModelsFailed, LLMReply
from backend.rag import Retriever
from backend.service import ChatService

RAHIM, FATEMA, OTP = "1234567890", "2233445566", "482916"


class FakeLLM:
    """Plays back a script. Items: "text", ("tool", {args}), a list of tools, or an Exception."""

    def __init__(self, *script):
        self.script = list(script)
        self.prompts: list[list[dict]] = []

    def chat(self, messages, tools):
        self.prompts.append(messages)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        text = step if isinstance(step, str) else ""
        calls = [] if text else step if isinstance(step, list) else [step]
        tool_calls = [{"id": f"call_{i}", "name": name, "args": args} for i, (name, args) in enumerate(calls)]
        return LLMReply(text, tool_calls, "fake-model", False, 100, 20, 5)

    @property
    def system_prompt(self) -> str:
        return self.prompts[-1][0]["content"]


@pytest.fixture(scope="session")
def retriever():
    return Retriever(mode="lexical")  # no model download needed


@pytest.fixture
def make_service(retriever, tmp_path):
    def make(*script):
        service = ChatService(Settings(log_dir=str(tmp_path)), llm=FakeLLM(*script), retriever=retriever)
        service.llm = service._agent._llm
        return service

    return make


def verify(account=RAHIM, otp=OTP):
    return ("verify_customer", {"account_id": account, "otp": otp})


all_models_failed = AllModelsFailed("primary: APITimeoutError; fallback: APITimeoutError")
