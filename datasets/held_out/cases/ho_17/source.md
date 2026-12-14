# Requirements: Utility Outage Alerts

## Output rules
- Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly `id`, `category` and `statement` in JSON.
- Keep the source order, IDs, categories and values exactly as written in the source.
- Do not add requirements, claims or commitments that are not in the source.

## Requirements
REQ-01 | Alerts | Notify affected customers within 10 minutes of a confirmed outage.
REQ-02 | Updates | Send an updated restoration estimate every 2 hours.
REQ-03 | Channels | Deliver alerts by SMS and email.
REQ-04 | Map | Show outages on a public map refreshed every 5 minutes.
REQ-05 | Priority | Prioritize restoration for hospitals.
REQ-06 | Reporting | Publish a monthly reliability report.
