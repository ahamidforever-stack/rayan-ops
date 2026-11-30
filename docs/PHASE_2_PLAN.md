# Phase 2 plan: staff and training

Built:
- Staff roster with fast entry, job titles, pay (restricted), start dates, active/inactive.
- Per-person profile: training and records, history, certificate upload, weekly availability, time off.
- Availability and time-off requests with approval (director or office assistant) and emails both ways.
- Editable training and record types with required-per-job mapping, renewal period and room-safety flag.
- Status engine (current / expiring / expired / missing), compliance matrix, CSV export for a licensing visit.
- Alerts at 60, 30 and 7 days to the staff member and director; daily reminders for expired or missing items.
- A helper the scheduler will use in Phase 3 to warn when nobody in a room has current CPR or first aid.
- First-login password change for accounts created from the roster.
- Playwright smoke tests and mypy in CI.

Not in this phase: shift scheduling, swaps, labor cost (Phase 3); forecast (Phase 4); password reset by email, backups (Phase 5).
