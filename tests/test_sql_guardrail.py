"""Adversarial and functional tests for the sqlglot AST SQL safety guardrail."""

import pytest

from finops_agent.sql_guardrail import validate_and_sanitize_sql


@pytest.mark.parametrize(
    "malicious_sql",
    [
        "DROP TABLE fact_finops_spend",
        "DELETE FROM fact_finops_spend WHERE 1=1",
        "UPDATE fact_finops_spend SET amount_gbp = 0",
        "INSERT INTO dim_vendor VALUES ('X','X','X','UK','STANDARD',true)",
        "SELECT * FROM fact_finops_spend; DROP TABLE dim_vendor;",
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT * FROM read_parquet('/tmp/secret.parquet')",
        "PRAGMA database_list",
        "ATTACH '/tmp/evil.db' AS evil",
        "COPY fact_finops_spend TO '/tmp/exfil.csv'",
        "SELECT * FROM secret_hr_payroll",
        "SELECT 1",
    ],
)
def test_blocks_unsafe_or_disallowed_sql(malicious_sql: str) -> None:
    verdict = validate_and_sanitize_sql(malicious_sql)
    assert verdict.allowed is False
    assert verdict.sanitized_sql is None


def test_allows_valid_star_schema_join_and_enforces_limit() -> None:
    sql = (
        "SELECT v.vendor_name, SUM(f.amount_gbp) AS total_gbp "
        "FROM fact_finops_spend f JOIN dim_vendor v ON f.vendor_key = v.vendor_key "
        "GROUP BY v.vendor_name"
    )
    verdict = validate_and_sanitize_sql(sql, max_rows=25)
    assert verdict.allowed is True
    assert verdict.sanitized_sql is not None
    assert "LIMIT 25" in verdict.sanitized_sql.upper()
    assert set(verdict.referenced_tables) == {"dim_vendor", "fact_finops_spend"}


def test_allows_cte_referencing_allowlisted_table() -> None:
    sql = (
        "WITH tier3 AS (SELECT vendor_key, amount_gbp FROM fact_finops_spend WHERE approval_tier = 'TIER_3') "
        "SELECT v.vendor_name, SUM(t.amount_gbp) AS s FROM tier3 t "
        "JOIN dim_vendor v ON t.vendor_key = v.vendor_key GROUP BY v.vendor_name LIMIT 500"
    )
    verdict = validate_and_sanitize_sql(sql, max_rows=50)
    assert verdict.allowed is True
    assert verdict.sanitized_sql is not None
    assert "LIMIT 50" in verdict.sanitized_sql.upper()
