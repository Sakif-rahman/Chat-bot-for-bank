import json

import pytest

from backend.config import DATA_DIR
from backend.rag import Retriever, load_faq
from evaluation.eval_retrieval import evaluate


def test_knowledge_base_is_complete():
    assert [e.id for e in load_faq()] == [f"F{n:02}" for n in range(1, 16)]
    assert len(json.loads((DATA_DIR / "accounts.json").read_text(encoding="utf-8"))["accounts"]) == 3


@pytest.mark.parametrize(
    "query, expected",
    [
        ("What documents do I need to open a savings account?", "F01"),
        ("আমার ক্রেডিট কার্ডের বিল কবে দিতে হবে?", "F09"),
        ("amar card hariye geche, ki korbo?", "F04"),
        ("What is the daily NPSB transfer limit?", "F05"),
    ],
)
def test_seed_questions_with_lexical_search(retriever, query, expected):
    assert expected in [e.id for e in retriever.search(query)]


def test_hybrid_quality_on_all_retrieval_queries():
    result = evaluate(Retriever(mode="hybrid"))
    assert result["hit@4"] >= 0.95, result["misses"]


def test_falls_back_to_lexical_when_the_embedding_model_is_unavailable(monkeypatch):
    def broken(*args):
        raise OSError("no network")

    monkeypatch.setattr("backend.rag.DenseIndex", broken)
    degraded = Retriever(mode="hybrid")
    assert degraded.mode == "lexical"
    assert degraded.search("NPSB limit")[0].id == "F05"
