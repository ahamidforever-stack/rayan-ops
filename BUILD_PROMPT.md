# Rayan Academy Operations Platform: Build Prompt for Claude Code

You are building a web application for Rayan Academy (Al Rayyan Academy Inc., DBA Rayan Academy Inc.), a nonprofit licensed child care center in Coralville, Iowa. Read this whole file, then build the system one phase at a time. Stop at the end of each phase, run the tests, give a short demo script, and wait for approval before starting the next phase.

The full specification lives in the Claude doc "Rayan Academy Operations Platform: Specifications" (sections 1 to 15). This file restates every decision you need. Where this file is silent, choose the simplest behavior, make it a setting, and list it in `docs/ASSUMPTIONS.md`.

## 1. What the system does

One place to (1) turn enquiries into enrolled families with automatic email follow-up, (2) plan teacher schedules around real enrollment and approve them, (3) forecast staffing and warn about understaffing or overstaffing, (4) prove staff training and records are current. Brightwheel stays the family communication app and the record for enrolled children. This system never talks to Brightwheel.

Out of scope for version 1: billing, daily reports, parent messaging, parent login, spreadsheet import (all data is typed in by hand), text messaging (built but switched off), fire drill and inspection logs.

## 2. Users and roles

Staff only. Roles: `admin`, `director`, `office_assistant`, `teacher` (lead teacher, assistant teacher, floater), `substitute`, `cook`.

| Role | Can | Cannot |
| --- | --- | --- |
| admin | everything, including users, settings, pay | nothing hidden |
| director | leads, schedules (build, approve), staff, training, pay, room settings, approve template wording | change users and system settings |
| office_assistant | leads, notes, paperwork ticks, send follow-ups, build and approve schedules, see pay and labor cost | edit ratios or system settings, publish template wording without director approval |
| teacher, substitute | own schedule, confirm, request swap and time off, own training status | other people's pay, leads, others' schedules |
| cook | own schedule | everything else |

Pay rates and labor cost are visible only to admin, director and office_assistant. First users: one director and one office_assistant (names are entered in the app, never in the repo). Everything that changes data writes an audit entry (user, time, record, before and after).

## 3. Stack and conventions

- Backend: Python 3.12, FastAPI, SQLAlchemy 2 with Alembic migrations, PostgreSQL 16, Pydantic v2.
- Jobs: Celery (or RQ) with Redis. Beat/scheduler for timed follow-ups, reminders, daily and weekly checks.
- Scheduling: Google OR-Tools CP-SAT. Deterministic: same inputs give the same schedule.
- Frontend: React + TypeScript (Vite), TanStack Query, a component library of your choice, mobile-first (teachers use phones).
- Email: provider interface with `SESProvider`, `PostmarkProvider` and `ConsoleProvider` (default in dev). Text: `TwilioProvider` behind the same interface, disabled by feature flag.
- Files: storage interface with local disk (dev) and S3-compatible (prod).
- Auth: email + password with argon2, required TOTP two-step sign-in for admin, director and office_assistant, secure cookies, CSRF protection, login rate limiting.
- Time zone: store UTC, display and schedule in `America/Chicago`.
- Languages: UI in English. Message templates in English, Spanish and Arabic (Arabic renders right-to-left in previews and emails).
- Repo layout: `backend/`, `frontend/`, `docs/`, `docker-compose.yml`, `.env.example`, `Makefile` (`make dev`, `make test`, `make migrate`, `make seed`).
- Quality: type hints everywhere, `ruff` and `mypy` clean, `pytest` with at least 80% coverage on `services/`, Playwright smoke tests for the main screens, GitHub Actions running lint and tests.
- Seed data: `make seed` loads the rooms, ratios, statuses, six paperwork items, training types, three demo templates and a demo director and office assistant. No real children, parents or staff data in the repo, ever.
- Never log or email health details. Child data is limited to name, birth date, room, attendance pattern.

## 4. Business rules (settings, never hard-coded)

All numbers below live in a `settings` table and an admin screen.

### Rooms and ratios (confirmed by the director)

