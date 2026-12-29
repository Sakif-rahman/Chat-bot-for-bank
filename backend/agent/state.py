"""The state LangGraph carries through the graph and stores between turns."""

from dataclasses import dataclass
from typing import TypedDict

from backend.bank_api import MockCoreBank


class AgentState(TypedDict, total=False):
    # --- Conversation memory: kept across turns by the checkpointer ---
    history: list[dict]  # {"role": "user" | "assistant", "content": str}
    language: str  # "en" | "bn" | "banglish"
    verified_account: str | None
    failed_attempts: int
    pending_block: dict | None  # card block waiting for the customer's "yes"
    ticket: dict | None  # latest handoff in this conversation

    # --- This turn only: reset by the intake node ---
    message: str
    block_confirmed: bool  # customer said "yes" to pending_block in this message
    retrieved: list[str]  # FAQ ids shown to the model
    scratch: list[dict]  # tool calls and results of this turn
    feedback: str  # why the review node rejected the last draft
    draft: str  # model text waiting for review
    pending_calls: list[dict]  # {"id", "name", "args"} waiting to run
    revisions: int
    reply: str | None  # final answer; once set, the turn is over
    handoff: dict | None  # set when this turn handed over
    reference: str | None  # handoff or card-block reference to give the customer
    tool_events: list[dict]  # [{"name", "outcome"}] for logs, UI and evaluation
    llm_calls: list[dict]


@dataclass
class TurnContext:
    """Per-call dependencies that are not part of the saved state."""

    bank: MockCoreBank
