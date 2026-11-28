"""Structured LLMOps trace logging (Langfuse/OpenTelemetry-compatible JSONL schema)."""

from __future__ import annotations

import datetime
import json
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class LLMOpsTrace:
    """Audit record emitted for every agent invocation."""

    trace_id: str
    timestamp_utc: str
    provider: str
    model: str
    prompt_version: str
    intent: str
    question: str
    latency_ms: float
    tokens_est: int
    guardrail_status: str
    sql_executed: str | None
    row_count: int
    citations: list[str]
    status: str


class TraceLogger:
    """Append-only JSONL telemetry sink with recent-trace inspection for dashboards/APIs."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, trace: LLMOpsTrace) -> None:
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(trace), ensure_ascii=False) + "\n")

    def read_recent(self, limit: int = 25) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        lines = self.log_path.read_text(encoding="utf-8").splitlines()
        return [json.loads(ln) for ln in lines[-limit:] if ln.strip()][::-1]


def new_trace_id() -> str:
    return f"tr_{uuid.uuid4().hex[:12]}"


def utc_now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()
