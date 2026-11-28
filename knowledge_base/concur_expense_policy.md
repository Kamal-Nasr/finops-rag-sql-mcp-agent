# SAP Concur Expense & Corporate Travel Policy

## 1. Receipt & Submission Rules
- Employees submitting expenses through **SAP Concur** must attach itemized receipts for any single claim exceeding **GBP 25**.
- Expense reports must be submitted within **30 calendar days** of transaction date; claims older than 90 days require VP Finance exception approval.

## 2. Category Spending Caps
- **UK Domestic Hotels:** Capped at GBP 180/night outside London and **GBP 240/night in Central London**.
- **Client Meals & Hospitality:** Capped at GBP 65 per attendee with full attendee list and business purpose required for UK HMRC P11D compliance.
- **Rail & Air Travel:** Standard class rail for all UK journeys; economy class airfare for flights under 6 hours.

## 3. Concur-to-SunSystems Integration Schedule
- Approved Concur expense batches export nightly at **22:00 UTC** via REST API in JSON format.
- Each line item is mapped to a valid `cost_center_code` and `gl_account` before posting into Infor SunSystems and the FinOps Gold Star Schema (`fact_finops_spend`).
