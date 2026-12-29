"""Groq client with automatic fallback to a secondary model."""

import json
import logging
import time
from dataclasses import dataclass

import groq

from backend.config import Settings, estimate_cost
from backend.privacy import log_event


class AllModelsFailed(Exception):
    """Neither the primary nor the fallback model produced an answer."""


@dataclass
class LLMReply:
    text: str
    tool_calls: list[dict]  # {"id", "name", "args"}
    model: str
    fallback_used: bool
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int

    @property
    def cost_usd(self) -> float:
        return estimate_cost(self.model, self.prompt_tokens, self.completion_tokens)


class LLMClient:
    """Tries the primary model, then the fallback, on *any* failure: timeout,
    rate limit, outage, malformed tool call or empty answer.

    The SDK's own retries are off: switching model is quicker than waiting.
    """

    def __init__(self, settings: Settings, sdk=None):
        self._settings = settings
        self._sdk = sdk or groq.Groq(
            api_key=settings.groq_api_key,
            timeout=settings.llm_timeout_seconds,
            max_retries=0,
        )
        self.models = [settings.primary_model]
        if settings.fallback_model and settings.fallback_model != settings.primary_model:
            self.models.append(settings.fallback_model)

    def chat(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        errors = []
        for position, model in enumerate(self.models):
            started = time.perf_counter()
            try:
                reply = self._call(model, messages, tools, fallback_used=position > 0)
            except (groq.APIError, ValueError) as error:
                errors.append(f"{model}: {type(error).__name__}")
                log_event(
                    "llm_model_failed",
                    logging.WARNING,
                    model=model,
                    error=type(error).__name__,
                    detail=str(error)[:300],
                    latency_ms=round((time.perf_counter() - started) * 1000),
                    next_model=self.models[position + 1] if position + 1 < len(self.models) else None,
                )
                continue
            log_event(
                "llm_call",
                model=model,
                fallback_used=reply.fallback_used,
                latency_ms=reply.latency_ms,
                prompt_tokens=reply.prompt_tokens,
                completion_tokens=reply.completion_tokens,
                tool_calls=[c["name"] for c in reply.tool_calls],
            )
            return reply
        raise AllModelsFailed("; ".join(errors))

    def _call(self, model: str, messages: list[dict], tools: list[dict], fallback_used: bool) -> LLMReply:
        started = time.perf_counter()
        response = self._sdk.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            temperature=0,
            max_completion_tokens=1500,
            reasoning_effort=self._settings.reasoning_effort,
        )
        message = response.choices[0].message
        calls = [
            {"id": c.id, "name": c.function.name, "args": json.loads(c.function.arguments or "{}") or {}}
            for c in message.tool_calls or []
        ]
        if not calls and not (message.content or "").strip():
            raise ValueError("empty answer")
        return LLMReply(
            text=(message.content or "").strip(),
            tool_calls=calls,
            model=model,
            fallback_used=fallback_used,
            prompt_tokens=response.usage.prompt_tokens,
            completion_tokens=response.usage.completion_tokens,
            latency_ms=round((time.perf_counter() - started) * 1000),
        )
