# Hands-On Applied AI Learning Path (5 Guided Labs)

Designed specifically for a **Senior SQL / Data Integration Engineer** transitioning into **Production AI Engineering** without black-box frameworks. Run each lab directly on Debian 13 using `.venv/bin/python`.

---

## Lab 1 — Hybrid RAG Under the Hood (`src/finops_agent/rag_engine.py`)
**Concept:** Why pure vector search fails on exact ERP codes (`TIER_3`, `YOOZ-2001`, `17:00 UTC`), why pure keyword search (BM25) misses paraphrased questions, and how **Reciprocal Rank Fusion (RRF)** merges both cleanly.

**Hands-on exercise:**
```bash
.venv/bin/python -c "
from pathlib import Path
from finops_agent.rag_engine import HybridRAGEngine
rag = HybridRAGEngine(Path('knowledge_base'))
for hit in rag.search('When does Concur export nightly and what is the London hotel cap?', top_k=3):
    print(hit.chunk.chunk_id, 'rrf=', hit.rrf_score, 'bm25_rank=', hit.bm25_rank, 'vec_rank=', hit.vector_rank)
"
```
**Experiment:** Add a new Markdown policy file in `knowledge_base/` (e.g., `infor_ion_sla.md`), re-run the command, and observe chunking + RRF ranking change immediately.

---

## Lab 2 — SQL AST Safety Guardrails (`src/finops_agent/sql_guardrail.py`)
**Concept:** Never trust raw LLM output against a production database. Regex blacklists are trivially bypassed; **AST parsing (`sqlglot`)** validates the actual parsed syntax tree.

**Hands-on exercise:**
```bash
.venv/bin/pytest tests/test_sql_guardrail.py -v
```
**Experiment:** Try crafting a sneaky injection (e.g., CTE wrapping a subquery against an unlisted table, or `LIMIT 99999`) and verify how `validate_and_sanitize_sql()` parses and blocks or clamps it.

---

## Lab 3 — Official Model Context Protocol (`src/finops_agent/mcp_server.py`)
**Concept:** MCP standardizes how AI clients (Antigravity, Claude Desktop, Cursor) discover and call your domain tools over `stdio` JSON-RPC instead of writing custom glue code per vendor.

**Hands-on exercise:**
1. Inspect the 4 `@mcp.tool()` functions in `src/finops_agent/mcp_server.py`.
2. Start the server manually to verify stdio transport:
   ```bash
   .venv/bin/python -m finops_agent.mcp_server
   ```
3. Pair this lab with Anthropic's free 3-hour **Introduction to MCP** course (`anthropic.skilljar.com`).

---

## Lab 4 — Switching Live LLM Backends (Zero-Cost Cloud Today → Z2 Mini GPU Later)
**Concept:** Separating `LLMProvider` from business logic (`src/finops_agent/llm_provider.py`) prevents vendor lock-in.

1. **Free Cloud Right Now (Google AI Studio — \$0):**
   ```bash
   cp .env.example .env
   # Set LLM_PROVIDER=gemini and GEMINI_API_KEY=<your-free-aistudio-key>
   LLM_PROVIDER=gemini GEMINI_API_KEY="YOUR_KEY" .venv/bin/python -m finops_agent.cli ask "Which vendors had Tier 3 invoices and what sign-off do they need?"
   ```
2. **Free Cloud Alternative (Groq Llama 3.3 70B — \$0):**
   ```bash
   LLM_PROVIDER=groq GROQ_API_KEY="YOUR_KEY" .venv/bin/python -m finops_agent.cli ask "Show spend by department vs budget."
   ```
3. **Home-Lab GPU (Proxmox Z2 Mini CT 101 RTX A2000 when powered back on):**
   ```bash
   LLM_PROVIDER=ollama OLLAMA_BASE_URL="http://192.168.81.103:11434/v1" OLLAMA_MODEL="qwen2.5-coder:14b" \
     .venv/bin/python -m finops_agent.cli ask "Show top 5 vendors by GBP spend."
   ```

---

## Lab 5 — Automated LLM Evals & LLMOps Observability (`evals/run_evals.py`, `src/finops_agent/telemetry.py`)
**Concept:** Senior AI Engineers do not "vibe check" prompts — they gate every PR on automated quantitative benchmarks and structured production traces.

**Hands-on exercise:**
```bash
.venv/bin/python evals/run_evals.py
tail -n 5 traces/llmops_traces.jsonl
```
**Experiment:** Add 3 new golden test cases to `evals/golden_dataset.json`, re-run `evals/run_evals.py`, and compare latency, Hit@3, and guardrail scores across `deterministic`, `gemini`, and `ollama`.
