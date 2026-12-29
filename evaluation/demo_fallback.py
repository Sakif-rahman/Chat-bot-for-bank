"""Shows the model fallback working against the real API (about 2 LLM calls).

    python -m evaluation.demo_fallback
"""

import sys

import groq

from backend.config import Settings
from backend.llm import LLMClient
from backend.service import ChatService


class ImpatientSDK:
    """Real Groq client, but the primary model only gets 10 ms, so it really times out."""

    def __init__(self, settings: Settings):
        self._sdk = groq.Groq(api_key=settings.groq_api_key, timeout=settings.llm_timeout_seconds, max_retries=0)
        self._primary = settings.primary_model
        self.chat = self.completions = self

    def create(self, model, **kwargs):
        sdk = self._sdk.with_options(timeout=0.01) if model == self._primary else self._sdk
        return sdk.chat.completions.create(model=model, **kwargs)


def show(title: str, settings: Settings, sdk=None) -> None:
    turn = ChatService(settings, llm=LLMClient(settings, sdk=sdk)).chat("What is the annual fee for a debit card?")
    print(f"\n{title}\n  primary:       {settings.primary_model}\n  answered by:   {turn['model']}")
    print(f"  fallback used: {turn['fallback_used']}\n  reply:         {turn['reply']}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    show("1. Primary model does not exist (API error)", Settings(primary_model="openai/model-that-does-not-exist"))
    show("2. Primary model times out", Settings(), sdk=ImpatientSDK(Settings()))
