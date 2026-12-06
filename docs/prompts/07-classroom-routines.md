# Module prompt 7: Classroom routines and daily tasks

> Reusable Claude Code prompt for this module. Paste it into a fresh Claude Code session opened in the repository root. It is self-contained: the module's purpose, scope, rules, acceptance tests and stop point. Background reading it names is in the repository.

## Before you start
1. Read `CLAUDE.md`, `BUILD_PROMPT.md` and `docs/BUILD_PROMPT_ADDENDUM.md` (later decisions win), then `docs/BUSINESS_SCOPE_AND_PROCESS.md` section 5.16 for the business cycle of this module and `docs/ASSUMPTIONS.md` for every earlier decision.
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
Give each room's daily routine to the teachers working there, fairly rotated, ticked off by the teacher, visible to the director.

## Build
- `routine_tasks` per room (name, time, parts, part label, notes, order, active, confirmed) and `task_assignments` per day and part (person, who assigned, flag doubled_up, no_teacher or not_in_room, done time, done by, note; unique per task, date, part).
- Generation (idempotent, rerun by the worker and when screens open): eligible people are scheduled in that room whose shift covers the task time and not on break, with a job title in `task_eligible_titles` (lead and assistant). Keep done, hand-set and still-eligible rows. Choose by smallest (parts of this task already held today, times given this task in `task_rotation_days`, tasks held today, rotating position). Fewer people than parts: doubled up and flagged; nobody: no_teacher. Rooms with nobody scheduled that day get no tasks.
- Teacher "My day": mark done with optional note, undo same day, take over a task. Manager "Room tasks" board by room and day with status (done, unstaffed, upcoming, due, overdue after `task_overdue_minutes` 30), reassign, edit routines (office edits reset confirmation; director confirms a task or a whole room).
- Daily summary email at `task_summary_time` (18:30) to director and office, once per day, urgent so it bypasses quiet hours; held until the template is approved. Overdue tasks also appear on Operations.
- Sample routines: toddler per the director's list (diapers 9:00, 11:00, 13:00 in three sets, lunch clean-up, nap preparation, nap clean-up, snack clean-up); infant and preschool written as plausible samples, unconfirmed.

## Acceptance
Rotation fairness over a month; call-outs and breaks handled; shortage flags; a teacher can tick only her own tasks; overdue timing; summary content; Playwright and accessibility checks.
