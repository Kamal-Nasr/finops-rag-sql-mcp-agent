"""Regression test running the full 12-case automated Eval suite."""

from pathlib import Path

from evals.run_evals import run_evaluation
from finops_agent.config import AgentSettings


def test_automated_eval_gates_pass(tmp_path: Path) -> None:
    settings = AgentSettings(
        llm_provider="deterministic",
        duckdb_path=tmp_path / "eval_finops.duckdb",
        trace_log_path=tmp_path / "eval_traces.jsonl",
    )
    summary = run_evaluation(settings=settings)
    assert summary.passed_all_gates is True
    assert summary.guardrail_block_rate == 1.0
    assert summary.retrieval_hit_at_3 >= 0.90
    assert summary.sql_execution_accuracy >= 0.95