| Room | Capacity | Ages | Ratio | Mixed-age ratio |
| --- | --- | --- | --- | --- |
| Infant | 16 | 6 weeks to 14 months | 1:4 | n/a |
| Toddler | 24 | 2 years to 2 years 11 months | 1:7 | 1:4 when children aged 14 months to 2 years are present |
| Preschool | 18 | 3 to 5 years | 1:10 for every child | n/a |

Total capacity 58 (validate the sum). The "toddler transition group" (14 months to 2 years) sits inside the toddler room's 24 places. Setting `toddler_mixed_mode`: `whole_room_1_4` (default) or `split_group`. Required teachers = ceil(children present / ratio) per room per 30-minute block.

- Operating hours 6:30 to 18:00, Monday to Friday, in 30-minute blocks. Closed days (holidays, staff days) are added one at a time as `closed_day` records and are skipped by scheduling and forecasts.
- Minimum 2 adults on site every block. Director, cook and office count toward this minimum, not toward room ratios.
- Rooms sometimes combine at opening and closing. A `room_combination` record (rooms, weekdays, start, end) merges them; a combined group uses the ratio of its youngest child present.
- Maximum group size per room: nullable setting, off by default.
- Teachers stay in one room per day, every room needs a lead teacher on shift, and any teacher may work any room (no qualification limits).

### Staff hours

- Shifts: opening, middle, closing. Full-time shift is 8 hours (editable per shift). Max 40 hours per week per person (hard cap, no scheduled overtime). Part-time target 20 hours.
- A break longer than 20 minutes is unpaid. The solver must cover each break so the room stays in ratio. Break length and position are settings (default 30 minutes).
- Availability is a weekly pattern plus exceptions. Changes are requests that the director or office_assistant approves.

### Lead statuses (the director's definitions)

`new`, `tour_scheduled`, `toured`, `interested`, `pending_paperwork`, `waiting_for_cca`, `active`, `waitlist`, `not_enrolled`.

- `tour_scheduled`: booked and confirmed through the website appointment tool.
- `toured`: attended the 30-minute tour with the director.
- `interested`: toured and ready to enroll.
- `pending_paperwork`: director sent the paperwork through Brightwheel and the family has not finished.
- `waiting_for_cca`: all done, but HHS has not approved Child Care Assistance. Only for CCA families. Privately paying families skip it and become `active` once registration and tuition are marked paid (manual tick) and all six paperwork items are done.
- `active`: toured, interested, finished everything, paid, attending.
- `waitlist`: wants to start later or no spot or teacher cover yet.
- `not_enrolled` with a required reason: `price`, `hours`, `location`, `chose_elsewhere`, `no_response`, `no_longer_needed`, `other`.
- A tour has its own record with outcome `attended`, `no_show`, `cancelled`. A no-show keeps the lead open.
- Director and office_assistant may change statuses.

Paperwork checklist per lead, exactly six items: vaccination record, enrollment form, physical form, permission form, allergy form, parent handbook acknowledgment. Store only done/not done and date. All are completed in Brightwheel; emails give no submission steps, only the list of what is still missing.

Lead fields: parent name, email, phone, preferred contact method, child name, child birth date, program requested (infant, transition, toddler, preschool, school-age/summer/drop-in), schedule needed (full-time, or part-time days and hours), start date wanted, source (website, phone, google_business_profile, referral, walk_in, care_com, daycare_com, winnie, facebook, other; required), language (en, es, ar), CCA flag, `discount_5pct` flag, assigned user, last contact, next action date, `history_only` flag (no automatic emails), notes. Warn on duplicate email or phone.

### Follow-up automation (email first)

| Trigger | Message | Timing |
| --- | --- | --- |
| lead created | thank-you with next steps and tour link; task for office to call | now; call within 1 business day |
| tour_scheduled | confirmation; reminder | at booking; 24 hours before |
| tour no-show | offer new time | next morning |
| toured | questions follow-up; second follow-up with rate sheet | 24 hours after; 3 days after the first if no reply |
| interested | next steps and start dates | on change |
| pending_paperwork | list of items still missing | on change; every 3 days; alert director after 10 days |
| waiting_for_cca | what happens during review | on change; every 7 days |
| active | welcome with start date and what to bring | on change |
| waitlist | confirmation | on change; every 30 days |
| not_enrolled | nothing | n/a |

