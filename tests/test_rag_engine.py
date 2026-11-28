"""Tests for Hybrid BM25 + Dense Vector + RRF RAG engine."""

from pathlib import Path

from finops_agent.config import PROJECT_ROOT
from finops_agent.rag_engine import HybridRAGEngine


def test_hybrid_rag_indexes_and_retrieves_yooz_policy() -> None:
    engine = HybridRAGEngine(PROJECT_ROOT / "knowledge_base")
    assert len(engine.chunks) >= 8
    hits = engine.search("Yooz invoice dual approval over GBP 15000", top_k=3)
    assert len(hits) == 3
    assert hits[0].chunk.source_file == "ap_invoice_approval_policy.md"
    assert "15,000" in hits[0].chunk.text


def test_hybrid_rag_retrieves_concur_hotel_cap() -> None:
    engine = HybridRAGEngine(Path(PROJECT_ROOT / "knowledge_base"))
    hits = engine.search("Central London hotel cap per night SAP Concur", top_k=2)
    assert any(h.chunk.source_file == "concur_expense_policy.md" for h in hits)
    assert any("240" in h.chunk.text for h in hits)
