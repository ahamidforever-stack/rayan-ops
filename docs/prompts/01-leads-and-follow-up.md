# Module prompt 1: Leads, tours, paperwork, follow-up automation, waitlist, rate sheets

> Reusable Claude Code prompt for this module. Paste it into a fresh Claude Code session opened in the repository root. It is self-contained: the module's purpose, scope, rules, acceptance tests and stop point. Background reading it names is in the repository.

## Before you start
1. Read `CLAUDE.md`, `BUILD_PROMPT.md` and `docs/BUILD_PROMPT_ADDENDUM.md` (later decisions win), then `docs/BUSINESS_SCOPE_AND_PROCESS.md` section 5.3 to 5.7 for the business cycle of this module and `docs/ASSUMPTIONS.md` for every earlier decision.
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
Turn enquiries into enrolled families with timely, consistent, approved follow-up.

## Build
- Lead CRUD with quick-add, board and list, duplicate warning (email or phone), notes with mentions, tasks.
- Statuses: new, tour_scheduled, toured, interested, pending_paperwork, waiting_for_cca, active, waitlist, not_enrolled (reason required: price, hours, location, chose_elsewhere, no_response, no_longer_needed, other). Rules: privately paying families skip waiting_for_cca; active requires all six paperwork items plus paid (private) or CCA approved.
- Tours with outcome attended, no_show, cancelled; no-show returns the lead to new and emails the next morning.
- Paperwork checklist: exactly six items (vaccination record, enrollment form, physical form, permission form, allergy form, handbook acknowledgment); store done and date only.
- Follow-up automation as scheduled, state-driven, idempotent jobs: thank-you plus call task; tour confirmation and 24-hour reminder; no-show next morning; toured follow-up 1 after 24 hours (quotes the current rate sheet, held for director release) and follow-up 2 after 3 days; interested next steps; paperwork list every 3 days with a director alert after 10; CCA explanation every 7 days; welcome when active; waitlist confirmation and 30-day check-in. Stop on reply, unsubscribe, history-only, or leaving the status. Repeats send only the current interval.
- Rate sheets with start and end date, reminders 14 days before and on the end date.
- Waitlist per room, oldest first, reorder, "send spot offer" held for the director; optional auto-prepared offers behind `waitlist_auto_offers` (off).
- CCA board: families waiting on assistance, flagged after `cca_followup_days`.
- `POST /api/webhooks/tour-booking` (shared secret, configurable field map) creating or updating a lead as tour_scheduled plus a tour.
- English, Spanish and Arabic starter templates (Arabic right to left). Monday leads digest. Reports: leads by status and source, conversion, time to first response, no-show rate.

## Acceptance
Creating a lead and moving it through every status triggers exactly the expected emails once and none for history-only; replying stops automation; a no-show triggers the next-morning email; a private-pay lead skips waiting_for_cca; all tested with a fake clock.
