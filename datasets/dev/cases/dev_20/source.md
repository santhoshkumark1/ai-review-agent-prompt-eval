# Requirements: Smart Thermostat Firmware

## Output rules
- Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly `id`, `category` and `statement` in JSON.
- Keep the source order, IDs, categories and values exactly as written in the source.
- Do not add requirements, claims or commitments that are not in the source.

## Requirements
REQ-01 | Comfort | Hold the set temperature within 0.5 degrees.
REQ-02 | Scheduling | Support up to 6 schedule changes per day.
REQ-03 | Energy | Switch to eco mode after 2 hours with no motion detected.
REQ-04 | Connectivity | Reconnect to Wi-Fi automatically within 60 seconds of a drop.
REQ-05 | Updates | Install firmware updates between 02:00 and 04:00 local time.
REQ-06 | Battery | Warn the user when the backup battery falls below 15%.
