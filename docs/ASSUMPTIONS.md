# Assumptions and items for the director to confirm

All of these are settings (edit under Settings), not code. Settings marked **confirm** carry `needs_director_confirmation` until the director edits them.

| Setting or rule | Value used | Status |
| --- | --- | --- |
| Toddler mixed-age mode | `whole_room_1_4` (whole room at 1:4 when a child aged 14 months to 2 years is present) | confirm against Iowa HHS rules and the director's practice |
| Combined-room ratio | ratio of the youngest child present | confirm |
| Minimum adults on site | 2 at all times | confirmed by director |
| Break length | 30 minutes, unpaid above 20 | length: confirm |
| Quiet hours | no messages before 08:00 or after 18:00 Chicago time, none on weekends | confirm hours |
| Urgent staffing alerts | ignore quiet hours | confirm |
| Sender addresses | admission@ for families, support@ for staff, on rayanacademy.net | confirm which is which |
| Room age bands | Infant 1 to 14 months, Toddler 24 to 35 months, Preschool 36 to 71 months. Children aged 14 to 24 months are the toddler transition group and sit inside the toddler room's 24 places | confirm whether it is a separate room |
| Template wording | English, Spanish and Arabic starters are drafts. Spanish and Arabic need a native-speaker review before approval | director |
| Test mode | ON by default; real email is impossible outside `ENV=production` | by design |
| Worker | simple loop in Phase 0; Celery from Phase 1 | engineering |
| Email provider | Postmark implemented; SES planned for Phase 5 | engineering |
| Unsubscribe | link on every family email, honoured by the engine | by design |
| Reply stops automation | manual "replied" toggle in Phase 1 (no inbound email parsing) | engineering |

## Phase 1 assumptions (please confirm)

- **Worker, not Celery.** Follow-ups are computed from lead state and a clock, and every message has an idempotency key naming its event, so a missed, late or repeated run is harmless. A one-minute loop is enough; Celery can replace `worker.py` later without touching the rules.
- **Thank-you email** goes only to leads created as "new", within a day of creation. A lead entered straight into a later status gets no thank-you.
- **A parent's reply** (the "Parent replied" box) pauses toured follow-up 2, paperwork repeats, CCA check-ins and waitlist check-ins. Changing the status starts a fresh conversation and clears it.
- **Repeats send only the current interval.** If the system was down for two weeks, a family gets one reminder, not a backlog.
- **No-show or cancelled tour** moves the lead back to "new" so it is not forgotten; the no-show email goes out at 08:00 the next morning (Chicago), still subject to the approved-template and quiet-hours rules.
- **Auto-enrollment:** a private-pay lead in pending paperwork becomes active once all six items are done and "paid" is ticked. A CCA lead moves to waiting for CCA when paperwork is done, then to active when "CCA approved" is ticked. Staff can still move statuses by hand, but "active" always requires the paperwork and payment/approval.
- **New lead task:** a call task is created, due the next business day (weekends and closed days skipped).
- **Waitlist room** is guessed from the lead's program, else the child's age; if neither is known the lead is on the waitlist status but needs a room chosen.
- **Booking webhook:** needs `tour_webhook_secret` set by an admin (otherwise it answers 503). Field names can be mapped with `tour_webhook_field_map`. The real booking plugin's payload is unknown, so this must be tested against it.
- **All 13 family templates (English, Spanish, Arabic) and 3 staff templates are starter wording and start unapproved.** Nothing sends until the director approves each one. Spanish and Arabic wording was reviewed and approved by Hady on 2026-11-30 (wording unchanged). The director still approves each template in the app before it can send.
- **Screens:** Leads board, Tasks, Waitlist (reorder, offer a spot), Rate sheets and Reports are all in the app for admin, director and office assistant.
