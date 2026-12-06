# Module prompt 6: Time clock and payroll hours

> Reusable Claude Code prompt for this module. Paste it into a fresh Claude Code session opened in the repository root. It is self-contained: the module's purpose, scope, rules, acceptance tests and stop point. Background reading it names is in the repository.

## Before you start
1. Read `CLAUDE.md`, `BUILD_PROMPT.md` and `docs/BUILD_PROMPT_ADDENDUM.md` (later decisions win), then `docs/BUSINESS_SCOPE_AND_PROCESS.md` section 5.15 for the business cycle of this module and `docs/ASSUMPTIONS.md` for every earlier decision.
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
Accurate, auditable hours for bi-weekly payroll through Gusto.

## Build
- Entries are clock-in and clock-out pairs. A break is clock out then clock in; no automatic deduction. Entries are never deleted; corrections void and replace with a required reason and an audit entry.
- Everyone clocks in except people marked salaried (the director).
- Front-desk tablet kiosk at `/kiosk`: device token (shown once, stored hashed), tap name plus 4 to 6 digit PIN or scan a QR badge, optional `kiosk_allowed_ips`. Five wrong PINs lock that person for 5 minutes; a second tap within 20 seconds is ignored.
- Office screens: Today board comparing punches to the published schedule (In, In late after 5 minutes, Not in yet, Done, missing clock-out after 14 hours); hours and pay by period; timesheets and corrections (director and office only, not admin; overlaps and future times refused); set total hours for a person for one day (reason required, max 16 hours, 0 = not worked); tablets, PINs and badges.
- Pay periods 14 days Monday to Sunday from `payroll_period_anchor` (2026-11-30), pay date the Friday of the second week. Overtime 1.5 times over 40 hours in a Monday to Sunday week. Exact hours unless `punch_rounding_minutes` is set.
- Payroll CSV for Gusto: Employee ID, First name, Last name, Job title, Period start, Period end, Pay date, Regular hours, Overtime hours, Hourly rate, Gross pay. Match Gusto's own import template once available. Staff see their own hours without pay.

## Acceptance
Punch, break and overtime math correct across a week; a correction is audited and nothing is deleted; wrong PIN lockout works; the payroll file totals match the screen.
