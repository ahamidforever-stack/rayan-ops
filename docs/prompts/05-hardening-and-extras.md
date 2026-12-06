# Module prompt 5: Hardening and optional extras

> Reusable Claude Code prompt for this module. Paste it into a fresh Claude Code session opened in the repository root. It is self-contained: the module's purpose, scope, rules, acceptance tests and stop point. Background reading it names is in the repository.

## Before you start
1. Read `CLAUDE.md`, `BUILD_PROMPT.md` and `docs/BUILD_PROMPT_ADDENDUM.md` (later decisions win), then `docs/BUSINESS_SCOPE_AND_PROCESS.md` section 5.18 for the business cycle of this module and `docs/ASSUMPTIONS.md` for every earlier decision.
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
Make the system safe to run, and add the approved optional features.

## Build
- Encrypted daily backups (30 days plus first of each month for 12 months, passphrase kept off the server) and a tested restore; security review (rate limits, CSRF, headers, upload checks, dependency audit); load test for 25 staff and 100 leads (at least 2 workers); accessibility pass with automated scans; `docs/RUNBOOK.md`.
- Text-message module behind `SMS_ENABLED=false` and the `sms_enabled` setting: recorded opt-in, STOP handling, quiet hours, approved templates, test mode. Do not enable.
- Extras (settings, off unless noted): waitlist auto-offers (held for director), CCA board, substitute call-out board, live ratio, one-way calendar link (on), two-way Google Calendar (off).
- Deployment files (`deploy/`), production seed that creates reference data and the first director and office accounts only (never demo users).

## Acceptance
Backup then restore reproduces the data; security and dependency audits clean; load test completes with no errors; every screen passes the accessibility scan; production seed creates no demo users.
