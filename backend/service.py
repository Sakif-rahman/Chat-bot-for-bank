"""ChatService: one method, `chat`, used by the REST API, the tests and the evaluation."""

import threading
import time
import uuid

from backend.agent.graph import BankAgent
from backend.agent.state import TurnContext
from backend.bank_api import MockCoreBank
from backend.config import Settings
from backend.language import CITATION
from backend.llm import LLMClient
from backend.privacy import log_event, setup_logging
from backend.rag import Retriever


class _Session:
    def __init__(self):
        self.bank = MockCoreBank()
        # One turn at a time, so parallel requests cannot race past the 3-attempt limit.
        self.lock = threading.Lock()


class ChatService:
    def __init__(self, settings: Settings | None = None, llm=None, retriever: Retriever | None = None):
        settings = settings or Settings()
        setup_logging(settings.log_dir)
        self._retriever = retriever or Retriever(mode=settings.retrieval_mode)
        self._agent = BankAgent(llm or LLMClient(settings), self._retriever)
        self._sessions: dict[str, _Session] = {}

    def chat(self, message: str, session_id: str | None = None) -> dict:
        # Only ids issued here are accepted; an unknown id simply starts a new, unverified session.
        if session_id not in self._sessions:
            session_id = uuid.uuid4().hex
            self._sessions[session_id] = _Session()
        session = self._sessions[session_id]

        with session.lock:
            started = time.perf_counter()
            state = self._agent.graph.invoke(
                {"message": message},
                config={"configurable": {"thread_id": session_id}},
                context=TurnContext(bank=session.bank),
            )
            latency_ms = round((time.perf_counter() - started) * 1000)

        calls = state["llm_calls"]
        cited = list(dict.fromkeys(c.strip("[]") for c in CITATION.findall(state["reply"])))
        log_event(
            "turn",
            session=session_id[:8],
            language=state["language"],
            message=message,
            reply=state["reply"],
            citations=cited,
            tools=state["tool_events"],
            handoff=state["handoff"] and state["handoff"]["reason"],
            latency_ms=latency_ms,
        )
        return {
            "session_id": session_id,
            "reply": state["reply"],
            "language": state["language"],
            "citations": [
                {"id": i, "question": e.question, "answer": e.answer}
                for i in cited
                if (e := self._retriever.by_id.get(i))
            ],
            "handoff": state["handoff"],
            "verified": bool(state["verified_account"]),
            "tool_calls": state["tool_events"],
            "model": calls[-1]["model"] if calls else None,
            "fallback_used": any(c["fallback_used"] for c in calls),
            "latency_ms": latency_ms,
            "llm_calls": len(calls),
            "prompt_tokens": sum(c["prompt_tokens"] for c in calls),
            "completion_tokens": sum(c["completion_tokens"] for c in calls),
            "cost_usd": round(sum(c["cost_usd"] for c in calls), 6),
        }

    def end_session(self, session_id: str) -> None:
        if self._sessions.pop(session_id, None):
            self._agent.graph.checkpointer.delete_thread(session_id)
