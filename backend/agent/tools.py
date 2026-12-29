"""The tools the model may call, and the rules it cannot talk its way around.

The model only *asks* for a tool. This module decides whether the call runs.
Every security rule of the assessment is enforced here in plain code, so a
successful prompt injection still cannot reach another customer's data.
"""

import re
from datetime import datetime, timezone

from backend.agent import prompts
from backend.agent.state import AgentState
from backend.bank_api import MockCoreBank, new_reference
from backend.language import BANGLA_DIGITS, is_affirmative
from backend.privacy import mask_pii
from backend.rag import Retriever

MAX_FAILED_ATTEMPTS = 3
# The model may choose these; "verification_failed" is reserved for the lock below.
MODEL_HANDOFF_REASONS = ["complaint", "suspected_fraud", "human_request", "cannot_answer"]


def _tool(name: str, description: str, **properties: dict) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": list(properties)},
        },
    }


_ACCOUNT = {"type": "string", "description": "10-digit account number typed by the customer"}

TOOL_SCHEMAS = [
    _tool("search_faq", "Search the FAQ again with a better query.", query={"type": "string", "description": "In English"}),
    _tool("verify_customer", "Verify the customer.", account_id=_ACCOUNT, otp={"type": "string", "description": "OTP typed by the customer"}),
    _tool("get_account_balance", "Balance and account status. Verified customers only.", account_id=_ACCOUNT),
    _tool("get_card_status", "Card status. Verified customers only.", account_id=_ACCOUNT),
    _tool("block_card", "Block the card. Verified customers only.", account_id=_ACCOUNT, reason={"type": "string"}),
    _tool(
        "handoff_to_human",
        "Transfer the conversation to a human agent. Not for out-of-scope requests: decline those in a normal reply.",
        reason={"type": "string", "enum": MODEL_HANDOFF_REASONS},
        summary={"type": "string", "description": "1-2 English sentences for the human agent: the problem, amounts, what was done"},
        your_reply={
            "type": "string",
            "description": "Your answer to the customer, in the reply language: show understanding and say a human agent is taking over. "
            "For fraud also give the FAQ advice on blocking the card, with its citation. Never repeat the customer's own words.",
        },
    ),
]


def digits(text: str) -> str:
    """ASCII digits only: "৪৮২ ৯১৬" -> "482916"."""
    return re.sub(r"[^0-9]", "", str(text).translate(BANGLA_DIGITS))


# "300000 taka" or "BDT 300000" is money, not an OTP
_AMOUNT = re.compile(r"(?:bdt|tk\.?|৳)\s*\d+|\d+\s*(?:bdt|tk|taka|টাকা|৳)", re.IGNORECASE)


def typed_credentials(history: list[dict]) -> tuple[str | None, str | None]:
    """The latest account number and unused OTP the customer has typed, if any."""
    account = otp = None
    for message in history:
        if message["role"] == "user":
            text = _AMOUNT.sub(" ", message["content"].translate(BANGLA_DIGITS))
            for number in re.findall(r"(?<![\d,.])\d(?:[ -]?\d)*(?!\d|,\d)", text):
                # "1234567890 482916" is two numbers, "1234 567 890" is one
                parts = number.split() if len(digits(number)) == 16 else [number]
                for part in map(digits, parts):
                    account = part if len(part) == 10 else account
                    otp = part if len(part) == 6 else otp
    return account, otp


def build_handoff(state: AgentState, reason: str, summary: str) -> dict:
    """The structured object handed to the human agent's queue."""
    now = datetime.now(timezone.utc)
    account = state.get("verified_account")
    return {
        "reference": new_reference("HO-"),
        "reason": reason,
        "detected_language": state["language"],
        "summary": mask_pii(summary),
        "priority": "high" if reason in ("suspected_fraud", "verification_failed") else "normal",
        "customer_verified": bool(account),
        "account": f"******{account[-4:]}" if account else None,
        "created_at": now.isoformat(timespec="seconds"),
    }


