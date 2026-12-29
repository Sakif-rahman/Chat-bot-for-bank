"""Offline retrieval check: hit@k and MRR for each retrieval mode. No LLM calls.

    python -m evaluation.eval_retrieval
"""

import json
import sys
from pathlib import Path

from backend.language import detect_language
from backend.rag import FaqEntry, Retriever, load_faq

QUERIES = json.loads(Path(__file__).with_name("retrieval_queries.json").read_text(encoding="utf-8"))


def evaluate(retriever: Retriever) -> dict:
    ranks, misses = [], []
    for query, expected in QUERIES:
        ids = [e.id for e in retriever.search(query, k=15)]
        rank = ids.index(expected) + 1
        ranks.append((detect_language(query), rank))
        if rank > 4:
            misses.append((query, expected, rank))

    def hit(k, language=None):
        chosen = [r for lang, r in ranks if language in (None, lang)]
        return sum(r <= k for r in chosen) / len(chosen)

    return {
        "hit@1": hit(1),
        "hit@4": hit(4),
        "hit@4 en": hit(4, "en"),
        "hit@4 bn": hit(4, "bn"),
        "hit@4 banglish": hit(4, "banglish"),
        "MRR": sum(1 / r for _, r in ranks) / len(ranks),
        "misses": misses,
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    plain = [FaqEntry(e.id, e.question, e.answer, ()) for e in load_faq()]
    print(f"{len(QUERIES)} queries, 3 per FAQ (English, Banglish, Bangla)")
    for label, entries in (("FAQ text only", plain), ("with search phrases", None)):
        for mode in ("lexical", "dense", "hybrid"):
            result = evaluate(Retriever(entries, mode))
            misses = result.pop("misses")
            print(f"{label:20} {mode:8}", "  ".join(f"{k} {v:.2f}" for k, v in result.items()))
            for miss in misses if mode == "hybrid" else []:
                print("    miss:", miss)
