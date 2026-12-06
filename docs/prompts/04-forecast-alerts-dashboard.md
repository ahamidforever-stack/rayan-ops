# Module prompt 4: Forecast, alerts, dashboard, digest, reports, operations

> Reusable Claude Code prompt for this module. Paste it into a fresh Claude Code session opened in the repository root. It is self-contained: the module's purpose, scope, rules, acceptance tests and stop point. Background reading it names is in the repository.

## Before you start
1. Read `CLAUDE.md`, `BUILD_PROMPT.md` and `docs/BUILD_PROMPT_ADDENDUM.md` (later decisions win), then `docs/BUSINESS_SCOPE_AND_PROCESS.md` section 5.13 and 5.14 for the business cycle of this module and `docs/ASSUMPTIONS.md` for every earlier decision.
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
See staffing problems weeks ahead and measure the business.

## Build
- 12-week forecast in 30-minute blocks with three scenarios (confirmed, expected, optimistic). Leads count as a fraction of a child: expected weights pending paperwork 80%, waiting for CCA 60%, interested 40%, toured 25%; optimistic 100, 90, 70, 50 (guess). Seasonal factor scales lead weights only (May to June 0.85; July to September and December to January 1.1). Leads without a start date or without birth date and program are listed as left out, never guessed.
- Shortfall = a block needing more than available or a week where needed hours exceed available; consecutive weeks form an episode; urgent if it starts within `hiring_lead_days` (21). Urgent shortfalls email director and office once per scenario and week, may bypass weekend quiet hours; `alert_scenario` chooses the scenario.
- Overstaffing: scheduled hours more than 15% above need for 2 or more weeks; only three suggestions (shorter shifts, move a teacher to another room for part of the week, unpaid time off) with the cost of excess hours. Minimum safe staffing as its own line; director, cook and office excluded from ratio need.
- Dashboard: occupancy by room, children per teacher at the busiest block, hours needed vs scheduled vs available, labor hours and cost per child, funnel, sources, response time, record status. Monday digest. Reports with CSV: leads, enrollment, forecast, labor cost, staff hours, training.
- Operations screen: live ratios (children expected now vs teachers clocked in for that room), substitute call-out board, CCA board, waitlist offers, text status.

## Acceptance
Adding a weighted lead on a given start date changes the expected scenario for that room and week; an urgent shortfall emails the director immediately; overstaffing suggests only the three allowed actions.
