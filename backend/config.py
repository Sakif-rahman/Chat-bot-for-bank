"""All configuration in one place, read from environment variables (or .env)."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

load_dotenv(ROOT / ".env")

# USD per 1M tokens (input, output). Source: console.groq.com/docs/models, 2026-12-29.
MODEL_PRICES = {
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.17, 0.36),
    "qwen/qwen3.8-27b": (0.80, 4.00),
}


def _env(name: str, default: str):
    return field(default_factory=lambda: os.getenv(name, default))


@dataclass(frozen=True)
class Settings:
    groq_api_key: str = _env("GROQ_API_KEY", "")
    primary_model: str = _env("PRIMARY_MODEL", "openai/gpt-oss-120b")
    fallback_model: str = _env("FALLBACK_MODEL", "openai/gpt-oss-20b")
    reasoning_effort: str = _env("REASONING_EFFORT", "low")
    llm_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("LLM_TIMEOUT_SECONDS", "8"))
    )
    # "hybrid" = embeddings + character n-grams. "lexical" skips the embedding model.
    retrieval_mode: str = _env("RETRIEVAL_MODE", "hybrid")
    log_dir: str = _env("LOG_DIR", str(ROOT / "logs"))


def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Cost in USD of one LLM call (0 for a model with no listed price)."""
    price_in, price_out = MODEL_PRICES.get(model, (0.0, 0.0))
    return (prompt_tokens * price_in + completion_tokens * price_out) / 1_000_000
