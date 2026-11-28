"""Runtime configuration for the FinOps Hybrid RAG & SQL MCP Agent."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROJECT_A_GOLD_DEFAULT = (
    PROJECT_ROOT.parent / "finops-ssis-to-lakehouse-medallion" / "data" / "gold" / "finops_gold.duckdb"
)


@dataclass(frozen=True)
class AgentSettings:
    """Environment-driven settings supporting zero-cost offline, free cloud APIs, and local Ollama."""

    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "deterministic").lower())
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"))
    ollama_base_url: str = field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://192.168.81.103:11434/v1"))
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "qwen2.5-coder:14b"))
    ollama_embed_model: str = field(default_factory=lambda: os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text"))
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    knowledge_base_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "knowledge_base")
    duckdb_path: Path = field(default_factory=lambda: _resolve_duckdb_path())
    trace_log_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("FINOPS_TRACE_LOG", str(PROJECT_ROOT / "traces" / "llmops_traces.jsonl"))
        )
    )
    prompt_version: str = "v1.0.0"
    max_sql_rows: int = 100


def _resolve_duckdb_path() -> Path:
    explicit = os.getenv("FINOPS_DUCKDB_PATH", "").strip()
    if explicit:
        return Path(explicit)
    if PROJECT_A_GOLD_DEFAULT.exists():
        return PROJECT_A_GOLD_DEFAULT
    return PROJECT_ROOT / "data" / "finops_gold.duckdb"
