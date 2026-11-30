# Rayan Academy Operations Platform

Leads and follow-up, staff scheduling, staffing forecast and training tracking for Rayan Academy.

- Scope, rules and phases: `BUILD_PROMPT.md`
- Current phase: **Phase 3 (scheduling)**, built on Phase 0 (foundation), Phase 1 (leads) and Phase 2 (staff and training). Demo scripts: `docs/DEMO_PHASE_0.md`, `docs/DEMO_PHASE_1.md`, `docs/DEMO_PHASE_2.md, docs/DEMO_PHASE_3.md, docs/DEMO_TIME_CLOCK.md`
- Run: `cp .env.example .env && make dev`, then open http://localhost:5173
- Test: `make test` (backend), `make e2e` (browser smoke tests), `make lint` (ruff and mypy)
- Assumptions to confirm: `docs/ASSUMPTIONS.md`

Open questions for the director are listed at the end of `docs/ASSUMPTIONS.md`.

No real children, parents or staff data belongs in this repository. Demo data is fake.

## Phase 4: forecast, alerts, dashboard, reports

Dashboard (first screen for managers), 12-week staffing forecast with three scenarios, urgent shortage emails, overstaffing suggestions, a Reports section with CSV downloads, and the full Monday digest. See `docs/PHASE_4_PLAN.md`, `docs/DEMO_PHASE_4.md` and the Phase 4 section of `docs/ASSUMPTIONS.md`.

## Phase 5: hardening and extras

Security review with automated checks, encrypted backups with a restore drill, load test, accessibility pass, `docs/RUNBOOK.md`, a text-message module that is built but OFF (`docs/SMS.md`), and an Operations tab (live ratio, substitute call-outs, CCA board, waitlist offers). See `docs/PHASE_5_PLAN.md`, `docs/DEMO_PHASE_5.md`, `docs/SECURITY_REVIEW.md`, `docs/ACCESSIBILITY.md`.
