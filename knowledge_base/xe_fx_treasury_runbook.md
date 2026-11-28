# XE.com Treasury FX Rate Runbook

## 1. Daily FX Normalization Standard
- Functional reporting currency for group consolidation is **GBP**.
- All non-GBP invoices and Concur expenses (EUR, USD, CHF, MAD) are converted using the **XE.com mid-market closing rate** published at **17:00 UTC** on the transaction posting date.

## 2. Stale Rate Fallback & Weekend Rule
- When a transaction posts on a weekend or UK bank holiday, the pipeline carries forward the most recent prior business-day closing rate (`as-of join`).
- If the XE.com API fails to deliver a rate for more than **48 hours** on business days, automated alerts escalate to Treasury Ops and downstream Gold refreshes pause to prevent misstated P&L figures.

## 3. Supported ISO-4217 Currencies
- Approved transaction currencies: `GBP`, `EUR`, `USD`, `CHF`, `MAD`.
- Unrecognized currency codes fail Pandera contract validation and route directly to `dlq_quarantine`.
