# Module prompt 2: Staff roster, availability, requests, training and compliance

> Reusable Claude Code prompt for this module. Paste it into a fresh Claude Code session opened in the repository root. It is self-contained: the module's purpose, scope, rules, acceptance tests and stop point. Background reading it names is in the repository.

## Before you start
1. Read `CLAUDE.md`, `BUILD_PROMPT.md` and `docs/BUILD_PROMPT_ADDENDUM.md` (later decisions win), then `docs/BUSINESS_SCOPE_AND_PROCESS.md` section 5.10 and 5.11 for the business cycle of this module and `docs/ASSUMPTIONS.md` for every earlier decision.
2. Check the current code first (`backend/app/services`, `backend/app/routers`, `frontend/src`, `docs/reference/`). This module may already exist: if so, extend or fix it, do not rebuild it.
3. Write a short checklist in `docs/PHASE_N_PLAN.md` style before coding.

## Working rules (always)
- Business numbers (ratios, hours, thresholds, weights, quiet hours, percentages) live in the `settings` table via `settings_service.DEFAULTS`, never in code. Mark guesses `needs_confirmation`.
- Test mode for outgoing messages stays ON by default. Never send a real email or text from dev or CI.
- No real children, parents or staff data anywhere in the repo. Seed data is fake.
- Tests first for every business rule, with a fixed clock (never the real date) and a fake email provider.
- Every data change writes an audit entry. Never delete money, time or audit records; void with a reason.
- Pay rates, labor cost and finance are manager-only data; add a permission test for any new endpoint that could expose them.
- Python: ruff and mypy clean, pytest. Frontend: TypeScript strict, Playwright smoke test plus an accessibility scan for each new screen.
- Commands: `make dev`, `make test`, `make migrate`, `make seed`, `make docs` (regenerates `docs/reference`).
- Update `docs/ASSUMPTIONS.md` (new guesses), `docs/DEMO_*.md`, the director guide section and `README.md`.
- Build this one module, run all tests, give a short demo script, **stop and wait for approval**.

## Purpose
The people facts that scheduling and payroll need, and proof that training and records are current.

## Build
- Staff roster with fast entry: job title, employment type, start date, phone, hourly rate (restricted), home room, weekly hour cap, whether they clock in, notes. Temporary password shown once.
- Weekly availability pattern plus date exceptions; staff request changes, time off or unavailable days; director or office assistant approves or declines with a note and the staff member is emailed. No pattern on file means available any time (the screen says so).
- Training and record types, editable: Pediatric CPR, AED, Pediatric first aid, Child abuse and mandated reporter, Safety, Safe sleep and infant care, Medication administration, Orientation (due 30 days after start), Annual professional development hours; records: background check, child abuse registry check, health screening, TB test, license. Required-per-role mapping is editable seed data needing director confirmation.
- Records store completion date, provider, certificate upload (PDF, PNG or JPEG up to 10 MB, checked by content), expiry from renewal period, status current, expiring, expired, missing.
- Alerts to the staff member and the director at 60, 30 and 7 days (an item entered late gets only its current window); daily reminders when expired or missing (one email per person, one summary for the director); a missing item stays quiet 14 days after the start date.
- Compliance matrix, per-person profile, export for a licensing visit. Pay data never appears in "my profile".

## Acceptance
Expiry alerts fire at 60, 30 and 7 days to the staff member and the director only; pay data is hidden from teachers; missing items show red.
