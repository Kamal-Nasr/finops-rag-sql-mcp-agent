"""Command-line entry point for the FinOps Hybrid RAG & SQL MCP Agent."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from finops_agent.agent import FinOpsAgent


def main() -> None:
    parser = argparse.ArgumentParser(prog="finops-agent", description="FinOps Data & AI Agent CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ask = sub.add_parser("ask", help="Ask a policy, SQL analytics, or hybrid question")
    p_ask.add_argument("question", type=str)
    p_ask.add_argument("--top-k", type=int, default=3)

    sub.add_parser("schema", help="Inspect allowlisted Gold Star Schema")
    sub.add_parser("mcp", help="Run stdio Model Context Protocol (MCP) server")

    args = parser.parse_args()
    if args.cmd == "mcp":
        from finops_agent.mcp_server import main as run_mcp

        run_mcp()
        return

    agent = FinOpsAgent()
    if args.cmd == "schema":
        print(json.dumps(agent.warehouse.inspect_schema(), indent=2))
    elif args.cmd == "ask":
        print(json.dumps(asdict(agent.ask(args.question, top_k=args.top_k)), indent=2))


if __name__ == "__main__":
    main()
