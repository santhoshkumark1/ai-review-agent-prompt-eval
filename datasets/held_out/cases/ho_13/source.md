# Requirements: Farm Irrigation Controller

## Output rules
- Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly `id`, `category` and `statement` in JSON.
- Keep the source order, IDs, categories and values exactly as written in the source.
- Do not add requirements, claims or commitments that are not in the source.

## Requirements
REQ-01 | Sensors | Read soil moisture every 30 minutes.
REQ-02 | Watering | Start watering when soil moisture falls below 25%.
REQ-03 | Weather | Skip watering if the forecast shows more than 10 mm of rain.
REQ-04 | Limits | Water each zone for at most 40 minutes per day.
REQ-05 | Alerts | Send a text alert if a valve fails to open.
REQ-06 | Launch | Install controllers on all fields by 2027-04-01.
