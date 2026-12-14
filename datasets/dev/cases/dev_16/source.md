# Requirements: Home Solar Monitoring Dashboard

## Output rules
- Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly `id`, `category` and `statement` in JSON.
- Keep the source order, IDs, categories and values exactly as written in the source.
- Do not add requirements, claims or commitments that are not in the source.

## Requirements
REQ-01 | Monitoring | Show panel output in kilowatts, refreshed every 5 minutes.
REQ-02 | Alerts | Alert the homeowner when daily output drops 20% below the 7-day average.
REQ-03 | Reports | Email a monthly energy report on the first day of each month.
REQ-04 | Data Retention | Keep hourly readings for 3 years.
REQ-05 | Integrations | Export readings as a CSV file.
REQ-06 | Launch | Release the dashboard to beta users on 2027-05-15.
