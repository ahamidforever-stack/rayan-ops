# Status and remaining work (updated 11 December 2026)

## Update, 11 December 2026: Phase 14 (teacher phone app) added and approved
Built, tested and approved: a phone-first web app for teachers and substitutes with check-in/out and room roster, one-tap daily care and photos, family messages and incident reports, my day (shifts, room, tasks) and staff push notifications. No new migrations (still 0001 to 0024). The Phase 12 to 14 work also produced `docs/PARENT_APP_HANDOVER.md` and `docs/PHASE_14_PLAN.md`.

Measured on 11 December 2026: **415 backend tests pass; 47 browser tests pass**; ruff, format (142 files), mypy (84 files), `alembic check` and `tsc` clean; generated references current.

**Still only tried against a fake:** everything listed in the 10 December update, plus staff push (needs HTTPS, keys, `test_mode` off, `staff_push_enabled` on, and a Home Screen install on iPhone) and the phone camera upload.
**Open director decisions for Phase 14:** teachers' own phones or center devices, how substitutes sign in, default room for a floater.
**Correction:** the teacher phone app is not a store app. It is the same website laid out for phones.

## Update, 10 December 2026: Phases 12 and 13 added and approved
Built, tested and approved since 9 December: Phase 12 (parent app as an installable web app, invitations, announcements and photos, web push, absence reports, one-time pickup people, family documents, family calendar, Brightwheel-style layout, friendlier Settings screen) and Phase 13 backend (bearer-token phone sign-in, native push through FCM, app links, in-app account closing request, store privacy draft). Migrations now run to 0024.

Measured on 10 December 2026: **401 backend tests pass; 38 browser tests pass**; ruff, format, mypy and `alembic check` clean; generated references current. Coverage was not re-measured; the 9 December figure was 89%.

**Still only tried against a fake:** Stripe, real email and text delivery, Google Calendar, Firebase push, and anything on a real iPhone or Android (push on iPhone needs HTTPS and a Home Screen install).
**Not done:** real-phone and cross-browser tests, the pilot, a restore drill on the production host, attorney review (agreement, auto-pay, photo consent, privacy draft), native Spanish and Arabic review, director approval of the email templates, Odoo-menu comparison.
**Not built, by choice:** the store apps themselves (decision after the pilot; `docs/PARENT_APP_HANDOVER.md`), Stripe live mode, late fees, payment plans, invoice PDFs, state-payment import.
**Developer's first steps:** `docs/RUNBOOK.md` (upgrade sections through Phase 13), then `docs/PILOT_CHECKLIST.md`.

## Update, 9 December 2026: Phases 7 to 11 added and approved
Since the 1 December review the following were built, tested, documented and approved by the president (see each `docs/PHASE_n_PLAN.md` and `DEMO_PHASE_n.md`): Phase 7 finance; Phase 8 parent portal, check-in board, health records, primary caregivers; Phase 9 incidents, daily care and CACFP meals, parent updates and messages, photos with consent, room-wide entries, safety audits; Phase 10 enrollment agreements with built-in e-sign; Phase 11 invoices (weekly or monthly per child), payments received, Stripe hosted pages (test mode only), auto-pay and refunds. Migrations now run to 0017.

Measured on 9 December 2026:
- **337 backend tests pass; coverage 89% overall.** Lowest: `payment_providers.py` 69% (the real Stripe branches), `providers.py` 64%.
- **28 browser tests pass**, including accessibility scans on the new screens.
- Lint, format, type checks and `alembic check` clean; `pip-audit` and `npm audit` report no known vulnerabilities; GitHub CI green on the Phase 11 commit.