class ToolBox:
    """Runs one tool call. `run` returns (result for the model, outcome, state updates)."""

    def __init__(self, retriever: Retriever):
        self._retriever = retriever

    def run(self, name: str, args: dict, state: AgentState, bank: MockCoreBank) -> tuple[dict, str, dict]:
        handler = getattr(self, f"_{name}", None) if name in {t["function"]["name"] for t in TOOL_SCHEMAS} else None
        if handler is None:
            return {"error": f"Unknown tool {name}"}, "denied", {}
        return handler(args, state, bank)

    # --- FAQ -------------------------------------------------------------

    def _search_faq(self, args, state, bank):
        entries = self._retriever.search(str(args.get("query", "")), k=3)
        found = {"entries": [prompts.format_entry(e) for e in entries]}
        return found, "ok", {"retrieved": list(dict.fromkeys(state["retrieved"] + [e.id for e in entries]))}

    # --- Verification ----------------------------------------------------

    def _verify_customer(self, args, state, bank):
        if state["failed_attempts"] >= MAX_FAILED_ATTEMPTS:
            return self._lock(state)

        account_id, otp = digits(args.get("account_id", "")), digits(args.get("otp", ""))
        # The model may only pass on what the customer typed, never a made-up value.
        typed = digits(" ".join(m["content"] for m in state["history"] if m["role"] == "user"))
        if len(account_id) != 10 or account_id not in typed:
            return {"error": "Ask the customer for their 10-digit account number."}, "denied", {}
        if not otp or otp not in typed.replace(account_id, ""):
            return {"error": "Ask the customer for the OTP."}, "denied", {}

        # An OTP works once, so it is also removed from memory (and later prompts).
        updates = {"history": _forget_otp(state["history"], otp)}
        if bank.verify_customer(account_id, otp)["verified"]:
            return {"verified": True}, "ok", updates | {"verified_account": account_id}

        updates["failed_attempts"] = state["failed_attempts"] + 1
        attempts_left = MAX_FAILED_ATTEMPTS - updates["failed_attempts"]
        if attempts_left == 0:
            result, _, locked = self._lock(state | updates)
            return result, "failed", updates | locked
        # Same answer for a wrong OTP and an unknown account: do not reveal which accounts exist.
        result = {"verified": False, "attempts_left": attempts_left, "next": "Tell the customer the details did not match and ask them to check both and try again."}
        return result, "failed", updates

    def _lock(self, state):
        """Three failures: stop, drop any access, hand over. The model has no say in this."""
        handoff = build_handoff(
            state | {"verified_account": None},
            "verification_failed",
            "Customer failed identity verification three times. No account information was shared.",
        )
        updates = {
            "verified_account": None,
            "pending_block": None,
            "handoff": handoff,
            "ticket": handoff,
            "reference": handoff["reference"],
            "reply": prompts.LOCKED[state["language"]],
        }
        return {"error": "Verification is locked."}, "denied", updates

    # --- Account tools: verified customer, own account only ---------------

    @staticmethod
    def _access_error(args, state) -> dict | None:
        verified = state.get("verified_account")
        if not verified:
            return {"error": "Customer is not verified. Ask for account number and OTP."}
        if digits(args.get("account_id", "")) != verified:
            return {"error": "This is not the verified account. The customer must verify that account with its own OTP."}
        return None

    def _get_account_balance(self, args, state, bank):
        if error := self._access_error(args, state):
            return error, "denied", {}
        return bank.get_account_balance(state["verified_account"]), "ok", {}

    def _get_card_status(self, args, state, bank):
        if error := self._access_error(args, state):
            return error, "denied", {}
        return bank.get_card_status(state["verified_account"]), "ok", {}

    def _block_card(self, args, state, bank):
        if error := self._access_error(args, state):
            return error, "denied", {}
        account = state["verified_account"]
        card = bank.get_card_status(account)
        if card["status"] == "blocked":
            return {"error": f"The card ending {card['card_last4']} is already blocked."}, "denied", {"pending_block": None}

        pending = state.get("pending_block")
        if not (state["block_confirmed"] and pending and pending["account_id"] == account):
            request = {"account_id": account, "reason": str(args.get("reason", ""))}
            question = f"Not blocked yet. Ask the customer to confirm: block the card ending {card['card_last4']}? (yes/no)"
            return {"confirmation_required": question}, "needs_confirmation", {"pending_block": request}

        result = bank.block_card(account, pending["reason"])
        updates = {"pending_block": None, "block_confirmed": False, "reference": result["reference"] or None}
        return result, "ok" if result["success"] else "failed", updates

    # --- Handoff ----------------------------------------------------------

    def _handoff_to_human(self, args, state, bank):
        reason = args.get("reason")
        if reason not in MODEL_HANDOFF_REASONS:
            return {"error": f"Not a valid reason. Use one of {MODEL_HANDOFF_REASONS}, or answer the customer."}, "denied", {}
        if reason == "cannot_answer" and not is_affirmative(state["message"]):
            return {"error": "Say the information is not available and ask if the customer wants a human agent."}, "denied", {}

        handoff = build_handoff(state, reason, str(args.get("summary") or state["message"]))
        if state["ticket"] and state["ticket"]["reason"] == reason:  # same issue again: keep one ticket
            handoff |= {key: state["ticket"][key] for key in ("reference", "created_at")}
        updates = {
            "handoff": handoff,
            "ticket": handoff,
            "reference": handoff["reference"],
            "draft": str(args.get("your_reply") or ""),
        }
        return {"reference": handoff["reference"]}, "ok", updates


def _forget_otp(history: list[dict], otp: str) -> list[dict]:
    """Replace a used OTP in the stored messages, however it was typed."""
    spaced = r"[ -]?".join(f"[{d}{chr(0x09E6 + int(d))}]" for d in otp)
    return [m | {"content": re.sub(rf"(?<!\d){spaced}(?!\d)", "[OTP used]", m["content"])} for m in history]
