# Requirements: Invoice Approval Workflow

## Output rules
- Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly `id`, `category` and `statement` in JSON.
- Keep the source order, IDs, categories and values exactly as written in the source.
- Do not add requirements, claims or commitments that are not in the source.

## Requirements
REQ-01 | Approval | Route invoices above $10,000 to the finance director.
REQ-02 | Approval | Auto-approve invoices under $500 from verified vendors.
REQ-03 | Deadlines | Escalate invoices not approved within 5 business days.
REQ-04 | Audit | Log every approval decision with the approver's name and time.
REQ-05 | Payments | Pay approved invoices on net 30 terms.
REQ-06 | Notifications | Email the vendor when an invoice is rejected.
