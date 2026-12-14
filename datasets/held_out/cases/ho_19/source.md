# Requirements: IT Helpdesk Ticketing

## Output rules
- Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly `id`, `category` and `statement` in JSON.
- Keep the source order, IDs, categories and values exactly as written in the source.
- Do not add requirements, claims or commitments that are not in the source.

## Requirements
REQ-01 | Triage | Assign a priority to each ticket within 1 hour.
REQ-02 | Response | Respond to critical tickets within 15 minutes.
REQ-03 | Escalation | Escalate unresolved high-priority tickets after 8 hours.
REQ-04 | Surveys | Send a satisfaction survey when a ticket is closed.
REQ-05 | Access | Allow only IT staff to change ticket priority.
REQ-06 | Data Retention | Archive closed tickets after 180 days.
