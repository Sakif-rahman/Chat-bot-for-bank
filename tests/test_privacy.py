import json
import logging

import pytest

from backend.privacy import JsonFormatter, mask_pii


@pytest.mark.parametrize(
    "text, secret",
    [
        ("My account is 1234567890.", "1234567890"),
        ("account 1234 567 890", "1234 567 890"),
        ("আমার অ্যাকাউন্ট ১২৩৪৫৬৭৮৯০", "১২৩৪৫৬৭৮৯০"),
        ("otp 482916", "482916"),
        ("482 916", "482 916"),
        ("my OTP is 1234", "1234"),
        ("ওটিপি ৪৮২৯১৬", "৪৮২৯১৬"),
        ("call me on 01712345678", "01712345678"),
        ("+880 1712-345678", "1712-345678"),
        ("card 4111 1111 1111 1111", "4111 1111 1111"),
    ],
)
def test_masks_pii(text, secret):
    assert secret not in mask_pii(text)


def test_keeps_useful_text():
    text = "Error code: 429. Fee is BDT 500, limit BDT 300,000 per day, 7 working days, 4.5%"
    assert mask_pii(text) == text
    assert mask_pii("1234567890") == "******7890"


def test_log_formatter_masks_nested_fields():
    record = logging.LogRecord("x", logging.INFO, "", 0, "tool_call", None, None)
    record.fields = {"args": {"account_id": "1234567890", "otp": "99"}, "list": ["01712345678"], "number": 1234567890}
    line = JsonFormatter().format(record)
    assert not any(s in line for s in ("1234567890", "99", "01712345678"))
    assert json.loads(line)["event"] == "tool_call"
