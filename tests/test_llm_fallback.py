from types import SimpleNamespace as NS

import groq
import httpx
import pytest

from backend.config import Settings
from backend.llm import AllModelsFailed, LLMClient

REQUEST = httpx.Request("POST", "https://api.groq.com")


def api_error(status):
    return groq.APIStatusError("boom", response=httpx.Response(status, request=REQUEST), body=None)


def completion(text="hello", tool_calls=None):
    message = NS(content=text, tool_calls=tool_calls)
    return NS(choices=[NS(message=message)], usage=NS(prompt_tokens=1000, completion_tokens=100))


class FakeSDK:
    """Stands in for groq.Groq; `behaviour` maps a model to an answer or an exception."""

    def __init__(self, behaviour):
        self.behaviour, self.called = behaviour, []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, model, **kwargs):
        self.called.append(model)
        result = self.behaviour[model]
        if isinstance(result, Exception):
            raise result
        return result


def client(primary, fallback):
    sdk = FakeSDK({"big": primary, "small": fallback})
    return LLMClient(Settings(primary_model="big", fallback_model="small"), sdk=sdk), sdk


def test_primary_is_used_when_healthy():
    llm, sdk = client(completion(), completion())
    reply = llm.chat([], [])
    assert (reply.model, reply.fallback_used, sdk.called) == ("big", False, ["big"])


@pytest.mark.parametrize(
    "failure",
    [groq.APITimeoutError(REQUEST), groq.APIConnectionError(request=REQUEST), api_error(429), api_error(503), completion("")],
    ids=["timeout", "connection", "rate_limit", "outage", "empty_answer"],
)
def test_falls_back_on_failure(failure):
    llm, sdk = client(failure, completion("from small"))
    reply = llm.chat([], [])
    assert (reply.text, reply.model, reply.fallback_used) == ("from small", "small", True)
    assert sdk.called == ["big", "small"]


def test_malformed_tool_arguments_trigger_fallback():
    bad = [NS(id="1", function=NS(name="verify_customer", arguments="{not json"))]
    llm, _ = client(completion("", bad), completion("ok"))
    assert llm.chat([], []).fallback_used


def test_raises_when_both_fail():
    llm, _ = client(api_error(500), api_error(500))
    with pytest.raises(AllModelsFailed):
        llm.chat([], [])
