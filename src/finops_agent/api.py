"""FastAPI production REST service for the FinOps Hybrid RAG & SQL Agent."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from finops_agent import __version__
from finops_agent.agent import FinOpsAgent

app = FastAPI(
    title="FinOps Hybrid RAG & Guardrailed Text-to-SQL MCP Agent",
    version=__version__,
    description=(
        "Enterprise financial analytics & policy copilot combining BM25+Vector RRF RAG, "
        "sqlglot AST read-only SQL governance, MCP tooling, and LLMOps observability."
    ),
)

_agent: FinOpsAgent | None = None


def get_agent() -> FinOpsAgent:
    global _agent
    if _agent is None:
        _agent = FinOpsAgent()
    return _agent


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=10)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    top_k: int = Field(default=3, ge=1, le=10)


@app.get("/health")
def health() -> dict[str, Any]:
    agent = get_agent()
    return {
        "status": "ok",
        "version": __version__,
        "provider": agent.llm.provider_name,
        "model": agent.llm.model_name,
        "indexed_chunks": len(agent.rag.chunks),
        "duckdb_path": str(agent.settings.duckdb_path),
    }


@app.get("/schema")
def schema() -> dict[str, Any]:
    return {"tables": get_agent().warehouse.inspect_schema()}


@app.post("/search")
def search(req: SearchRequest) -> dict[str, Any]:
    hits = get_agent().rag.search(req.query, top_k=req.top_k)
    return {
        "query": req.query,
        "results": [
            {
                "chunk_id": h.chunk.chunk_id,
                "source_file": h.chunk.source_file,
                "section_title": h.chunk.section_title,
                "rrf_score": h.rrf_score,
                "bm25_rank": h.bm25_rank,
                "vector_rank": h.vector_rank,
                "text": h.chunk.text,
            }
            for h in hits
        ],
    }


@app.post("/query")
def query(req: QueryRequest) -> dict[str, Any]:
    return asdict(get_agent().ask(req.question, top_k=req.top_k))


@app.get("/traces")
def traces(limit: int = 20) -> dict[str, Any]:
    return {"traces": get_agent().telemetry.read_recent(limit=max(1, min(limit, 100)))}
