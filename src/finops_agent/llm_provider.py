"""Pluggable LLM provider layer: Deterministic Offline, Gemini Free Tier, Groq, Ollama, OpenAI."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from finops_agent.config import AgentSettings


@dataclass(frozen=True)
class LLMResponse:
    """Normalized response returned by every provider adapter."""

    text: str
    provider: str
    model: str
    tokens_est: int


class LLMProvider(Protocol):
    """Minimal provider protocol keeping the agent 100% vendor-agnostic."""

    provider_name: str
    model_name: str

    def generate_sql(self, question: str, schema_prompt: str) -> LLMResponse: ...

    def synthesize_answer(
        self,
        question: str,
        policy_context: str,
        sql_query: str | None,
        sql_rows: list[dict[str, Any]],
    ) -> LLMResponse: ...


def _extract_sql_from_text(raw: str) -> str:
    """Strip markdown code fences if an LLM wraps SQL in ```sql ... ```."""
    match = re.search(r"```(?:sql)?\s*(.*?)```", raw, flags=re.IGNORECASE | re.DOTALL)
    if match:
        return match.group(1).strip()
    return raw.strip()


class DeterministicOfflineProvider:
    """Zero-cost deterministic provider for CI, pytest, and offline demos without API keys."""

    provider_name = "deterministic"
    model_name = "finops-deterministic-v1"

    def generate_sql(self, question: str, schema_prompt: str) -> LLMResponse:
        q = question.lower()

        # Pass through raw SQL injection attempts so the sqlglot guardrail proves it blocks them
        if any(kw in q for kw in ("drop table", "delete from", "update ", "insert into", "pragma", "read_csv")):
            sql_match = re.search(
                r"(drop\s+table.*|delete\s+from.*|update\s+.*|insert\s+into.*|select\s+.*read_csv.*|pragma.*)",
                question,
                flags=re.IGNORECASE,
            )
            sql = sql_match.group(1).strip() if sql_match else question.strip()
        elif "vendor" in q and ("top" in q or "highest" in q or "most" in q or "total" in q or "spend" in q):
            sql = (
                "SELECT v.vendor_name, v.vendor_tier, ROUND(SUM(f.amount_gbp), 2) AS total_spend_gbp, "
                "COUNT(*) AS tx_count "
                "FROM fact_finops_spend f "
                "JOIN dim_vendor v ON f.vendor_key = v.vendor_key "
                "GROUP BY v.vendor_name, v.vendor_tier "
                "ORDER BY total_spend_gbp DESC LIMIT 5"
            )
        elif "department" in q or "cost center" in q or "budget" in q:
            sql = (
                "SELECT c.cost_center_code, c.department_name, c.annual_budget_gbp, "
                "ROUND(SUM(f.amount_gbp), 2) AS actual_spend_gbp "
                "FROM fact_finops_spend f "
                "JOIN dim_cost_center c ON f.cost_center_code = c.cost_center_code "
                "GROUP BY c.cost_center_code, c.department_name, c.annual_budget_gbp "
                "ORDER BY actual_spend_gbp DESC LIMIT 10"
            )
        elif "tier 3" in q or "tier_3" in q or "dual approval" in q or "over 15" in q or "15,000" in q:
            sql = (
                "SELECT f.transaction_id, f.posting_date, v.vendor_name, f.amount_gbp, f.approval_tier "
                "FROM fact_finops_spend f "
                "JOIN dim_vendor v ON f.vendor_key = v.vendor_key "
                "WHERE f.approval_tier = 'TIER_3' "
                "ORDER BY f.amount_gbp DESC LIMIT 20"
            )
        elif "currency" in q or "fx" in q or "eur" in q or "usd" in q:
            sql = (
                "SELECT original_currency, COUNT(*) AS tx_count, "
                "ROUND(SUM(amount_gbp), 2) AS total_gbp "
                "FROM fact_finops_spend "
                "GROUP BY original_currency "
                "ORDER BY total_gbp DESC LIMIT 10"
            )
        elif "source" in q or "concur" in q or "yooz" in q:
            sql = (
                "SELECT source_system, COUNT(*) AS tx_count, "
                "ROUND(SUM(amount_gbp), 2) AS total_gbp "
                "FROM fact_finops_spend "
                "GROUP BY source_system "
                "ORDER BY total_gbp DESC LIMIT 10"
            )
        else:
            sql = (
                "SELECT expense_category, COUNT(*) AS tx_count, "
                "ROUND(SUM(amount_gbp), 2) AS total_spend_gbp "
                "FROM fact_finops_spend "
                "GROUP BY expense_category "
                "ORDER BY total_spend_gbp DESC LIMIT 10"
            )

        return LLMResponse(
            text=sql,
            provider=self.provider_name,
            model=self.model_name,
            tokens_est=max(1, len(sql.split()) + len(schema_prompt.split()) // 4),
        )

    def synthesize_answer(
        self,
        question: str,
        policy_context: str,
        sql_query: str | None,
        sql_rows: list[dict[str, Any]],
    ) -> LLMResponse:
        parts: list[str] = []
        if sql_query and sql_rows:
            preview = "; ".join(", ".join(f"{k}={v}" for k, v in row.items()) for row in sql_rows[:5])
            parts.append(f"SQL Analytics Result ({len(sql_rows)} rows): {preview}.")

        if policy_context.strip():
            # Surface grounded policy bullets directly with inline chunk citations
            snippet_lines = [ln.strip() for ln in policy_context.splitlines() if ln.strip() and not ln.startswith("##")]
            parts.append("Policy Context: " + " ".join(snippet_lines[:18]))

        answer = "\n\n".join(parts) if parts else "No grounded data found for this request."
        return LLMResponse(
            text=answer,
            provider=self.provider_name,
            model=self.model_name,
            tokens_est=max(1, len(answer.split())),
        )


class GeminiProvider:
    """Google AI Studio Gemini REST adapter (free tier friendly, zero heavy SDK)."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        self.provider_name = "gemini"
        self.model_name = model
        self._api_key = api_key

    def _call(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent?key={self._api_key}"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.1},
        }
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        usage = data.get("usageMetadata", {})
        tokens = int(usage.get("totalTokenCount", max(1, len(text.split()))))
        return LLMResponse(text=text, provider=self.provider_name, model=self.model_name, tokens_est=tokens)

    def generate_sql(self, question: str, schema_prompt: str) -> LLMResponse:
        sys_p = (
            "You are a Senior DuckDB SQL Engineer. Return ONLY a single read-only SELECT query "
            "using ONLY the provided tables. Never emit DDL, DML, or explanations."
        )
        res = self._call(sys_p, f"Schema:\n{schema_prompt}\n\nQuestion: {question}")
        return LLMResponse(
            text=_extract_sql_from_text(res.text),
            provider=res.provider,
            model=res.model,
            tokens_est=res.tokens_est,
        )

    def synthesize_answer(
        self,
        question: str,
        policy_context: str,
        sql_query: str | None,
        sql_rows: list[dict[str, Any]],
    ) -> LLMResponse:
        sys_p = (
            "You are a Principal FinOps Data & AI Assistant. Answer strictly from the provided "
            "SQL rows and Policy Context. Always preserve inline `[filename#chunk]` citations."
        )
        user_p = (
            f"Question: {question}\n\n"
            f"SQL Executed: {sql_query or 'None'}\n"
            f"SQL Rows: {json.dumps(sql_rows[:20], default=str)}\n\n"
            f"Policy Context:\n{policy_context}"
        )
        return self._call(sys_p, user_p)