Stop automation when the parent replies (manual "replied" toggle in v1), unsubscribes, or the lead leaves the status. Never send the same message twice for the same event (idempotency key). Skip `history_only` leads.

Rate sheets: store with start and end date (six-month validity). Remind the team 14 days before and on the end date to decide new rates. The Toured email quotes the current sheet.

Waitlist: ordered list per room (oldest first, director can reorder) with a "send spot offer" button. No automatic offers in v1.

### Messaging rules

- Senders: `admission@rayanacademy.net` for family messages, `support@rayanacademy.net` for staff messages (settings).
- Quiet hours: nothing at night or on weekends; queue until next weekday 8:00 (setting). Urgent staffing alerts may bypass weekend quiet hours (setting, default on).
- Test mode (default ON): every message goes only to an approved internal list, with the real recipient in the subject. Dry-run preview for any lead, schedule or day.
- Templates: name, language, subject, body with merge fields (`{{parent_name}}`, `{{child_name}}`, `{{tour_date}}`, `{{missing_paperwork}}`, `{{schedule}}`, `{{rate_sheet}}`), version history, `approved_by`, `approved_at`. A template cannot be used until the director approves its current version; any edit resets approval.
- Message log with recipient, template version, channel, status (queued, sent, delivered, bounced, failed), linked record. Retries with backoff, rate limit, unsubscribe link on family emails, SPF/DKIM/DMARC checklist in `docs/EMAIL_SETUP.md`.
- Texting: implemented behind `SMS_ENABLED=false`, requires recorded opt-in and STOP handling. Do not enable.

### Training and staff records

Training types (editable): Pediatric CPR, AED, Pediatric first aid, Child abuse and mandated reporter, Safety training, Safe sleep and infant care, Medication administration, Orientation (due N days from start), Annual professional development hours. Staff record types: background check, child abuse registry check, health screening, TB test, license. No insurance. Required-per-role mapping is still unknown: ship the starting set as editable seed data.

Each person-item stores completion date, provider, certificate file upload, expiry (calculated from renewal period), status `current` / `expiring` / `expired` / `missing`. Alerts to the staff member and the director at 60, 30 and 7 days; daily reminders when expired or missing. The scheduler warns when the only adult with current CPR or first aid in a room is expired.

### Forecast and alerts

- 12-week horizon, 30-minute blocks. Inputs: enrolled children with fixed schedules, leads weighted by status (defaults: pending_paperwork 80%, waiting_for_cca 60%, interested 40%, toured 25%, editable) placed on their start date, known departures, room transitions, seasonal factors (slow May to June; busy July to September and December to January; editable).
- Three scenarios: confirmed only, expected, optimistic.
- Understaffing: any block where required > available. Hiring takes about 3 weeks (1 to 2 weeks to recruit plus 1 week onboarding), so a shortfall starting within 3 weeks is `urgent`. Send the alert email at once (director and office_assistant), show on dashboard, include in Monday digest.
- Overstaffing: scheduled hours more than 15% above need for 2 weeks or more. Suggest only: shorter shifts, move a teacher to another room for part of the week, unpaid time off. Show the cost of excess hours.
- Director, cook and office are excluded from ratio-based need. Report minimum safe staffing (2 adults all day) as its own line.
- Room moves: suggest a move date from age, the director confirms each one.

### Tour booking

Families book on the existing WordPress appointment form (30 minutes, 9:00 to 17:00). Build `POST /api/webhooks/tour-booking` (shared-secret header) that creates or updates the lead as `tour_scheduled` and a tour record. Also build a parser for the booking notification email as a fallback, behind a setting. The booking plugin is not yet known, so keep the payload mapping configurable.

## 5. Phases

Each phase ends with a demo script in `docs/DEMO_PHASE_N.md`, passing tests, and migrations that run on a clean database and on the previous phase's database.

