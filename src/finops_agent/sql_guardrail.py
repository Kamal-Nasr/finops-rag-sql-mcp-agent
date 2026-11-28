"""AST-based SQL safety guardrail powered by sqlglot.

Enforces strict read-only governance before any LLM-generated SQL reaches DuckDB:
1. Exactly one SQL statement (blocks semicolon-stacked SQL injection).
2. Root AST node must be SELECT or UNION (blocks DDL/DML/PRAGMA/COPY/ATTACH).
3. No forbidden AST expressions anywhere in the query tree.
4. No arbitrary file-reading table functions (read_csv, read_parquet, glob, etc.).
5. Every referenced table must belong to the approved Gold Star Schema allowlist
   (excluding query-local CTE aliases).
6. Enforces an upper-bound LIMIT clause to prevent memory exhaustion.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

ALLOWED_TABLES: frozenset[str] = frozenset(
    {
        "fact_finops_spend",
        "dim_vendor",
        "dim_cost_center",
    }
)

FORBIDDEN_EXPRESSIONS = (
    exp.Drop,
    exp.Delete,
    exp.Update,
    exp.Insert,
    exp.Alter,
    exp.Create,
    exp.Merge,
    exp.Command,
    exp.Copy,
    exp.Pragma,
    exp.Transaction,
    exp.Commit,
    exp.Rollback,
    exp.Set,
    exp.LoadData,
)

FORBIDDEN_FUNCTIONS: frozenset[str] = frozenset(
    {
        "read_csv",
        "read_csv_auto",
        "read_parquet",
        "read_json",
        "read_json_auto",
        "read_text",
        "read_blob",
        "glob",
        "duckdb_secrets",
        "current_setting",
        "pragma_database_list",
    }
)


@dataclass(frozen=True)
class GuardrailVerdict:
    """Result of AST validation on a candidate SQL statement."""

    allowed: bool
    sanitized_sql: str | None
    reason: str
    referenced_tables: tuple[str, ...] = ()


def validate_and_sanitize_sql(
    raw_sql: str,
    allowed_tables: frozenset[str] = ALLOWED_TABLES,
    max_rows: int = 100,
) -> GuardrailVerdict:
    """Parse SQL into a DuckDB AST and verify all read-only governance policies."""
    candidate = raw_sql.strip()
    if not candidate:
        return GuardrailVerdict(allowed=False, sanitized_sql=None, reason="Empty SQL query.")

    # Reject obvious DuckDB administrative verbs not modeled as SELECT statements
    first_token = candidate.lstrip("(").split(None, 1)[0].upper()
    if first_token in {"ATTACH", "DETACH", "INSTALL", "LOAD", "EXPORT", "IMPORT", "CALL", "PRAGMA"}:
        return GuardrailVerdict(
            allowed=False,
            sanitized_sql=None,
            reason=f"Blocked non-read-only command: {first_token}.",
        )

    try:
        statements = [s for s in sqlglot.parse(candidate, read="duckdb") if s is not None]
    except sqlglot.errors.ParseError as exc:
        return GuardrailVerdict(
            allowed=False,
            sanitized_sql=None,
            reason=f"SQL parse error: {exc}",
        )

    if len(statements) != 1:
        return GuardrailVerdict(
            allowed=False,
            sanitized_sql=None,
            reason=f"Multi-statement SQL blocked (found {len(statements)} statements).",
        )

    ast = statements[0]
    if not isinstance(ast, (exp.Select, exp.Union)):
        return GuardrailVerdict(
            allowed=False,
            sanitized_sql=None,
            reason=f"Only SELECT queries are permitted; received {type(ast).__name__}.",
        )

    for forbidden in FORBIDDEN_EXPRESSIONS:
        if ast.find(forbidden) is not None:
            return GuardrailVerdict(
                allowed=False,
                sanitized_sql=None,
                reason=f"Forbidden SQL operation detected: {forbidden.__name__}.",
            )

    # Block dangerous DuckDB file/system table functions
    for func in ast.find_all((exp.Anonymous, exp.Func)):
        fname = func.sql_name().lower() if hasattr(func, "sql_name") else str(func.name).lower()
        if fname in FORBIDDEN_FUNCTIONS:
            return GuardrailVerdict(
                allowed=False,
                sanitized_sql=None,
                reason=f"Forbidden system/file function blocked: {fname}.",
            )

    # Collect CTE names so they are not flagged as unknown tables
    cte_names = {cte.alias_or_name.lower() for cte in ast.find_all(exp.CTE) if cte.alias_or_name}
    referenced: set[str] = set()
    for tbl in ast.find_all(exp.Table):
        name = tbl.name.lower()
        if not name or name in cte_names:
            continue
        referenced.add(name)
        if name not in allowed_tables:
            return GuardrailVerdict(
                allowed=False,
                sanitized_sql=None,
                reason=(f"Table '{tbl.name}' is outside the Gold Star Schema allowlist ({sorted(allowed_tables)})."),
                referenced_tables=tuple(sorted(referenced)),
            )

    if not referenced:
        return GuardrailVerdict(
            allowed=False,
            sanitized_sql=None,
            reason="Query must reference at least one approved Gold Star Schema table.",
        )

    # Enforce safe row ceiling
    existing_limit = ast.args.get("limit")
    if existing_limit is None:
        ast = ast.limit(max_rows)
    else:
        limit_expr = existing_limit.expression
        if isinstance(limit_expr, exp.Literal) and limit_expr.is_int:
            if int(limit_expr.this) > max_rows:
                ast = ast.limit(max_rows)
        else:
            ast = ast.limit(max_rows)

    sanitized = ast.sql(dialect="duckdb")
    return GuardrailVerdict(
        allowed=True,
        sanitized_sql=sanitized,
        reason="Passed AST read-only, allowlist, and row-limit checks.",
        referenced_tables=tuple(sorted(referenced)),
    )
