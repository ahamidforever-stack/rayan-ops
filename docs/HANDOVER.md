# Developer handover

## Start here
Also: `docs/SPECIFICATIONS.md` (original specification), `BUILD_PROMPT.md` plus `docs/BUILD_PROMPT_ADDENDUM.md` (build prompts), and `docs/prompts/` (one reusable prompt per module).

0. `docs/BUSINESS_SCOPE_AND_PROCESS.md`: the business behind every module and the full cycle of each process. Read this first to understand what the system is for.
1. `docs/STATUS_AND_REMAINING_WORK.md`: what is finished (about 88%), how that was measured, and your prioritized backlog with estimates.
2. `docs/RUNBOOK.md`: deploy and operate.
3. `docs/DIRECTOR_GO_LIVE_PACK.md`: what the director will do and decide, so you know what to wait for.

## What this is
A FastAPI + PostgreSQL backend, a React + TypeScript (strict) frontend and a background worker. Roles: admin, director, office assistant, teachers and other staff, substitutes, cook. Managers (admin, director, office) see everything; floor staff see their own schedule, requests, training and time.

## Technical documents
| Document | What it gives you |
|---|---|
| `docs/ARCHITECTURE.md` | Components, diagram, request flow, roles |
| `docs/ALGORITHMS.md` | Ratio rules, scheduler, forecast, messaging, time clock rules |
| `docs/reference/DATA_MODEL.md` | Every table and column, relationship diagram (generated) |
| `docs/reference/API.md`, `openapi.json` | Every endpoint, who may call it, query and body schema (generated) |
| `docs/reference/SETTINGS.md` | Every setting, default, scope, whether the director must confirm (generated) |
| `docs/reference/MESSAGES.md` | Every automatic email, languages, placeholders, where it is sent from (generated) |
| `BUILD_PROMPT.md` | The functional requirements and acceptance tests |

The four generated files come from the code: run `make docs` after changing models, routes, settings or templates. A test and CI fail when they are stale.

## Layout
```
backend/app/
  main.py            app, security headers, router wiring, production start-up guard
  config.py          environment settings (Config); production_problems()
  models.py          all SQLAlchemy models
  routers/           HTTP API by area: auth, admin, leads, messaging, staff, scheduling,
                     children, timeclock, insights (dashboard, forecast, reports), calendar, sms, extras
  services/          business logic (no HTTP): leads, followups, notifications, quiet_hours,
                     requirements (ratios), scheduling (CP-SAT solver), forecast, metrics, reports,
                     timeclock, training, waitlist, sms, calendar_feed, calendar_sync, extras, settings_service,
                     plus Phases 7 to 13: finance, billing, payments, contracts, incidents, daily_care, families,
                     family_desk, push, mobile_auth, photos, announcements, attendance
  worker.py          loop: follow-ups, email queue, training and staffing alerts, waitlist offers, calendar sync
  backup.py          create / verify / restore / prune
  loadtest.py        load test harness
  seed*.py           starting data; demo data (fake) only outside production
backend/alembic/     migrations 0001 to 0024 (named unique indexes; SQLite uses batch mode)
backend/tests/       401 tests (10 Dec 2026), SQLite in memory, fake clock via `now` arguments
frontend/src/        one file per screen; api.ts handles CSRF
frontend/e2e/        Playwright smoke tests and axe accessibility scans
deploy/              nginx examples, production docker compose
docs/                everything else
```

## Rules that must not be broken (from CLAUDE.md and BUILD_PROMPT.md)
- Business numbers (ratios, hours, thresholds, weights, quiet hours) are rows in the settings table (`services/settings_service.py` DEFAULTS), never constants in code. Settings flagged `needs_director_confirmation` are guesses awaiting the director.
- Test mode for outgoing messages is ON by default. Never send real email or text from dev or CI; real providers refuse to start outside production.
- No real personal data in the repo. Seed data is fake.
- Templates cannot send until the director approves them; a few (offers, rate quotes) are held for review on every send.
- Text messages stay off (`SMS_ENABLED=false` and the `sms_enabled` setting) until approved; no text without recorded opt-in; STOP is always honored.
- Alembic autogenerate for schema changes, then run `alembic check` on both PostgreSQL and SQLite.
- Python: ruff and mypy clean, pytest. Frontend: TypeScript strict, Playwright.
- One phase at a time, stop for approval.

