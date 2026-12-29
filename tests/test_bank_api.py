import pytest

from backend.bank_api import AccountNotFound, MockCoreBank
from tests.conftest import FATEMA, OTP, RAHIM


@pytest.mark.parametrize(
    "account, otp, expected",
    [(RAHIM, OTP, True), (RAHIM, "000000", False), ("0000000000", OTP, False), (RAHIM, "", False)],
)
def test_verify_customer(account, otp, expected):
    assert MockCoreBank().verify_customer(account, otp) == {"verified": expected}


@pytest.mark.parametrize(
    "account, balance, status, last4, card",
    [
        (RAHIM, 45250.75, "active", "4521", "active"),
        (FATEMA, 120000.00, "active", "7788", "blocked"),
        ("9988776655", 3410.00, "dormant", "1093", "active"),
    ],
)
def test_sample_data_matches_appendix_b(account, balance, status, last4, card):
    bank = MockCoreBank()
    assert bank.get_account_balance(account) == {
        "account_id": account,
        "currency": "BDT",
        "available_balance": balance,
        "status": status,
    }
    assert bank.get_card_status(account) == {"card_last4": last4, "status": card}


def test_block_card_changes_status_and_returns_reference():
    bank = MockCoreBank()
    result = bank.block_card(RAHIM, "lost")
    assert result["success"] and result["reference"].startswith("BLK-")
    assert bank.get_card_status(RAHIM)["status"] == "blocked"
    assert bank.block_card(RAHIM, "again") == {"success": False, "reference": ""}


def test_banks_are_isolated_and_unknown_account_raises():
    MockCoreBank().block_card(RAHIM, "lost")
    assert MockCoreBank().get_card_status(RAHIM)["status"] == "active"
    with pytest.raises(AccountNotFound):
        MockCoreBank().get_account_balance("0000000000")
