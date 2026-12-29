"""REST API.

    uvicorn backend.main:app --reload      docs at http://127.0.0.1:8000/docs

The mock bank functions are *not* endpoints on purpose: exposing
`get_account_balance` over HTTP would bypass the verification rule.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from pydantic import BaseModel, Field

from backend.config import Settings
from backend.service import ChatService


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000, pattern=r"\S")
    session_id: str | None = Field(None, description="From the previous response; omit to start a new conversation")


class Citation(BaseModel):
    id: str
    question: str
    answer: str


class Handoff(BaseModel):
    reference: str
    reason: str
    detected_language: str
    summary: str
    priority: str
    customer_verified: bool
    account: str | None
    created_at: str


class ToolEvent(BaseModel):
    name: str
    outcome: str = Field(description="ok, failed, denied or needs_confirmation")


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    language: str
    citations: list[Citation]
    handoff: Handoff | None
    verified: bool
    tool_calls: list[ToolEvent]
    model: str | None
    fallback_used: bool
    latency_ms: int
    llm_calls: int
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float


def create_app(service: ChatService | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = service or ChatService(Settings())
        yield

    app = FastAPI(title="Nodi Bank support agent", version="1.0.0", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/chat")
    def chat(body: ChatRequest, request: Request) -> ChatResponse:
        return ChatResponse(**request.app.state.service.chat(body.message, body.session_id))

    @app.delete("/sessions/{session_id}", status_code=204)
    def end_session(session_id: str, request: Request) -> Response:
        request.app.state.service.end_session(session_id)
        return Response(status_code=204)

    return app


app = create_app()
