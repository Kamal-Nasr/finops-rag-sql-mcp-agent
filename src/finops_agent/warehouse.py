"""DuckDB Gold Star Schema warehouse connector and standalone FinOps bootstrapper.

If Project A (finops-ssis-to-lakehouse-medallion) has materialized its Gold DuckDB
mart, this module queries it directly. Otherwise it bootstraps an identical
deterministic Gold Star Schema (dim_vendor, dim_cost_center, fact_finops_spend)
so this repository works 100% standalone after `git clone`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb

from finops_agent.sql_guardrail import ALLOWED_TABLES, GuardrailVerdict, validate_and_sanitize_sql


@dataclass(frozen=True)
class SQLExecutionResult:
    """Structured result of a guardrailed SQL query execution."""

    verdict: GuardrailVerdict
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    error: str | None = None


class FinOpsWarehouse:
    """Read-only analytical interface over the FinOps Gold Star Schema."""

    def __init__(self, db_path: Path, max_rows: int = 100) -> None:
        self.db_path = db_path
        self.max_rows = max_rows
        self._ensure_star_schema()

    def _ensure_star_schema(self) -> None:
        """Create and seed Gold Star Schema tables if the database is new or empty."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = duckdb.connect(str(self.db_path))
        try:
            existing = {
                row[0].lower()
                for row in conn.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
                ).fetchall()
            }
            if ALLOWED_TABLES.issubset(existing):
                return

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS dim_vendor (
                    vendor_key VARCHAR PRIMARY KEY,
                    vendor_id VARCHAR NOT NULL,
                    vendor_name VARCHAR NOT NULL,
                    vendor_country VARCHAR NOT NULL,
                    vendor_tier VARCHAR NOT NULL,
                    is_current BOOLEAN NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS dim_cost_center (
                    cost_center_code VARCHAR PRIMARY KEY,
                    department_name VARCHAR NOT NULL,
                    region VARCHAR NOT NULL,
                    annual_budget_gbp DOUBLE NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS fact_finops_spend (
                    transaction_id VARCHAR PRIMARY KEY,
                    source_system VARCHAR NOT NULL,
                    posting_date DATE NOT NULL,
                    vendor_key VARCHAR NOT NULL,
                    cost_center_code VARCHAR NOT NULL,
                    expense_category VARCHAR NOT NULL,
                    original_currency VARCHAR NOT NULL,
                    original_amount DOUBLE NOT NULL,
                    fx_rate_to_gbp DOUBLE NOT NULL,
                    amount_gbp DOUBLE NOT NULL,
                    approval_tier VARCHAR NOT NULL
                );
                """
            )

            conn.execute("DELETE FROM fact_finops_spend;")
            conn.execute("DELETE FROM dim_vendor;")
            conn.execute("DELETE FROM dim_cost_center;")

            conn.executemany(
                "INSERT INTO dim_vendor VALUES (?, ?, ?, ?, ?, ?)",
                [
                    ("VK-101", "V-101", "Microsoft Azure UK", "UK", "STRATEGIC", True),
                    ("VK-102", "V-102", "Infor CloudSuite Europe", "UK", "STRATEGIC", True),
                    ("VK-103", "V-103", "Databricks EMEA", "UK", "STRATEGIC", True),
                    ("VK-104", "V-104", "Yooz SAS France", "FR", "PREFERRED", True),
                    ("VK-105", "V-105", "Eurostar & UK Rail", "UK", "STANDARD", True),
                    ("VK-106", "V-106", "Hilton London Canary Wharf", "UK", "PREFERRED", True),
                    ("VK-107", "V-107", "SAP Concur EMEA", "DE", "STRATEGIC", True),
                    ("VK-108", "V-108", "Snowflake Cloud Inc", "US", "PREFERRED", True),
                ],
            )
            conn.executemany(
                "INSERT INTO dim_cost_center VALUES (?, ?, ?, ?)",
                [
                    ("CC-DATA-01", "Data Platform & Lakehouse", "UK", 450000.0),
                    ("CC-FIN-02", "Finance & ERP Operations", "UK", 320000.0),
                    ("CC-AI-03", "Applied AI & Analytics", "UK", 280000.0),
                    ("CC-SALES-04", "Enterprise Client Services", "EMEA", 210000.0),
                ],
            )
            conn.executemany(
                "INSERT INTO fact_finops_spend VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        "YOOZ-2001",
                        "YOOZ_INVOICE",
                        "2026-09-04",
                        "VK-101",
                        "CC-DATA-01",
                        "Cloud Infrastructure",
                        "GBP",
                        18400.00,
                        1.0000,
                        18400.00,
                        "TIER_3",
                    ),
                    (
                        "YOOZ-2002",
                        "YOOZ_INVOICE",
                        "2026-09-10",
                        "VK-102",
                        "CC-FIN-02",
                        "ERP Support",
                        "EUR",
                        14000.00,
                        0.8500,
                        11900.00,
                        "TIER_2",
                    ),
                    (
                        "YOOZ-2003",
                        "YOOZ_INVOICE",
                        "2026-09-18",
                        "VK-103",
                        "CC-DATA-01",
                        "Cloud Infrastructure",
                        "USD",
                        24000.00,
                        0.7800,
                        18720.00,
                        "TIER_3",
                    ),
                    (
                        "YOOZ-2004",
                        "YOOZ_INVOICE",
                        "2026-09-25",
                        "VK-104",
                        "CC-FIN-02",
                        "Software Licenses",
                        "EUR",
                        6200.00,
                        0.8500,
                        5270.00,
                        "TIER_2",
                    ),
                    (
                        "YOOZ-2005",
                        "YOOZ_INVOICE",
                        "2026-10-03",
                        "VK-101",
                        "CC-AI-03",
                        "Cloud Infrastructure",
                        "GBP",
                        16250.00,
                        1.0000,
                        16250.00,
                        "TIER_3",
                    ),
                    (
                        "YOOZ-2006",
                        "YOOZ_INVOICE",
                        "2026-10-12",
                        "VK-107",
                        "CC-FIN-02",
                        "Software Licenses",
                        "EUR",
                        9800.00,
                        0.8550,
                        8379.00,
                        "TIER_2",
                    ),
                    (
                        "YOOZ-2007",
                        "YOOZ_INVOICE",
                        "2026-10-19",
                        "VK-108",
                        "CC-DATA-01",
                        "Cloud Infrastructure",
                        "USD",
                        11500.00,
                        0.7850,
                        9027.50,
                        "TIER_2",
                    ),
                    (
                        "YOOZ-2008",
                        "YOOZ_INVOICE",
                        "2026-11-02",
                        "VK-103",
                        "CC-AI-03",
                        "Cloud Infrastructure",
                        "USD",
                        19800.00,
                        0.7900,
                        15642.00,
                        "TIER_3",
                    ),
                    (
                        "CONC-1001",
                        "SAP_CONCUR",
                        "2026-09-14",
                        "VK-106",
                        "CC-SALES-04",
                        "Travel & Lodging",
                        "GBP",
                        690.00,
                        1.0000,
                        690.00,
                        "TIER_1",
                    ),
                    (
                        "CONC-1002",
                        "SAP_CONCUR",
                        "2026-09-22",
                        "VK-105",
                        "CC-SALES-04",
                        "Travel & Lodging",
                        "GBP",
                        340.00,
                        1.0000,
                        340.00,
                        "TIER_1",
                    ),
                    (
                        "CONC-1003",
                        "SAP_CONCUR",
                        "2026-10-08",
                        "VK-106",
                        "CC-DATA-01",
                        "Travel & Lodging",
                        "GBP",
                        480.00,
                        1.0000,
                        480.00,
                        "TIER_1",
                    ),
                    (
                        "CONC-1004",
                        "SAP_CONCUR",
                        "2026-10-21",
                        "VK-105",
                        "CC-AI-03",
                        "Travel & Lodging",
                        "EUR",
                        520.00,
                        0.8550,
                        444.60,
                        "TIER_1",
                    ),
                    (
                        "CONC-1005",
                        "SAP_CONCUR",
                        "2026-11-05",
                        "VK-106",
                        "CC-FIN-02",
                        "Travel & Lodging",
                        "CHF",
                        920.00,
                        0.9000,
                        828.00,
                        "TIER_1",
                    ),
                    (
                        "CONC-1006",
                        "SAP_CONCUR",
                        "2026-11-11",
                        "VK-105",
                        "CC-SALES-04",
                        "Travel & Lodging",
                        "GBP",
                        215.00,
                        1.0000,
                        215.00,
                        "TIER_1",
                    ),
                ],
            )
        finally:
            conn.close()

    def inspect_schema(self) -> dict[str, list[dict[str, str]]]:
        """Return allowlisted Gold Star Schema table and column metadata."""
        conn = duckdb.connect(str(self.db_path), read_only=True)
        try:
            schema: dict[str, list[dict[str, str]]] = {}
            for tbl in sorted(ALLOWED_TABLES):
                cols = conn.execute(
                    """
                    SELECT column_name, data_type
                    FROM information_schema.columns
                    WHERE table_schema = 'main' AND lower(table_name) = ?
                    ORDER BY ordinal_position
                    """,
                    [tbl],
                ).fetchall()
                schema[tbl] = [{"column": c[0], "type": c[1]} for c in cols]
            return schema
        finally:
            conn.close()

    def execute_guarded_sql(self, raw_sql: str) -> SQLExecutionResult:
        """Validate SQL via sqlglot AST guardrail, then execute in DuckDB read-only mode."""
        verdict = validate_and_sanitize_sql(raw_sql, max_rows=self.max_rows)
        if not verdict.allowed or verdict.sanitized_sql is None:
            return SQLExecutionResult(
                verdict=verdict,
                columns=[],
                rows=[],
                row_count=0,
                error=verdict.reason,
            )

        conn = duckdb.connect(str(self.db_path), read_only=True)
        try:
            cursor = conn.execute(verdict.sanitized_sql)
            columns = [desc[0] for desc in cursor.description]
            raw_rows = cursor.fetchall()
            rows = [
                {
                    col: (round(val, 2) if isinstance(val, float) else str(val) if hasattr(val, "isoformat") else val)
                    for col, val in zip(columns, r, strict=True)
                }
                for r in raw_rows
            ]
            return SQLExecutionResult(
                verdict=verdict,
                columns=columns,
                rows=rows,
                row_count=len(rows),
                error=None,
            )
        except Exception as exc:  # noqa: BLE001
            return SQLExecutionResult(
                verdict=verdict,
                columns=[],
                rows=[],
                row_count=0,
                error=f"DuckDB execution error: {exc}",
            )
        finally:
            conn.close()