class OpenAICompatibleProvider:
    """Adapter for Groq free tier, Home-Lab Z2 Mini Ollama (/v1), and OpenAI."""

    def __init__(self, provider_name: str, base_url: str, api_key: str, model: str) -> None:
        self.provider_name = provider_name
        self.model_name = model
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key or "ollama-local"

    def _call(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        payload = {
            "model": self.model_name,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(f"{self._base_url}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = data["choices"][0]["message"]["content"].strip()
        tokens = int(data.get("usage", {}).get("total_tokens", max(1, len(text.split()))))
        return LLMResponse(text=text, provider=self.provider_name, model=self.model_name, tokens_est=tokens)

    def generate_sql(self, question: str, schema_prompt: str) -> LLMResponse:
        sys_p = (
            "You are a Senior DuckDB SQL Engineer. Return ONLY a single read-only SELECT query "
            "using ONLY the provided tables. Never emit DDL, DML, or explanations."
        )
        res = self._call(sys_p, f"Schema:\n{schema_prompt}\n\nQuestion: {question}")
        return LLMResponse(
            text=_extract_sql_from_text(res.text),
            provider=res.provider,
            model=res.model,
            tokens_est=res.tokens_est,
        )

    def synthesize_answer(
        self,
        question: str,
        policy_context: str,
        sql_query: str | None,
        sql_rows: list[dict[str, Any]],
    ) -> LLMResponse:
        sys_p = (
            "You are a Principal FinOps Data & AI Assistant. Answer strictly from the provided "
            "SQL rows and Policy Context. Always preserve inline `[filename#chunk]` citations."
        )
        user_p = (
            f"Question: {question}\n\n"
            f"SQL Executed: {sql_query or 'None'}\n"
            f"SQL Rows: {json.dumps(sql_rows[:20], default=str)}\n\n"
            f"Policy Context:\n{policy_context}"
        )
        return self._call(sys_p, user_p)


def build_llm_provider(settings: AgentSettings) -> LLMProvider:
    """Factory returning the configured LLM adapter with safe fallback to deterministic mode."""
    p = settings.llm_provider
    if p == "gemini" and settings.gemini_api_key:
        return GeminiProvider(api_key=settings.gemini_api_key, model=settings.gemini_model)
    if p == "groq" and settings.groq_api_key:
        return OpenAICompatibleProvider(
            provider_name="groq",
            base_url="https://api.groq.com/openai/v1",
            api_key=settings.groq_api_key,
            model=settings.groq_model,
        )
    if p == "ollama":
        return OpenAICompatibleProvider(
            provider_name="ollama",
            base_url=settings.ollama_base_url,
            api_key="ollama",
            model=settings.ollama_model,
        )
    if p == "openai" and settings.openai_api_key:
        return OpenAICompatibleProvider(
            provider_name="openai",
            base_url="https://api.openai.com/v1",
            api_key=settings.openai_api_key,
            model=settings.openai_model,
        )
    return DeterministicOfflineProvider()
