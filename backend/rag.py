"""Retrieval over the FAQ (the "R" in RAG).

Two signals are combined:
  * dense   - multilingual-e5-small embeddings: understands meaning, English <-> Bangla
  * lexical - character trigram TF-IDF: robust for Banglish, whose spelling varies
              ("korbo / korbu / krbo") and which embedding models hardly know

With 15 entries a numpy dot product *is* the vector store; a database would add
moving parts and no accuracy. `Retriever.search` is the only method to replace
when the knowledge base grows.
"""

import json
import logging
import math
from collections import Counter
from dataclasses import dataclass

import numpy as np

from backend.config import DATA_DIR, ROOT
from backend.privacy import log_event

EMBEDDING_MODEL = "Xenova/multilingual-e5-small"


@dataclass(frozen=True)
class FaqEntry:
    id: str
    question: str
    answer: str
    search_phrases: tuple[str, ...]  # used for the index only, never shown to the LLM

    def index_texts(self) -> list[str]:
        return [self.question, self.answer, *self.search_phrases]


def load_faq(path=DATA_DIR / "faq.json") -> list[FaqEntry]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [FaqEntry(r["id"], r["question"], r["answer"], tuple(r["search_phrases"])) for r in rows]


class LexicalIndex:
    """Cosine similarity between TF-IDF vectors of character trigrams."""

    def __init__(self, texts: list[str]):
        grams = [self._trigrams(t) for t in texts]
        df = Counter(g for doc in grams for g in doc)
        self._idf = {g: math.log((1 + len(texts)) / (1 + n)) + 1 for g, n in df.items()}
        self._vectors = [self._weigh(doc) for doc in grams]

    @staticmethod
    def _trigrams(text: str) -> Counter:
        grams = Counter()
        for word in text.lower().split():
            padded = f" {word.strip('?.,!।:;\"()')} "
            grams.update(padded[i : i + 3] for i in range(max(len(padded) - 2, 1)))
        return grams

    def _weigh(self, grams: Counter) -> dict[str, float]:
        vector = {g: (1 + math.log(n)) * self._idf[g] for g, n in grams.items() if g in self._idf}
        norm = math.sqrt(sum(w * w for w in vector.values())) or 1.0
        return {g: w / norm for g, w in vector.items()}

    def scores(self, query: str) -> np.ndarray:
        q = self._weigh(self._trigrams(query))
        return np.array([sum(w * doc.get(g, 0.0) for g, w in q.items()) for doc in self._vectors])


class DenseIndex:
    """Cosine similarity between sentence embeddings (ONNX, CPU, about 120 MB)."""

    def __init__(self, texts: list[str]):
        from fastembed import TextEmbedding
        from fastembed.common.model_description import ModelSource, PoolingType

        if EMBEDDING_MODEL not in {m["model"] for m in TextEmbedding.list_supported_models()}:
            TextEmbedding.add_custom_model(
                model=EMBEDDING_MODEL,
                pooling=PoolingType.MEAN,
                normalization=True,
                sources=ModelSource(hf=EMBEDDING_MODEL),
                dim=384,
                model_file="onnx/model_quantized.onnx",
            )
        self._model = TextEmbedding(EMBEDDING_MODEL, cache_dir=str(ROOT / ".cache" / "fastembed"))
        self._matrix = self._embed([f"passage: {t}" for t in texts])

    def _embed(self, texts: list[str]) -> np.ndarray:
        return np.array(list(self._model.embed(texts)))

    def scores(self, query: str) -> np.ndarray:
        return self._matrix @ self._embed([f"query: {query}"])[0]


class Retriever:
    def __init__(self, entries: list[FaqEntry] | None = None, mode: str = "hybrid"):
        self.entries = entries or load_faq()
        self.by_id = {e.id: e for e in self.entries}
        # Every FAQ is indexed several times (question, answer, phrases); best match counts.
        rows = [(i, text) for i, e in enumerate(self.entries) for text in e.index_texts()]
        self._owner = np.array([i for i, _ in rows])
        texts = [text for _, text in rows]

        self._indexes = []
        if mode in ("hybrid", "lexical"):
            self._indexes.append(LexicalIndex(texts))
        if mode in ("hybrid", "dense"):
            try:
                self._indexes.append(DenseIndex(texts))
            except Exception as error:  # e.g. model download blocked: degrade, do not die
                if mode == "dense":
                    raise
                log_event("embedding_model_unavailable", logging.WARNING, error=repr(error))
        self.mode = "hybrid" if len(self._indexes) == 2 else mode if mode != "hybrid" else "lexical"

    def _ranking(self, index, query: str) -> list[int]:
        text_scores = index.scores(query)
        best = [text_scores[self._owner == i].max() for i in range(len(self.entries))]
        return [int(i) for i in np.argsort(best)[::-1]]

    def search(self, query: str, k: int = 4) -> list[FaqEntry]:
        """Top-k entries by reciprocal rank fusion of the available indexes."""
        fused = Counter()
        for index in self._indexes:
            for rank, i in enumerate(self._ranking(index, query)):
                fused[i] += 1 / (10 + rank)
        return [self.entries[i] for i, _ in fused.most_common(k)]
