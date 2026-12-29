"""PII masking and structured (JSON lines) logging.

Masking happens inside the log formatter, so no call site can forget it.
"""

import json
import logging
import re
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

# "OTP is 1234", "ওটিপি: ৪৮২৯১৬" - short codes are masked only next to such a word.
_OTP_IN_CONTEXT = re.compile(r"(?i)((?:otp|pin|code|ওটিপি|পিন|কোড)\D{0,20})(\d(?:[ -]?\d){3,7})(?!\d)")
# Any run of 6+ digits, also with spaces or dashes ("+880 1712-345678").
# \d matches Bangla digits too. Amounts such as 300,000 contain a comma and survive.
_LONG_NUMBER = re.compile(r"(?<![\d.,])\+?\d(?:[ -]?\d){5,}(?!\d)")

_SAFE_FIELDS = {"ts", "level", "event", "session", "model", "latency_ms"}
_SECRET_FIELDS = {"otp", "api_key"}


def _mask_number(match: re.Match) -> str:
    digits = re.sub(r"\D", "", match.group())
    if len(digits) <= 8:  # OTP-sized: show nothing
        return "[OTP]"
    return "*" * (len(digits) - 4) + digits[-4:]  # account, phone, card: last 4


def mask_pii(text: str) -> str:
    text = _OTP_IN_CONTEXT.sub(lambda m: m.group(1) + "[OTP]", text)
    return _LONG_NUMBER.sub(_mask_number, text)


def mask_value(value, key: str = ""):
    """Recursively mask every string in a log record."""
    if key in _SECRET_FIELDS:
        return "[MASKED]"
    if key in _SAFE_FIELDS or value is None or isinstance(value, bool):
        return value
    if isinstance(value, dict):
        return {k: mask_value(v, k) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask_value(v) for v in value]
    if isinstance(value, (int, float)):
        return value if abs(value) < 100_000 else mask_pii(str(value))
    return mask_pii(str(value))


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "event": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        return json.dumps(mask_value(entry), ensure_ascii=False)


logger = logging.getLogger("nodi_bank")


def setup_logging(log_dir: str) -> None:
    if logger.handlers:
        return
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    handlers = [
        logging.StreamHandler(),
        RotatingFileHandler(Path(log_dir) / "agent.jsonl", maxBytes=2_000_000, backupCount=3, encoding="utf-8"),
    ]
    for handler in handlers:
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def log_event(event: str, level: int = logging.INFO, **fields) -> None:
    logger.log(level, event, extra={"fields": fields})
