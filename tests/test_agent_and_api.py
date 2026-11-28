"""Integration tests for FinOpsAgent, FastAPI endpoints, LLMOps telemetry, and MCP tools."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from finops_agent import api, mcp_server
from finops_agent.agent import FinOpsAgent
from finops_agent.config import AgentSettings


def _isolated_settings(tmp_path: Path) -> AgentSettings:
    return AgentSettings(
        llm_provider="deterministic",
        duckdb_path=tmp_path / "test_finops.duckdb",
        trace_log_path=tmp_path / "traces.jsonl",
    )


def test_agent_handles_hybrid_query_and_emits_trace(tmp_path: Path) -> None:
    settings = _isolated_settings(tmp_path)
    agent = FinOpsAgent(settings=settings)

    resp = agent.ask("List transactions requiring Tier 3 dual approval and explain the Yooz approval policy.")
    assert resp.intent == "hybrid"
    assert resp.guardrail_allowed is True
    assert len(resp.sql_rows) >= 4
    assert any("ap_invoice_approval_policy.md" in c for c in resp.citations)

    traces = agent.telemetry.read_recent(limit=5)
    assert len(traces) == 1
    assert traces[0]["trace_id"] == resp.trace_id
    assert traces[0]["guardrail_status"] == "allowed"


def test_fastapi_endpoints_end_to_end(tmp_path: Path, monkeypatch) -> None:
    settings = _isolated_settings(tmp_path)
    monkeypatch.setattr(api, "_agent", FinOpsAgent(settings=settings))
    client = TestClient(api.app)

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_schema = client.get("/schema")
    assert r_schema.status_code == 200
    assert "fact_finops_spend" in r_schema.json()["tables"]

    r_query = client.post("/query", json={"question": "Show top 5 vendors by total GBP spend."})
    assert r_query.status_code == 200
    body = r_query.json()
    assert body["guardrail_allowed"] is True
    assert len(body["sql_rows"]) == 5

    r_traces = client.get("/traces")
    assert r_traces.status_code == 200
    assert len(r_traces.json()["traces"]) >= 1


def test_mcp_tools_execute_and_block_injection(tmp_path: Path, monkeypatch) -> None:
    settings = _isolated_settings(tmp_path)
    monkeypatch.setattr(mcp_server, "_agent", FinOpsAgent(settings=settings))

    schema_json = json.loads(mcp_server.inspect_finops_schema())
    assert "dim_vendor" in schema_json

    blocked = json.loads(mcp_server.execute_safe_sql("DROP TABLE fact_finops_spend"))
    assert blocked["allowed"] is False

    ok = json.loads(
        mcp_server.execute_safe_sql("SELECT source_system, COUNT(*) AS n FROM fact_finops_spend GROUP BY source_system")
    )
    assert ok["allowed"] is True
    assert ok["row_count"] == 2