**Still only tried against a fake (needs a real-service test):** Stripe checkout, webhook and auto-pay charges (practice provider plus signed sample events only; Stripe was unreachable from the build environment), real email and text delivery, Google Calendar.
**Not done:** the Odoo-menu comparison (needs a browser), phone and cross-browser testing (desktop Chrome only), a pilot with real users, a restore drill, attorney review of the agreement and auto-pay wording, native review of Spanish and Arabic text, director approval of the email templates (35 family emails and 15 staff alerts in `docs/Email_Templates_for_Director.pdf`).
**Not built, by choice:** Stripe live mode (refused until `STRIPE_ALLOW_LIVE`), late fees, payment plans, card-fee pass-through, invoice PDFs, state-payment import, native mobile apps and push notifications, Arabic text in agreement PDFs, a friendlier Settings screen (sections, toggles, units, a setup checklist).
**Developer's first steps for the new phases:** `docs/RUNBOOK.md` sections "Upgrading to Phase 8" to "Upgrading to Phase 11", then add Stripe test-mode keys and run one real test payment and one auto-pay charge.

The tables below are the 1 December review and have not been recounted; the percentages do not yet include Phases 8 to 11.

Read with `docs/HANDOVER.md`. This is the honest picture of what is finished, how it was measured, and what is left.

## The percentages

The scope is every item in `BUILD_PROMPT.md` plus the approved extras, the time clock and Phase 6: **55 items**, each counted equally. This is a rough measure, not a project-management earned-value figure.

| Group | Items | Share |
|---|---|---|
| Built and proven (tests, and browser checks where there is a screen) | 40 | **73%** |
| Built, but only tried against a fake (needs a real-service test) | 6 | **11%** |
| Partly built | 5 | **9%** |
| Not built | 4 | **7%** |

- **About 88% of the planned system is built** (counting a partly built item as half). About **12%** is left for the developer: 4 items not built, 5 finished only in part, and real-service testing of 6 items.
- The business rules in section 4 of the build prompt are all built and tested. What is left is plumbing around the edges (real email delivery tracking, file storage, a message log screen, the on-screen wording editor), connecting and testing real services, deployment, and polish.
- This is the share of the software, not of getting the center running. The director's own tasks (confirming settings, approving wording, entering data, piloting) are listed in `docs/DIRECTOR_GO_LIVE_PACK.md` and are not part of the 12%.

## Quality numbers (measured, from a fresh copy of the repository)
- 212 backend tests pass; coverage 87% overall, 92% on `services/` (target was 80%).
- 14 browser tests pass, including automated accessibility scans on every screen (plus one extra run with a populated schedule).
- Lint, formatting and type checks clean; dependency audits clean (backend and frontend); database migrations run up, down and up again on PostgreSQL with no drift.
- Load test (25 staff, 100 leads): 211 requests, 0 errors; the schedule builder took about 26 seconds. With 8 simultaneous users the dashboard slowed to about 5 seconds.
- Repository scan: no secrets, no real personal data, no TODO markers, business numbers all in the settings table.
- Weakest covered files: the real Postmark and Twilio code paths (`providers.py` 64%), `routers/leads.py` 68%, `calendar_sync.py` 70%.

## Deliberate differences from BUILD_PROMPT
| BUILD_PROMPT said | What was built | Why |
|---|---|---|
| Celery or RQ with Redis for jobs | One small worker process (`app/worker.py`) with a PostgreSQL lock so only one runs | Fewer parts to run for one center. Keep exactly one worker. |
| TanStack Query and a component library | Plain `fetch` and hand-written components | Small app; fewer dependencies. Can be introduced later. |
| Python 3.12 | Developed on 3.13, CI on 3.12 | Both pass. |
| Optional Claude summary of schedule gaps | Not built | Optional; would need a flag and no personal identifiers. |

