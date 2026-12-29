"""The agent as a LangGraph state machine.

    intake -> retrieve -> agent <-> tools      the model may call tools, repeatedly
                            |
                          review -> finish     or back to agent once, with feedback

LangGraph's checkpointer stores the state per session id, which is what gives
the agent multi-turn memory (history, verification, pending confirmation).
"""

import json

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from backend.agent import prompts
from backend.agent.review import claims_transfer, find_problems, normalise_citations
from backend.agent.state import AgentState, TurnContext
from backend.agent.tools import TOOL_SCHEMAS, ToolBox, build_handoff, typed_credentials
from backend.language import CITATION, detect_language, is_affirmative, words
from backend.llm import AllModelsFailed, LLMClient
from backend.privacy import log_event
from backend.rag import Retriever

HISTORY_IN_PROMPT = 10  # messages
MAX_LLM_CALLS_PER_TURN = 6
MAX_REVISIONS = 1


class BankAgent:
    def __init__(self, llm: LLMClient, retriever: Retriever):
        self._llm = llm
        self._retriever = retriever
        self._toolbox = ToolBox(retriever)
        self.graph = self._build()

    def _build(self):
        graph = StateGraph(AgentState, context_schema=TurnContext)
        graph.add_node("intake", self.intake)
        graph.add_node("retrieve", self.retrieve)
        graph.add_node("agent", self.agent)
        graph.add_node("tools", self.tools)
        graph.add_node("review", self.review)
        graph.add_node("finish", self.finish)
        graph.add_edge(START, "intake")
        graph.add_edge("intake", "retrieve")
        graph.add_edge("retrieve", "agent")
        graph.add_conditional_edges("agent", self.after_agent, ["tools", "review", "finish"])
        graph.add_conditional_edges("tools", self.after_tools, ["agent", "review", "finish"])
        graph.add_conditional_edges("review", self.after_review, ["agent", "finish"])
        graph.add_edge("finish", END)
        return graph.compile(checkpointer=InMemorySaver())

    # --- Nodes -----------------------------------------------------------

    def intake(self, state: AgentState) -> dict:
        """Detect the language and reset everything that belongs to one turn."""
        message = state["message"]
        pending = state.get("pending_block")
        confirmed = bool(pending) and is_affirmative(message)
        return {
            "history": state.get("history", []) + [{"role": "user", "content": message}],
            "language": detect_language(message, state.get("language")),
            "verified_account": state.get("verified_account"),
            "failed_attempts": state.get("failed_attempts", 0),
            "pending_block": pending if confirmed else None,  # anything but "yes" cancels it
            "block_confirmed": confirmed,
            "ticket": state.get("ticket"),
            "retrieved": [],
            "scratch": [],
            "feedback": "",
            "draft": "",
            "pending_calls": [],
            "revisions": 0,
            "reply": None,
            "handoff": None,
            "reference": None,
            "tool_events": [],
            "llm_calls": [],
        }

    def retrieve(self, state: AgentState) -> dict:
        """Always retrieve before the first LLM call: most turns then need only one."""
        message = state["message"]
        terms = words(message)
        # Entries cited in the last reply stay available, so the model may refer back to them.
        last_reply = state["history"][-2]["content"] if len(state["history"]) > 1 else ""
        keep = [c.strip("[]") for c in CITATION.findall(last_reply)]
        if not terms or is_affirmative(message) and len(terms) <= 4:
            return {"retrieved": keep}  # "482916", "yes please": nothing to look up
        if len(terms) <= 5:  # short follow-up ("and BEFTN?"): add the previous question
            earlier = [m["content"] for m in state["history"][:-1] if m["role"] == "user"]
            message = " ".join(earlier[-1:] + [message])
        found = [e.id for e in self._retriever.search(message)]
        return {"retrieved": list(dict.fromkeys(keep + found))}

    def agent(self, state: AgentState) -> dict:
        """One LLM call: either a draft reply or a request to run tools."""
        if len(state["llm_calls"]) >= MAX_LLM_CALLS_PER_TURN:
            return self._give_up(state, "The assistant could not complete the request in the allowed number of steps.")
        entries = [self._retriever.by_id[i] for i in state["retrieved"]]
        context = prompts.turn_context(state, entries, *typed_credentials(state["history"]))
        messages = [
            # Fixed text first, so providers can cache the prefix.
            {"role": "system", "content": f"{prompts.SYSTEM_PROMPT}\n\n{context}"},
            *state["history"][-HISTORY_IN_PROMPT:],
            *state["scratch"],
        ]
        try:
            answer = self._llm.chat(messages, TOOL_SCHEMAS)
        except AllModelsFailed as error:
            return self._give_up(state, f"Both language models failed ({error}).")

        call = {
            "model": answer.model,
            "fallback_used": answer.fallback_used,
            "prompt_tokens": answer.prompt_tokens,
            "completion_tokens": answer.completion_tokens,
            "latency_ms": answer.latency_ms,
            "cost_usd": answer.cost_usd,
        }
        updates = {"llm_calls": state["llm_calls"] + [call], "draft": answer.text, "pending_calls": answer.tool_calls}
        if answer.tool_calls:
            calls = [
                {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c["args"])}}
                for c in answer.tool_calls
            ]
            request = {"role": "assistant", "content": answer.text, "tool_calls": calls}
            updates["scratch"] = state["scratch"] + [request]
        return updates

    def tools(self, state: AgentState, runtime: Runtime[TurnContext]) -> dict:
        """Run the requested tools in order; each one sees the effects of the last."""
        changes: dict = {"scratch": state["scratch"], "tool_events": state["tool_events"], "pending_calls": []}
        for call in state["pending_calls"]:
            current = state | changes
            result, outcome, updates = self._toolbox.run(call["name"], call["args"], current, runtime.context.bank)
            log_event("tool_call", tool=call["name"], args=call["args"], outcome=outcome)
            changes |= updates
            changes["tool_events"] = changes["tool_events"] + [{"name": call["name"], "outcome": outcome}]
            answer = {"role": "tool", "tool_call_id": call["id"], "name": call["name"]}
            answer["content"] = json.dumps(result, ensure_ascii=False)
            changes["scratch"] = changes["scratch"] + [answer]
            if changes.get("reply") or changes.get("handoff"):
                break
        return changes

    def review(self, state: AgentState) -> dict:
        """Grounding, citation and language check. One retry, then a safe fixed reply."""
        faq = {i: prompts.format_entry(self._retriever.by_id[i]) for i in state["retrieved"]}
        # What the customer said and the bank returned (search_faq results are already in `faq`).
        tool_results = [m for m in state["scratch"] if m["role"] == "tool" and m["name"] != "search_faq"]
        customer = [m for m in state["history"] if m["role"] == "user"]
        evidence = "\n".join(m["content"] for m in customer + tool_results)
        earlier_replies = "\n".join(m["content"] for m in state["history"] if m["role"] == "assistant")
        draft, language = normalise_citations(state["draft"]), state["language"]
        if tool_results:  # account data has no FAQ source: drop a stray ID instead of a correct answer
            draft = CITATION.sub(lambda m: m.group() if m.group().strip("[]") in faq else "", draft).strip()
        if not draft or draft.strip(" .!?।") in state["message"]:
            problems = ["empty: the reply is missing or only repeats the customer"]
        else:
            problems = find_problems(draft, language, faq, evidence, earlier_replies)
            if claims_transfer(draft) and not state["ticket"]:
                problems.append("false transfer: nobody was contacted; only offer a human agent, or call handoff_to_human")
        if not problems:
            return {"reply": draft}

        log_event("reply_rejected", problems=problems, draft=draft, revision=state["revisions"])
        if state["handoff"]:  # the transfer is done; do not spend another call on wording
            return {"reply": prompts.HANDED_OVER[language]}
        if state["revisions"] < MAX_REVISIONS:
            return {"revisions": state["revisions"] + 1, "feedback": "; ".join(problems)}
        if any(p.startswith(("ungrounded", "citation", "empty", "false transfer")) for p in problems):
            return {"reply": prompts.CANNOT_CONFIRM[language]}
        return {"reply": draft}  # only the language is off: still better than no answer

    def finish(self, state: AgentState) -> dict:
        """Add the reference number (never left to the model) and remember the reply."""
        reply, reference = state["reply"], state["reference"]
        if reference and reference not in reply:
            reply += f"\n\n{prompts.REFERENCE_LABEL[state['language']]}: {reference}"
        return {"reply": reply, "history": state["history"] + [{"role": "assistant", "content": reply}]}

    # --- Routing ---------------------------------------------------------

    @staticmethod
    def after_agent(state: AgentState) -> str:
        if state["reply"]:
            return "finish"
        return "tools" if state["pending_calls"] else "review"

    @staticmethod
    def after_tools(state: AgentState) -> str:
        if state["reply"]:  # verification locked: fixed reply, no more LLM
            return "finish"
        return "review" if state["handoff"] else "agent"

    @staticmethod
    def after_review(state: AgentState) -> str:
        return "finish" if state["reply"] else "agent"

    # ---------------------------------------------------------------------

    @staticmethod
    def _give_up(state: AgentState, why: str) -> dict:
        summary = f"{why} Last customer message: {state['message'][:200]}"
        handoff = build_handoff(state, "cannot_answer", summary)
        return {
            "handoff": handoff,
            "ticket": handoff,
            "reference": handoff["reference"],
            "reply": prompts.TECHNICAL_PROBLEM[state["language"]],
        }
