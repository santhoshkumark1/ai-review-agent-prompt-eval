# Requirements: Library E-Book Lending

## Output rules
- Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly `id`, `category` and `statement` in JSON.
- Keep the source order, IDs, categories and values exactly as written in the source.
- Do not add requirements, claims or commitments that are not in the source.

## Requirements
REQ-01 | Lending | Lend each e-book for 14 days.
REQ-02 | Limits | Allow at most 5 active loans per member.
REQ-03 | Holds | Keep a returned book on hold for the next member for 48 hours.
REQ-04 | Fees | Charge no late fees for e-books.
REQ-05 | Accessibility | Support adjustable font sizes from 12 to 24 points.
REQ-06 | Privacy | Delete a member's loan history 30 days after the loan ends.