## Item by item
| Group | Item | Status | Note |
|---|---|---|---|
| Foundation | Sign-in, two-step code, roles, login limits, CSRF | Built and proven |  |
| Foundation | Audit log of every change | Built and proven |  |
| Foundation | Settings table and Settings screen (89 settings) | Built and proven | 44 await director confirmation |
| Foundation | Rooms, closed days, room combinations | Built and proven |  |
| Foundation | Seed data and first-account start-up | Built and proven | Fixed in the final QA: production start-up used to refuse to run |
| Foundation | Notification engine: approval, queue, test mode, quiet hours, dry run | Built and proven |  |
| Foundation | Email sending through Postmark | Built, needs a real-service test | Tested with a fake provider only; never sent through the real service |
| Foundation | Email sending through Amazon SES | Not built | Listed in BUILD_PROMPT; not needed if Postmark is used |
| Foundation | File storage for certificates | Partly built | Local disk only; the S3-compatible option in BUILD_PROMPT is not built |
| Leads | Lead entry, duplicate warning, pipeline board | Built and proven |  |
| Leads | Statuses and rules, tours, six-item paperwork list | Built and proven |  |
| Leads | Notes, tasks, mentions | Built and proven |  |
| Leads | Automatic follow-up emails (the full timing table) | Built and proven | Tested with a fake clock |
| Leads | Rate sheets and expiry reminders | Built and proven |  |
| Leads | Waitlist with ordering and spot offers | Built and proven |  |
| Leads | Tour-booking webhook | Built, needs a real-service test | Mapping is configurable; never tried with the real WordPress booking plugin |
| Leads | Booking-notification email parser (fallback) | Not built | Only needed if the plugin cannot call the webhook |
| Leads | Monday digest and lead reports | Built and proven |  |
| Leads | Starter wording in English, Spanish, Arabic | Built and proven | Spanish and Arabic need a native speaker's read before approval |
| Staff and training | Staff roster, roles, restricted pay view | Built and proven |  |
| Staff and training | Availability, time-off and change requests | Built and proven |  |
| Staff and training | Training records, certificates, status engine | Built and proven |  |
| Staff and training | Alerts at 60, 30, 7 days and daily reminders | Built and proven |  |
| Staff and training | Compliance matrix, licensing export, profile | Built and proven |  |
| Scheduling | Children, fixed schedules, room transition planner | Built and proven |  |
| Scheduling | Teachers needed per room per half hour | Built and proven |  |
| Scheduling | Automatic schedule builder (all rules, repeatable) | Built and proven | About 26 to 30 seconds for 25 staff |
| Scheduling | Schedule grid editing with live warnings | Built and proven |  |
| Scheduling | Publish, calendar file, staff confirmation | Built and proven |  |
| Scheduling | Shift swaps and approvals | Built and proven |  |
| Scheduling | Call-out list and labor cost view | Built and proven |  |
| Scheduling | Daily sign-in sheet and printable PDF | Built and proven |  |
| Forecast | 12-week forecast, three scenarios | Built and proven |  |
| Forecast | Urgent and overstaffing alerts | Built and proven |  |
| Forecast | Dashboard metrics and full Monday digest | Built and proven |  |
| Hardening | Backups with restore test | Built and proven | Restore drilled on PostgreSQL; passphrase custody is the director's |
| Hardening | Security review | Built and proven | Internal review only; no outside penetration test |
| Hardening | Load test (25 staff, 100 leads) | Built and proven | 8 simultaneous users made the dashboard slow (about 5 seconds) |
| Hardening | Accessibility pass | Partly built | Automated scans on every screen pass; manual screen-reader checks not done |
| Hardening | Runbook and deployment files | Built, needs a real-service test | Files validate; the Docker stack has never been run end to end |
| Hardening | Text messaging module (switched off) | Built, needs a real-service test | Tested with a fake provider; Twilio never connected |
| Approved extras | Automatic waitlist offers (held for director) | Built and proven |  |
| Approved extras | Substitute call-out board | Built and proven |  |
| Approved extras | Child Care Assistance tracking board | Built and proven |  |
| Approved extras | Live ratio check | Built and proven | Floaters with no room are not counted; no alert email |
| Approved extras | Google Calendar link | Built, needs a real-service test | Tested against a fake calendar only |
| Added later | Time clock tablet and staff PINs | Built and proven |  |
| Added later | Payroll hours and Gusto file | Built, needs a real-service test | File format matches Gusto's headings; no real import tried |
| Added later | Classroom routines and daily tasks (Phase 6) | Built and proven |  |
| Messaging gaps | Message log screen (all sent mail and its status) | Partly built | API only; the screen shows only items waiting for review |
| Messaging gaps | Delivered and bounced tracking | Not built | No provider webhooks |
| Messaging gaps | Template wording editor on screen | Partly built | API only; the developer changes wording today |
| Quality | Automated tests, CI, lint, type checks | Built and proven | 212 backend tests (87% coverage; services 92%), 14 browser tests |
| Quality | Frontend unit tests | Not built | Only end-to-end browser tests exist |
| Quality | Phone-friendly screens | Partly built | Responsive basics; not tried on real phones |

