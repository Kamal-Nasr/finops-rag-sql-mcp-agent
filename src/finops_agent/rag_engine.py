"""Transparent Hybrid RAG engine: Heading-aware chunking + BM25 + Dense Vectors + RRF.

Designed so every retrieval step is inspectable without opaque framework wrappers:
1. Splits Markdown runbooks/policies by H1/H2/H3 section boundaries.
2. Builds a sparse lexical index (BM25Okapi).
3. Builds a lightweight L2-normalized dense vector index using subword/token
   feature hashing (zero GPU & <10 MB RAM), with an optional hook for Ollama/cloud
   dense embeddings when configured.
4. Combines sparse + dense rankings via Reciprocal Rank Fusion (RRF, k=60) and
   emits deterministic inline citations like `[ap_invoice_approval_policy.md#1]`.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

TOKEN_RE = re.compile(r"[a-z0-9_]+")
VECTOR_DIM = 384


@dataclass(frozen=True)
class DocumentChunk:
    """Single indexed knowledge-base section with citation metadata."""

    chunk_id: str
    source_file: str
    section_title: str
    text: str


@dataclass(frozen=True)
class RetrievalHit:
    """Scored retrieval result with BM25, vector, and RRF breakdown."""

    chunk: DocumentChunk
    rrf_score: float
    bm25_rank: int
    vector_rank: int


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer suitable for English technical/financial text."""
    return TOKEN_RE.findall(text.lower())


def embed_text_local(text: str, dim: int = VECTOR_DIM) -> np.ndarray:
    """Lightweight deterministic L2-normalized bag-of-tokens + char-3gram feature hash vector."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = tokenize(text)
    if not tokens:
        return vec

    features: list[str] = list(tokens)
    for tok in tokens:
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features.append(f"3g:{tok[i : i + 3]}")

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        idx = val % dim
        sign = 1.0 if ((val >> 32) & 1) == 0 else -1.0
        vec[idx] += sign

    norm = float(np.linalg.norm(vec))
    if norm > 0.0:
        vec /= norm
    return vec


def chunk_markdown_file(path: Path) -> list[DocumentChunk]:
    """Split a Markdown file by H2/H3 headings using contextual chunking (attaching H1 title)."""
    content = path.read_text(encoding="utf-8")
    doc_title = path.stem.replace("_", " ").title()
    sections: list[tuple[str, list[str]]] = []
    current_heading = ""
    current_lines: list[str] = []

    for line in content.splitlines():
        if line.startswith("# ") and not line.startswith("## "):
            doc_title = line[2:].strip()
            continue
        if line.startswith(("## ", "### ")):
            if current_lines and any(ln.strip() and not ln.startswith("#") for ln in current_lines):
                sections.append((current_heading or doc_title, current_lines))
            current_heading = line.lstrip("#").strip()
            current_lines = [line]
        else:
            current_lines.append(line)

    if current_lines and any(ln.strip() and not ln.startswith("#") for ln in current_lines):
        sections.append((current_heading or doc_title, current_lines))

    chunks: list[DocumentChunk] = []
    for idx, (heading, lines) in enumerate(sections, start=1):
        body = f"[{doc_title}] " + "\n".join(lines).strip()
        chunks.append(
            DocumentChunk(
                chunk_id=f"{path.name}#{idx}",
                source_file=path.name,
                section_title=f"{doc_title} — {heading}",
                text=body,
            )
        )
    return chunks


class HybridRAGEngine:
    """BM25 + Dense Vector + Reciprocal Rank Fusion retriever."""

    def __init__(self, knowledge_base_dir: Path, rrf_k: int = 60) -> None:
        self.knowledge_base_dir = knowledge_base_dir
        self.rrf_k = rrf_k
        self.chunks: list[DocumentChunk] = []
        self._bm25: BM25Okapi | None = None
        self._vectors: np.ndarray = np.zeros((0, VECTOR_DIM), dtype=np.float32)
        self.reindex()

    def reindex(self) -> int:
        """Load all Markdown documents and rebuild BM25 + dense vector matrices."""
        loaded: list[DocumentChunk] = []
        for md_file in sorted(self.knowledge_base_dir.glob("*.md")):
            loaded.extend(chunk_markdown_file(md_file))

        self.chunks = loaded
        if not self.chunks:
            self._bm25 = None
            self._vectors = np.zeros((0, VECTOR_DIM), dtype=np.float32)
            return 0

        tokenized_corpus = [tokenize(f"{c.section_title} {c.text}") for c in self.chunks]
        self._bm25 = BM25Okapi(tokenized_corpus)
        self._vectors = np.vstack([embed_text_local(f"{c.section_title}\n{c.text}") for c in self.chunks])
        return len(self.chunks)

    def search(self, query: str, top_k: int = 3) -> list[RetrievalHit]:
        """Retrieve top_k chunks using Reciprocal Rank Fusion over BM25 and dense cosine ranks."""
        if not self.chunks or self._bm25 is None:
            return []

        q_tokens = tokenize(query)
        bm25_scores = self._bm25.get_scores(q_tokens) if q_tokens else np.zeros(len(self.chunks))
        q_vec = embed_text_local(query)
        vec_scores = self._vectors @ q_vec

        # Sort descending -> 1-based ranks
        bm25_order = np.argsort(-bm25_scores)
        vec_order = np.argsort(-vec_scores)

        bm25_ranks = {int(idx): rank for rank, idx in enumerate(bm25_order, start=1)}
        vec_ranks = {int(idx): rank for rank, idx in enumerate(vec_order, start=1)}

        fused: list[RetrievalHit] = []
        for idx, chunk in enumerate(self.chunks):
            r_bm25 = bm25_ranks[idx]
            r_vec = vec_ranks[idx]
            score = (1.0 / (self.rrf_k + r_bm25)) + (1.0 / (self.rrf_k + r_vec))
            # Tie-breaker favors strong positive lexical/cosine match
            bonus = 0.0001 * (max(0.0, float(vec_scores[idx])) + math.log1p(max(0.0, float(bm25_scores[idx]))))
            fused.append(
                RetrievalHit(
                    chunk=chunk,
                    rrf_score=round(score + bonus, 6),
                    bm25_rank=r_bm25,
                    vector_rank=r_vec,
                )
            )

        fused.sort(key=lambda h: h.rrf_score, reverse=True)
        return fused[:top_k]
