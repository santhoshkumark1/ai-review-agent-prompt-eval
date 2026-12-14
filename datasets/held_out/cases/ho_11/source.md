# Requirements: Parking Garage Payment System

## Output rules
- Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly `id`, `category` and `statement` in JSON.
- Keep the source order, IDs, categories and values exactly as written in the source.
- Do not add requirements, claims or commitments that are not in the source.

## Requirements
REQ-01 | Payments | Charge $3 per hour with a daily maximum of $24.
REQ-02 | Access | Open the exit gate within 5 seconds of a successful payment.
REQ-03 | Receipts | Email a receipt when the driver provides an address.
REQ-04 | Grace Period | Allow 15 minutes free for drivers who leave without parking.
REQ-05 | Security | Never store full card numbers.
REQ-06 | Reporting | Produce a daily occupancy report at 23:00.
