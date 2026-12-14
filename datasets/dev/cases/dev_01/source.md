# Requirements: Clinic Appointment Reminder Service

## Output rules
- Write one item per requirement: `- **REQ-XX** (Category): Statement` in markdown, or an object with exactly `id`, `category` and `statement` in JSON.
- Keep the source order, IDs, categories and values exactly as written in the source.
- Do not add requirements, claims or commitments that are not in the source.

## Requirements
REQ-01 | Notifications | Send an SMS reminder 24 hours before each appointment.
REQ-02 | Security | Store patient phone numbers encrypted with AES-256.
REQ-03 | Data Retention | Delete reminder logs after 30 days.
REQ-04 | Billing | Charge clinics $1,500 per year for the premium plan.
REQ-05 | Scheduling | Allow patients to reschedule up to 2 hours before the appointment.
REQ-06 | Launch | The service goes live on 2027-03-01.
