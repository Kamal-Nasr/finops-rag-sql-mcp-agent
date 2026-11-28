"""Official Model Context Protocol (MCP) server exposing FinOps RAG & SQL tools.

Plug this server directly into Antigravity, Claude Desktop, or Cursor via stdio:
    python -m finops_agent.mcp_server
"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer as _MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as _MCPServer

from finops_agent.agent import FinOpsAgent

mcp = _MCPServer("finops-data-agent")
_agent: FinOpsAgent | None = None


def get_agent() -> FinOpsAgent:
    global _agent
    if _agent is None:
        _agent = FinOpsAgent()
    return _agent


@mcp.tool()
def search_finops_policies(query: str, top_k: int = 3) -> str:
    """Search Yooz AP, SAP Concur, XE.com FX, and Star Schema docs using Hybrid BM25 + Vector RRF."""
    agent = get_agent()
    hits = agent.rag.search(query, top_k=max(1, min(top_k, 10)))
    payload = [
        {
            "chunk_id": h.chunk.chunk_id,
            "source_file": h.chunk.source_file,
            "section_title": h.chunk.section_title,
            "rrf_score": h.rrf_score,
            "text": h.chunk.text,
        }
        for h in hits
    ]
    return json.dumps(payload, indent=2)


@mcp.tool()
def inspect_finops_schema() -> str:
    """Return the allowlisted Gold Star Schema tables and columns (DuckDB)."""
    return json.dumps(get_agent().warehouse.inspect_schema(), indent=2)


@mcp.tool()
def execute_safe_sql(sql: str) -> str:
    """Run a read-only SQL query against the FinOps Gold Star Schema with sqlglot AST enforcement."""
    res = get_agent().warehouse.execute_guarded_sql(sql)
    payload: dict[str, Any] = {
        "allowed": res.verdict.allowed,
        "reason": res.verdict.reason,
        "sanitized_sql": res.verdict.sanitized_sql,
        "row_count": res.row_count,
        "columns": res.columns,
        "rows": res.rows,
        "error": res.error,
    }
    return json.dumps(payload, indent=2)


@mcp.tool()
def ask_finops_agent(question: str) -> str:
    """Answer a FinOps policy, SQL spend analytics, or hybrid question with citations and LLMOps trace."""
    resp = get_agent().ask(question)
    return json.dumps(asdict(resp), indent=2)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
