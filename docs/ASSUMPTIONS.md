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
