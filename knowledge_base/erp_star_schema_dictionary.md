# FinOps Gold Star Schema Data Dictionary

## Allowed Read-Only Analytics Tables
The AI Data Agent is strictly permitted to query only the curated Gold mart tables below (enforced by `sqlglot` AST allowlist):

### 1. `fact_finops_spend`
Grain: One row per validated financial transaction (Yooz supplier invoice or SAP Concur expense line).
Columns:
- `transaction_id` (VARCHAR, PK): Unique source-prefixed transaction ID (e.g., `CONC-1001`, `YOOZ-2001`).
- `source_system` (VARCHAR): `SAP_CONCUR` or `YOOZ_INVOICE`.
- `posting_date` (DATE): Accounting posting date (`YYYY-MM-DD`).
- `vendor_key` (VARCHAR, FK -> `dim_vendor.vendor_key`): Surrogate vendor key.
- `cost_center_code` (VARCHAR, FK -> `dim_cost_center.cost_center_code`): Corporate cost center code.
- `expense_category` (VARCHAR): e.g., `Cloud Infrastructure`, `Software Licenses`, `Travel & Lodging`, `Consulting`, `ERP Support`.
- `original_currency` (VARCHAR): ISO-4217 currency (`GBP`, `EUR`, `USD`, `CHF`, `MAD`).
- `original_amount` (DOUBLE): Transaction amount in original currency.
- `fx_rate_to_gbp` (DOUBLE): XE.com FX conversion multiplier to GBP.
- `amount_gbp` (DOUBLE): Consolidated spend in GBP.
- `approval_tier` (VARCHAR): `TIER_1`, `TIER_2`, or `TIER_3`.

### 2. `dim_vendor`
Grain: Current active vendor dimension (derived from Silver SCD Type 2 table).
Columns:
- `vendor_key` (VARCHAR, PK)
- `vendor_id` (VARCHAR)
- `vendor_name` (VARCHAR)
- `vendor_country` (VARCHAR)
- `vendor_tier` (VARCHAR): `STRATEGIC`, `PREFERRED`, or `STANDARD`.
- `is_current` (BOOLEAN)

### 3. `dim_cost_center`
Grain: Corporate department & budget hierarchy.
Columns:
- `cost_center_code` (VARCHAR, PK)
- `department_name` (VARCHAR)
- `region` (VARCHAR)
- `annual_budget_gbp` (DOUBLE)