## Key design points
- **Ratios and staffing:** `services/requirements.py` turns children's weekly schedules into required teachers per 30-minute block per room (youngest child sets the ratio in combined rooms). The scheduler and forecast both use it.
- **Scheduler:** OR-tools CP-SAT in two passes (fewest uncovered blocks, then lowest cost). Weights are in the `solver_weights` setting. About 30 seconds for 25 staff; run API with at least 2 workers.
- **Forecast:** 12 weeks, three scenarios (confirmed, expected, optimistic); leads weighted by status; seasonal factors scale leads only.
- **Notifications:** `notifications.prepare()` decides queued, held, skipped or needs_review; `process_queue()` sends with retries. All idempotent by key.
- **Finance (Phase 7):** `services/finance.py` (pure maths over `child_billing` segments, `expenses` occurrences and time-clock hours; everything in cents, up to today) and `routers/finance.py` (director and admin only). Dashboard cards are `FinanceCards` in `frontend/src/Finance.tsx`, shown only when the user is director or admin; the office-visible `/api/dashboard` carries no money. Revenue is expected, not cash received.
- **Classroom tasks (Phase 6):** `services/classroom.py` gives each routine task part to the room's own teachers scheduled then (published shifts, breaks excluded), fairly rotated; generation is idempotent and re-run by the worker and when screens open, so call-outs move unfinished tasks. Routines are `routine_tasks` (sample until confirmed); results are `task_assignments`. `seed_routines.py` holds the sample routines.
- **Time clock:** kiosk tablets with device token plus staff PIN; entries are never deleted, only voided; pay periods are bi-weekly from `payroll_period_anchor`.
- **Security:** sessions in signed cookies with `iat`; password change signs out everywhere; CSRF header on every state-changing call; `tests/test_security.py` fails if any route is added without a login unless it is on the public list.

## Environments
Development: `make dev` (Docker) or run `uvicorn app.main:app --reload`, `python -m app.worker` and `npm run dev` yourself. CI: `.github/workflows/ci.yml` (lint, types, tests with 80% coverage floor, dependency audits, migration round trip on PostgreSQL, browser tests). Production: `docs/RUNBOOK.md`.

## Known limitations and open items
- Email provider (Postmark) and Google Calendar service account have not been exercised against the real services.
- Gusto import: a names-and-hours CSV is provided; Gusto publishes no fixed employee column names (Smart Import matches by name). Try one import before the first payday.
- No alert email for the live ratio; floaters with no room on their shift are not counted in a room's live ratio.
- Frontend has no unit tests; coverage is by Playwright smoke and accessibility scans.
- Run exactly one worker. On PostgreSQL a second worker exits at start-up (advisory lock); each worker job is isolated so one failure never stops email sending.
- Settings and email wording marked "needs confirmation" in `docs/ASSUMPTIONS.md` are the director's decisions.

## Phase 8 (approved)
Parent portal, attendance board, health records, primary caregivers. See `docs/PHASE_8_PLAN.md`, `docs/ASSUMPTIONS.md`. Migration 0012. New roles: parent. Dependencies: `any_user`, `current_user` (staff only), `parent_user` in `app/deps.py`.

## Phase 9 (approved)
Incidents, daily care and CACFP, parent updates and messages, safety audits. Migration 0013. Services: `incidents.py`, `daily_care.py`, `parent_messages.py`, `safety.py`. Routers: `incidents`, `care`, `safety`, plus new `/api/parent/children/{id}/updates|incidents|messages`. See `docs/PHASE_9_PLAN.md`.

## Phase 10 (approved)
Enrollment agreements with e-sign. Migration 0015. Service `contracts.py`, router `contracts`, parent routes under `/api/parent/children/{id}/contracts`. See `docs/PHASE_10_PLAN.md`.