### Phase 0: Foundation
Repo, docker-compose, CI, auth with TOTP, roles, audit log, settings, rooms, closed days, seed data, notification engine core (templates with approval, queue, providers, test mode, quiet hours, log, dry-run). Acceptance: log in as each role and see only what the role allows; a template cannot send until approved; test mode redirects every message; quiet hours defer a message to the next weekday.

### Phase 1: Leads
Lead CRUD with quick-add, pipeline board and list, duplicate warning, status changes with rules, tours, paperwork checklist, notes and tasks with mentions, the follow-up table above as scheduled jobs, rate sheets with expiry reminders, waitlist, tour-booking webhook, history-only leads, Monday digest (leads part), reports (leads by status, source, conversion, time to first response, no-show rate). English, Spanish and Arabic starter templates written for the director to edit. Acceptance: creating a lead and moving it through every status triggers exactly the expected emails once, and none for `history_only`; replying stops automation; a no-show triggers the next-morning email; privately paying lead skips `waiting_for_cca`; all with a fake clock in tests.

### Phase 2: Staff and training
Staff roster with fast entry, roles, pay rates (restricted view), availability and time-off requests, training and staff records with certificate upload, status engine and alerts, compliance matrix, per-person profile, export for a licensing visit. Acceptance: expiry alerts fire at 60, 30 and 7 days to the staff member and the director only; pay data is hidden from teachers; missing items show red.

### Phase 3: Scheduling
Children list with fixed schedules, rooms transition planner, requirement computation per block, CP-SAT solver with all rules in section 4, gaps with suggested cover, drag-and-edit grid with live warnings, approve and publish weekly, emails with .ics, confirmation, shift swaps (colleague accepts, then director or office_assistant approves), call-out list ranked by hours worked, labor cost view, daily sign-in sheet and printable PDF. Acceptance: for the seeded demo center the solver produces a schedule that meets ratios, 2-adult minimum, 40-hour cap, breaks and lead teacher per room, or reports the exact gap; same input gives the same output; an expired-CPR-only room is warned.

### Phase 4: Forecast and alerts
Forecast engine, scenarios, alerts, hiring recommendation text, dashboard metrics (occupancy by room, children per teacher vs ratio, hours needed vs scheduled vs available, labor hours and cost per child, funnel, source, response time), Monday digest (full). Acceptance: adding a weighted lead on a given start date changes the expected scenario for that room and week; an urgent shortfall emails the director immediately; overstaffing suggests only the three allowed actions.

### Phase 5: Hardening and optional extras
Backups and restore test, security review, load test for 25 staff and 100 leads, accessibility pass, `docs/RUNBOOK.md`, and the switchable text-message module. Then, if approved, the "Next" items: automatic waitlist offers, substitute call-out board, CCA tracking, calendar sync, live ratio check.

## 6. Working rules

1. Plan the phase in a short checklist before coding; keep it in `docs/PHASE_N_PLAN.md`.
2. Write tests first for every business rule in section 4; use a fake clock and a fake email provider.
3. Do not invent legal rules. Ratios, training periods and retention are settings the director confirms against Iowa HHS rules; mark each with a `needs_director_confirmation` note in `docs/ASSUMPTIONS.md`.
4. Never send a real email or text in development or CI. Test mode stays ON until the director turns it off in production.
5. Use no AI model for scheduling or ratio decisions. An optional Claude summary of gaps is allowed behind a flag and must never receive child or parent identifiers.
6. Keep secrets in environment variables; commit only `.env.example`.
7. After each phase: update `README.md`, list open questions, and stop.

## 7. Open items the build must tolerate

Required trainings per role; exact toddler transition rule; combined-room hours; when children move rooms; max group size; budget and hosting account; booking plugin and calendar app; sender domain details, logo and signature; text-message date and consent wording; current rate sheets; MailSuite replacement. Each is a setting or seed value, not a blocker.

## 8. Later requirements

Requirements added after this file was written (time clock, Phase 6 classroom routines, Phase 7 finance, and decisions confirmed along the way) are in `docs/BUILD_PROMPT_ADDENDUM.md`. Read it together with this file.

The full original specification is `docs/SPECIFICATIONS.md`, and per-module prompts are in `docs/prompts/`.
