# FinOps Hybrid RAG & Guardrailed Text-to-SQL MCP Agent

[![CI — Lint, Unit Tests & Eval Gate](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=github-actions&logoColor=white)](.github/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![MCP Official SDK](https://img.shields.io/badge/Protocol-Model%20Context%20Protocol-1A365D)](src/finops_agent/mcp_server.py)
[![SQL Guardrail](https://img.shields.io/badge/SQL%20Safety-sqlglot%20AST%20Read--Only-2E7D32)](src/finops_agent/sql_guardrail.py)

A production-grade **Applied AI & Data Engineering** reference platform combining **Hybrid RAG (BM25 + Dense Vectors + Reciprocal Rank Fusion)**, **AST-Guardrailed Text-to-SQL (`sqlglot` + DuckDB)**, an **official Anthropic Model Context Protocol (MCP) server**, **Automated LLM Evals**, and **LLMOps Observability** — built with **zero opaque LangChain wrappers** so every layer is transparent, testable, and auditable.

> **Companion Lakehouse Repo:** Automatically queries the Gold Star Schema (`fact_finops_spend`, `dim_vendor`, `dim_cost_center`) materialized by [`finops-ssis-to-lakehouse-medallion`](https://github.com/kamalnasr/finops-ssis-to-lakehouse-medallion), or self-bootstraps an identical standalone FinOps mart after `git clone`.

---

## Business Problem Solved
Enterprise finance teams running **SAP Concur**, **Yooz Accounts Payable**, **XE.com FX feeds**, and **Infor SunSystems** spend hours manually reconciling policy rules (approval tiers, hotel caps, VAT/FX cut-offs) against warehouse spend numbers. Naive "LLM-to-SQL chatbots" fail in regulated environments because they:
1. Hallucinate policy thresholds without verifiable citations.
2. Expose production databases to DDL/DML injection (`DROP`, `DELETE`, `read_csv('/etc/passwd')`).
3. Ship without automated eval suites or latency/token observability.

---

## System Architecture

```mermaid
flowchart TD
    User["Finance Analyst / AI IDE Client"] --> Entry{"Interface Layer"}
    Entry --> API["FastAPI REST API (/query, /search, /traces)"]
    Entry --> UI["Streamlit Interactive Workbench"]
    Entry --> MCP["Official FastMCP Server (stdio JSON-RPC)"]

    API --> Agent["FinOpsAgent Orchestrator (Intent Router)"]
    UI --> Agent
    MCP --> Agent

    Agent -->|"Policy / Hybrid"| RAG["Hybrid RAG Engine (BM25 + Dense Vector + RRF k=60)"]
    RAG --> KB["Markdown Policy & Runbook Docs (Yooz, Concur, XE FX)"]

    Agent -->|"SQL / Hybrid"| LLM["Pluggable LLM Provider (Deterministic | Gemini | Groq | Ollama | OpenAI)"]
    LLM --> Guard["sqlglot AST Safety Guardrail (Read-Only SELECT, Table Allowlist, LIMIT Cap)"]
    Guard -->|"Blocked"| Refuse["Audit Refusal + Security Trace"]
    Guard -->|"Sanitized SQL"| DB["DuckDB Read-Only Gold Star Schema"]

    RAG --> Synth["Citation-Grounded Synthesis"]
    DB --> Synth
    Synth --> Telemetry["LLMOps JSONL Telemetry (trace_id, latency_ms, tokens, guardrail_status)"]
    Agent --> Eval["Automated Eval Harness (12 Golden Cases — CI Hard Gate)"]
```

---

## Key Engineering Highlights
* **100% AST-Enforced SQL Governance (`src/finops_agent/sql_guardrail.py`):** Parses candidate SQL with `sqlglot` into a DuckDB AST; blocks stacked multi-statements, DDL/DML (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `COPY`, `ATTACH`, `PRAGMA`), arbitrary filesystem functions (`read_csv`, `read_parquet`, `glob`), and any table outside the Gold Star Schema allowlist, while clamping `LIMIT <= 100`.
* **Transparent Hybrid RAG (`src/finops_agent/rag_engine.py`):** Heading-aware Markdown chunking + `BM25Okapi` lexical scoring + L2-normalized dense vector cosine scoring fused via **Reciprocal Rank Fusion (`k=60`)** with deterministic inline citations (`[ap_invoice_approval_policy.md#1]`).
* **Official Anthropic MCP Server (`src/finops_agent/mcp_server.py`):** Exposes `search_finops_policies`, `inspect_finops_schema`, `execute_safe_sql`, and `ask_finops_agent` over `stdio` for instant integration with Antigravity, Claude Desktop, or Cursor.
* **Pluggable Zero-Lock-In Inference (`src/finops_agent/llm_provider.py`):**
  * `LLM_PROVIDER=deterministic` — zero-cost offline mode for CI & demos
  * `LLM_PROVIDER=gemini` — Google AI Studio free tier (`gemini-2.5-flash`)
  * `LLM_PROVIDER=groq` — Groq free tier (`llama-3.3-70b-versatile`)
  * `LLM_PROVIDER=ollama` — self-hosted GPU inference (`qwen2.5-coder:14b` via OpenAI-compatible `/v1`)
  * `LLM_PROVIDER=openai` — OpenAI API (`gpt-4o-mini`)
* **Automated Eval Harness & LLMOps (`evals/run_evals.py`):** Gates CI on Retrieval Hit@3 (`>= 90%`), Groundedness (`>= 90%`), SQL Execution Accuracy (`>= 95%`), and **Adversarial SQL Injection Block Rate (`100%`)**.

---

## Quickstart (Debian / Linux / macOS)

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# 1. Run full test suite (guardrails, Hybrid RAG, FastAPI, MCP, Evals)
.venv/bin/pytest -v

# 2. Run the 12-case automated Eval Benchmark
.venv/bin/python evals/run_evals.py

# 3. Query from CLI
.venv/bin/python -m finops_agent.cli ask "List transactions requiring Tier 3 dual approval and explain the Yooz approval policy."

# 4. Launch FastAPI REST API (Swagger at http://localhost:8000/docs)
.venv/bin/uvicorn finops_agent.api:app --reload --port 8000

# 5. Launch Streamlit Workbench
.venv/bin/streamlit run src/finops_agent/ui.py

# 6. Run as an official MCP stdio server
.venv/bin/python -m finops_agent.mcp_server
```

---

## Guided Hands-On Curriculum
See **[docs/LEARNING_PATH.md](docs/LEARNING_PATH.md)** for a 5-lab walkthrough covering Hybrid RAG, `sqlglot` AST guardrails, MCP servers, live cloud/Ollama provider switching, and LLMOps evals.

---

## Author
**Kamal Nasr** — Senior Data & AI Engineer (`Ingénieur d'État`, 20+ years enterprise SQL Server, Financial ERP Integrations, Azure Cloud & Applied AI)  
[LinkedIn](https://www.linkedin.com/in/kamal-nasr-4b4793280/) · [GitHub](https://github.com/kamalnasr)