## Phase 11 (approved)
Invoices, payments, Stripe hosted pages (test mode) and auto-pay. Migration 0016. Services: `billing.py` (invoices, balances, desk payments), `payments.py` (checkout, webhook events, auto-pay run, refunds), `payment_providers.py` (fake and Stripe). Routers: `billing` (director and admin) and the public `/api/webhooks/stripe`, plus `/api/parent/invoices`, `/autopay`, `/checkout`. Worker step "auto-pay". See `docs/PHASE_11_PLAN.md`.

## Phase 12 (approved)
Parent app as an installable web app (PWA) and family tools. 12a install and layout, 12b invitations and password reset, 12c announcements and photo handling, 12d web push (VAPID) and notification choices, 12e absence reports, one-time pickup people, family document uploads and the family calendar, 12f Brightwheel-style layout (Home, Messages, Payments, Paperwork, More tabs; daily email switch). Migrations 0017 to 0021. Services: `families.py`, `family_desk.py`, `push.py`, `photos.py`, `announcements.py`. Frontend: `Portal.tsx`, `FamilyTools.tsx`, `FamilyDesk.tsx` (staff "Family desk" tab), `Notifications.tsx`, `Install.tsx`, a friendlier `Settings.tsx` (topic groups, search). See `docs/PHASE_12_PLAN.md`; the parent screens are described for a mobile developer in `docs/PARENT_APP_HANDOVER.md`.

## Phase 13 (approved 10 Dec 2026): backend for a store app
13a bearer-token phone sign-in with refresh rotation and reuse detection (`services/mobile_auth.py`, `routers/mobile.py`, migration 0022, settings `mobile_access_minutes`, `mobile_refresh_days`, `mobile_max_devices`). 13b native push through FCM HTTP v1 (`services/push.py`: `FcmProvider`, `FakeNativeProvider`; migration 0023; production needs `FCM_PROJECT_ID` and `FCM_SERVICE_ACCOUNT_FILE`, the key kept outside the repo). 13c app links (`routers/wellknown.py`, needs `IOS_APP_ID`, `ANDROID_PACKAGE`, `ANDROID_CERT_SHA256`), in-app account closing requests (`DeletionRequest`, migration 0024, director/admin decide in Family desk). None of this has been run on a real phone or against real Firebase. See `docs/PHASE_13_PLAN.md`.

## Phase 14 (approved 11 Dec 2026): teacher phone app
Phone-first web app (PWA) for floor staff, no new migrations (still 0001 to 0024). On a viewport of 700 px or less, teacher and substitute roles get `StaffApp` (`App.tsx`); managers keep the desktop layout, and a "full site" choice is remembered in sessionStorage. 14a check-in/out, room roster and "my day" (`routers/staff_app.py`, `GET /api/staff-app/today`, `StaffApp.tsx`, idle sign-out via setting `staff_idle_lock_minutes`); 14b tap-grid daily care through `/api/care/bulk` with Undo, child page with photos (`StaffCare.tsx`); 14c family messages inbox with a waiting count (`GET /api/care/messages/waiting`) and incident reports (`StaffMessages.tsx`, `StaffIncidents.tsx`); 14d staff push for shift published, call-out cover, swaps and family messages (`push.py` staff kinds, `/api/staff-app/push*`, setting `staff_push_enabled`, default off). No phone time clock by design: the kiosk tablet is the only clock. Every new floor route is listed in `FLOOR_ONLY` in `tests/test_security.py`. Not tested on a real phone; the care photo upload is covered by backend tests only. See `docs/PHASE_14_PLAN.md` and `docs/RUNBOOK.md` (staff notifications).

## Where things stand (11 Dec 2026)
Backend 415 tests pass, 47 browser tests pass, ruff, format, mypy and `alembic check` clean, generated references current. Still untested against real services: Stripe, Postmark, Twilio, Google Calendar, Firebase, and real phones. Public use waits on the director and attorney items in `docs/PILOT_CHECKLIST.md` and `docs/DIRECTOR_GO_LIVE_PACK.md`.