## Backlog for the developer
Estimates are rough working days for one developer who has read `HANDOVER.md`. They are guesses, not quotes.

### Before real families and staff use it (about 6 to 10 days)
| # | Task | Days |
|---|---|---|
| 1 | Deploy on the real host: server, DNS, TLS, `.env`, first accounts, per `docs/RUNBOOK.md`. Run the Docker stack end to end (never done) | 1 to 2 |
| 2 | Postmark account, sender domain, SPF/DKIM/DMARC per `docs/EMAIL_SETUP.md`; send real test mail to the test list; confirm delivery | 0.5 to 1 |
| 3 | Backups on a schedule, a copy off the server, one restore drill on the production host | 0.5 |
| 4 | Gusto: import one trial payroll file; fix the file if Gusto rejects it | 0.5 |
| 5 | WordPress booking plugin: set `tour_webhook_field_map` and the secret; test a real booking. If the plugin cannot call a webhook, build the email-parser fallback | 0.5 to 1 (plus 1 to 2 for the parser) |
| 6 | Try the teacher screens on real iPhone and Android phones; fix layout problems | 1 to 2 |
| 7 | Spanish and Arabic starter wording read by a native speaker (director arranges); update templates | 0.5 |
| 8 | Dashboard speed with 5 to 10 users at once (add caching or indexes) | 1 to 2 |

### First month (about 9 to 14 days)
| # | Task | Days |
|---|---|---|
| 9 | Message log screen and Postmark delivered/bounced webhooks | 2 to 3 |
| 10 | On-screen template wording editor (re-approval already works through the API) | 1 to 2 |
| 11 | S3-compatible storage for certificates, or keep a backed-up disk volume and drop this item | 1 to 2 |
| 12 | Google Calendar: connect a real service account, test one-way sync | 1 |
| 13 | Monitoring: uptime check, worker heartbeat alert, error tracking | 1 |
| 14 | Frontend unit tests and a permanent browser test with a populated schedule | 2 to 3 |
| 15 | Manual accessibility checks with a screen reader | 1 |

### Later, only if wanted (about 5 to 8 days, plus outside work)
- Amazon SES provider (0.5 to 1); live-ratio alert email and floaters in the live ratio (1); text messages with Twilio (2, plus counsel's review of the consent wording); per-child diaper logs, parent view and weekday-specific routines (each its own phase); an outside penetration test.

## Known limits (accepted, documented in `docs/ASSUMPTIONS.md`)
44 of the 89 settings are starting guesses waiting for the director's confirmation against Iowa HHS rules; the combined-room rule, toddler mixed mode and training periods are among them. Routine tasks start as samples until the director confirms them. The live ratio does not count floaters with no room. There is no undo for a published schedule except call-outs and swaps.

## Where things are
`docs/HANDOVER.md` (start here), `ARCHITECTURE.md`, `ALGORITHMS.md`, `RUNBOOK.md`, `SECURITY_REVIEW.md`, `ACCESSIBILITY.md`, `ASSUMPTIONS.md`, `reference/` (generated data model, API, settings, messages), `DEMO_PHASE_0.md` to `DEMO_PHASE_6.md`.
