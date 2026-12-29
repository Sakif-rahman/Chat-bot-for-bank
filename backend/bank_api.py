"""Appendix B: the mock core-banking API, as local functions.

This layer is deliberately "dumb": it does what it is asked, like a real core
system. The rules about *who may call it* (verification, confirmation, three
attempts) live in `agent/tools.py`, which is the only caller.
"""

import json
import secrets

from backend.config import DATA_DIR


class AccountNotFound(Exception):
    pass


def new_reference(prefix: str) -> str:
    """Letters only, so a reference is never mistaken for an OTP or account number."""
    return prefix + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(8))


class MockCoreBank:
    """In-memory copy of the sample data. One instance per chat session, so one
    visitor blocking a card in the public demo does not affect another."""

    def __init__(self, path=DATA_DIR / "accounts.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        self._otp = data["mock_otp"]
        self._accounts = {a["account_id"]: a for a in data["accounts"]}

    def _get(self, account_id: str) -> dict:
        if account_id not in self._accounts:
            raise AccountNotFound(account_id)
        return self._accounts[account_id]

    def verify_customer(self, account_id: str, otp: str) -> dict:
        known = account_id in self._accounts
        return {"verified": known and secrets.compare_digest(otp.encode(), self._otp.encode())}

    def get_account_balance(self, account_id: str) -> dict:
        account = self._get(account_id)
        return {k: account[k] for k in ("account_id", "currency", "available_balance", "status")}

    def get_card_status(self, account_id: str) -> dict:
        account = self._get(account_id)
        return {"card_last4": account["card_last4"], "status": account["card_status"]}

    def block_card(self, account_id: str, reason: str) -> dict:
        account = self._get(account_id)
        if account["card_status"] == "blocked":
            return {"success": False, "reference": ""}
        account["card_status"] = "blocked"
        return {"success": True, "reference": new_reference("BLK-")}
