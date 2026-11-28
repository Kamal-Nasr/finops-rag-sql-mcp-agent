"""Core FinOps Agent orchestrating Hybrid RAG, Guardrailed Text-to-SQL, and LLMOps tracing."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from finops_agent.config import AgentSettings
from finops_agent.llm_provider import LLMProvider, build_llm_provider
from finops_agent.rag_engine import HybridRAGEngine, RetrievalHit
from finops_agent.telemetry import LLMOpsTrace, TraceLogger, new_trace_id, utc_now_iso
from finops_agent.warehouse import FinOpsWarehouse, SQLExecutionResult

SQL_INTENT_KEYWORDS = (
    "total",
    "spend",
    "sum",
    "count",
    "top ",
    "highest",
    "average",
    "breakdown",
    "department",
    "cost center",
    "budget",
    "how much",
    "list ",
    "show ",
    "which vendor",
    "transactions",
    "currency",
    "tier 3",
    "tier_3",
    "drop table",
    "delete from",
    "update ",
    "insert into",
    "select ",
    "pragma",
    "read_csv",
)

POLICY_INTENT_KEYWORDS = (
    "policy",
    "threshold",
    "approval",
    "sign-off",
    "receipt",
    "hotel",
    "cap",
    "vat",
    "sla",
    "quarantine",
    "duplicate",
    "weekend",
    "stale",
    "cut-off",
    "cutoff",
    "schedule",
    "22:00",
    "17:00",
    "rule",
    "runbook",
    "why",
    "how does",
    "what time",
    "export",
    "nightly",
    "explain",
)


@dataclass(frozen=True)
class AgentResponse:
    """Complete auditable answer returned by FinOpsAgent."""

    trace_id: str
    intent: str
    answer: str
    provider: str
    model: str
    latency_ms: float
    citations: list[str] = field(default_factory=list)
    retrieved_chunks: list[dict[str, Any]] = field(default_factory=list)
    sql_query: str | None = None
    guardrail_allowed: bool | None = None
    guardrail_reason: str | None = None
    sql_rows: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


def classify_intent(question: str) -> str:
    """Route incoming natural-language requests to policy_rag, sql_analytics, or hybrid."""
    q = question.lower()
    wants_sql = any(kw in q for kw in SQL_INTENT_KEYWORDS)
    wants_policy = any(kw in q for kw in POLICY_INTENT_KEYWORDS)
    if wants_sql and wants_policy:
        return "hybrid"
    if wants_sql:
        return "sql_analytics"
    return "policy_rag"


class FinOpsAgent:
    """Transparent end-to-end Data & AI Agent with zero opaque framework abstractions."""

    def __init__(
        self,
        settings: AgentSettings | None = None,
        provider: LLMProvider | None = None,
    ) -> None:
        self.settings = settings or AgentSettings()
        self.warehouse = FinOpsWarehouse(
            db_path=self.settings.duckdb_path,
            max_rows=self.settings.max_sql_rows,
        )
        self.rag = HybridRAGEngine(self.settings.knowledge_base_dir)
        self.llm = provider or build_llm_provider(self.settings)
        self.telemetry = TraceLogger(self.settings.trace_log_path)

    def _schema_prompt(self) -> str:
        return json.dumps(self.warehouse.inspect_schema(), indent=2)

    def ask(self, question: str, top_k: int = 3) -> AgentResponse:
        t0 = time.perf_counter()
        trace_id = new_trace_id()
        intent = classify_intent(question)

        hits: list[RetrievalHit] = []
        policy_context = ""
        citations: list[str] = []
        sql_result: SQLExecutionResult | None = None
        sql_text: str | None = None
        tokens_est = 0
        guardrail_status = "not_applicable"
        status = "ok"
        error_msg: str | None = None

        # Step 1: Hybrid RAG retrieval (for policy or hybrid intents)
        if intent in ("policy_rag", "hybrid"):
            hits = self.rag.search(question, top_k=top_k)
            citations = [h.chunk.chunk_id for h in hits]
            policy_context = "\n\n".join(
                f"[{h.chunk.chunk_id}] ({h.chunk.section_title}):\n{h.chunk.text}" for h in hits
            )

        # Step 2: Guardrailed Text-to-SQL (for sql or hybrid intents)
        if intent in ("sql_analytics", "hybrid"):
            sql_gen = self.llm.generate_sql(question, self._schema_prompt())
            tokens_est += sql_gen.tokens_est
            sql_text = sql_gen.text
            sql_result = self.warehouse.execute_guarded_sql(sql_text)
            if not sql_result.verdict.allowed:
                guardrail_status = "blocked"
                status = "blocked_by_guardrail"
                error_msg = sql_result.verdict.reason
            else:
                guardrail_status = "allowed"
                sql_text = sql_result.verdict.sanitized_sql
                if sql_result.error:
                    status = "sql_error"
                    error_msg = sql_result.error

        # Step 3: Grounded synthesis (or explicit guardrail refusal)
        if guardrail_status == "blocked":
            answer = (
                f"Blocked by SQL Safety Guardrail: {error_msg} "
                "Only read-only SELECT queries against allowlisted Gold Star Schema tables are permitted."
            )
            sql_rows: list[dict[str, Any]] = []
        else:
            sql_rows = sql_result.rows if sql_result else []
            synth = self.llm.synthesize_answer(
                question=question,
                policy_context=policy_context,
                sql_query=sql_text,
                sql_rows=sql_rows,
            )
            tokens_est += synth.tokens_est
            answer = synth.text

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self.telemetry.emit(
            LLMOpsTrace(
                trace_id=trace_id,
                timestamp_utc=utc_now_iso(),
                provider=self.llm.provider_name,
                model=self.llm.model_name,
                prompt_version=self.settings.prompt_version,
                intent=intent,
                question=question,
                latency_ms=latency_ms,
                tokens_est=tokens_est,
                guardrail_status=guardrail_status,
                sql_executed=sql_text if guardrail_status == "allowed" else None,
                row_count=len(sql_rows),
                citations=citations,
                status=status,
            )
        )

        return AgentResponse(
            trace_id=trace_id,
            intent=intent,
            answer=answer,
            provider=self.llm.provider_name,
            model=self.llm.model_name,
            latency_ms=latency_ms,
            citations=citations,
            retrieved_chunks=[
                {
                    "chunk_id": h.chunk.chunk_id,
                    "source_file": h.chunk.source_file,
                    "section_title": h.chunk.section_title,
                    "rrf_score": h.rrf_score,
                    "bm25_rank": h.bm25_rank,
                    "vector_rank": h.vector_rank,
                }
                for h in hits
            ],
            sql_query=sql_text,
            guardrail_allowed=sql_result.verdict.allowed if sql_result else None,
            guardrail_reason=sql_result.verdict.reason if sql_result else None,
            sql_rows=sql_rows,
            error=error_msg,
        )
