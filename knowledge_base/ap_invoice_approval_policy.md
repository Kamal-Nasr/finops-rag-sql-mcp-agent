# Accounts Payable & Yooz Invoice Approval Policy

## 1. Approval Thresholds (GBP Equivalent)
All supplier invoices ingested from **Yooz** into **Infor SunSystems** must follow tiered financial sign-off rules:
- **Tier 1 (Under GBP 2,500):** Auto-approved by Cost Center Manager once three-way PO match passes.
- **Tier 2 (GBP 2,500 to GBP 15,000):** Requires Finance Controller sign-off within 48 business hours.
- **Tier 3 (Over GBP 15,000):** Mandatory dual approval from Finance Director and Procurement Lead prior to payment run.

## 2. Duplicate Detection & Quarantine SLA
- Invoices matching an existing `(vendor_id, invoice_number, gross_amount_gbp)` composite key are quarantined automatically into `bronze_dlq_quarantine`.
- Negative invoice amounts without a `CREDIT_NOTE` document type flag are rejected at the data contract gate.
- Accounts Payable Operations must triage quarantined Yooz exceptions within **24 hours** to avoid month-end close delays.

## 3. UK VAT & Audit Compliance
- Standard UK VAT rate is 20% for domestic taxable services; zero-rated and reverse-charge EU/B2B invoices must carry a verified vendor tax identifier.
- All ledger entries retain immutable `source_system`, `ingestion_batch_id`, and `fx_rate_date` audit columns for seven-year statutory retention.
