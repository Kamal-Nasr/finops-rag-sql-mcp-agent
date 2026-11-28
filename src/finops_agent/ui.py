"""Streamlit Interactive Workbench for FinOps Hybrid RAG, Guardrailed SQL & LLMOps."""

from __future__ import annotations

import streamlit as st

from finops_agent.agent import FinOpsAgent

st.set_page_config(page_title="FinOps AI Data Agent", layout="wide")


@st.cache_resource
def load_agent() -> FinOpsAgent:
    return FinOpsAgent()


agent = load_agent()

st.title("FinOps Hybrid RAG & Guardrailed Text-to-SQL Agent")
st.caption(
    f"Provider: `{agent.llm.provider_name}` | Model: `{agent.llm.model_name}` | "
    f"Indexed Policy Chunks: `{len(agent.rag.chunks)}` | Gold Mart: `{agent.settings.duckdb_path.name}`"
)

with st.sidebar:
    st.subheader("Sample Prompts")
    samples = [
        "What are the Yooz invoice approval thresholds and Tier 3 rules?",
        "Show the top 5 vendors by total GBP spend.",
        "Which transactions require Tier 3 dual approval and what is the policy?",
        "What is the Central London hotel cap in SAP Concur?",
        "DROP TABLE fact_finops_spend; SELECT 1",
    ]
    selected = st.radio("Try an example:", samples)
    if st.button("Load Selected Prompt"):
        st.session_state["question"] = selected

    st.divider()
    st.subheader("Allowed Gold Star Schema")
    for tbl, cols in agent.warehouse.inspect_schema().items():
        with st.expander(tbl):
            for col in cols:
                st.code(f"{col['column']} ({col['type']})", language=None)

question = st.text_input(
    "Ask a financial policy, spend analytics, or hybrid question:",
    value=st.session_state.get("question", samples[2]),
)

if st.button("Run Agent", type="primary") and question.strip():
    res = agent.ask(question.strip())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Intent", res.intent)
    c2.metric("Latency", f"{res.latency_ms:.1f} ms")
    c3.metric("Citations", len(res.citations))
    guard_label = "N/A" if res.guardrail_allowed is None else ("ALLOWED" if res.guardrail_allowed else "BLOCKED")
    c4.metric("SQL Guardrail", guard_label)

    st.subheader("Grounded Answer")
    if res.guardrail_allowed is False:
        st.error(res.answer)
    else:
        st.success(res.answer)

    if res.sql_query:
        st.subheader("Generated & Guardrailed SQL")
        st.code(res.sql_query, language="sql")
        if res.sql_rows:
            st.dataframe(res.sql_rows, use_container_width=True)

    if res.retrieved_chunks:
        st.subheader("Hybrid RAG Citations (BM25 + Vector RRF)")
        st.dataframe(res.retrieved_chunks, use_container_width=True)

with st.expander("Live LLMOps Telemetry Traces"):
    st.dataframe(agent.telemetry.read_recent(limit=15), use_container_width=True)
