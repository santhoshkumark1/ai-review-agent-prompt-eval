# Requirements: Warehouse Inventory Scanner App

## Output rules
- Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly `id`, `category` and `statement` in JSON.
- Keep the source order, IDs, categories and values exactly as written in the source.
- Do not add requirements, claims or commitments that are not in the source.

## Requirements
REQ-01 | Scanning | Scan a barcode and show the stock level within 2 seconds.
REQ-02 | Alerts | Alert the shift lead when stock falls below 15% of the target level.
REQ-03 | Offline | Queue up to 500 scans while the device is offline.
REQ-04 | Sync | Sync queued scans to the server every 10 minutes.
REQ-05 | Access | Limit stock adjustments to users with the Supervisor role.
REQ-06 | Audit | Keep an audit trail of every stock adjustment for 2 years.
