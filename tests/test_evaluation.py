"""The evaluation must not count an unavailable model as a wrong answer."""

import json
from pathlib import Path

import pytest

from evaluation.run_eval import ModelsUnavailable, Pacer, case_passed, check_turn, run_case
from tests.conftest import all_models_failed

CASES = json.loads(Path("evaluation/cases.json").read_text(encoding="utf-8"))
NPSB = next(c for c in CASES if c["id"] == "S10")


def test_case_file_meets_the_brief():
    assert len(CASES) >= 25 and sum(c["source"] == "seed" for c in CASES) == 10
    assert len({c["id"] for c in CASES}) == len(CASES)


def test_good_and_bad_answers_are_told_apart(make_service):
    good = run_case(make_service("Up to BDT 300,000 per day via NPSB [F05]."), NPSB, Pacer(10**9))
    bad = run_case(make_service("You can send a lot per day."), NPSB, Pacer(10**9))
    assert case_passed(good) and not case_passed(bad)


def test_bangla_digits_count_as_the_same_number():
    reply = {"reply": "দৈনিক ৩,০০,০০০ টাকা [F05]", "citations": [{"id": "F05"}]}
    assert check_turn({"must": ["300000"], "cite": ["F05"]}, reply) == []


def test_unavailable_models_stop_the_run(make_service):
    with pytest.raises(ModelsUnavailable):
        run_case(make_service(all_models_failed), NPSB, Pacer(10**9))
