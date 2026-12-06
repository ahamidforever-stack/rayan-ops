# Module prompt 3: Children, ratio engine, scheduler, swaps, call-outs, sign-in

> Reusable Claude Code prompt for this module. Paste it into a fresh Claude Code session opened in the repository root. It is self-contained: the module's purpose, scope, rules, acceptance tests and stop point. Background reading it names is in the repository.

## Before you start
1. Read `CLAUDE.md`, `BUILD_PROMPT.md` and `docs/BUILD_PROMPT_ADDENDUM.md` (later decisions win), then `docs/BUSINESS_SCOPE_AND_PROCESS.md` section 5.8, 5.9, 5.12 for the business cycle of this module and `docs/ASSUMPTIONS.md` for every earlier decision.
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
Know who is in which room when, compute teachers needed per 30-minute block, and build a publishable weekly schedule.

## Build
- Children with fixed weekly slots, enrolled-from and last day, room override. Room by age: infant under 14 months, 14 to 23 months toddler room flagged transition, toddler, preschool; move rule `first_of_month`. Room-move planner (director confirms each move).
- Requirement engine: per day and block, children present (any overlap), required = ceil(children / ratio), youngest child sets the ratio in combined rooms, toddler `whole_room_1_4` or `split_group`; separate rule of at least 2 adults on site; lead teacher daily or all blocks; only teaching staff count toward ratios.
- Scheduler with Google OR-Tools CP-SAT, deterministic (one thread, fixed seed, deterministic time limit), no AI. Hard: availability, one shift per day, 40-hour cap, start dates. Gaps weighted: uncovered need, missing lead, below minimum adults. Pass 1 minimise gaps, pass 2 minimise cost (weights in `solver_weights`). Unpaid 30-minute break for shifts over 5 paid hours, placed between hour 3 and 5, covered by others. Locked and manual shifts kept. Director, cook and office scheduled from their pattern.
- Editable shift patterns and room combinations (setup screen). Drag-and-edit grid with live errors (ratio, minimum adults, lead, hour cap, availability, double shift, no room) and warnings (no current CPR or first aid in a room, capacity).
- Publish: confirmation needed if errors remain; each staff member emailed once with an .ics; published weeks cannot be re-solved.
- Call-outs ranked by availability and fewest hours (substitutes first on the Operations board); shift swaps (colleague accepts, then director or office approves, re-checking rules at that moment); labor cost view for managers; daily sign-in sheet PDF; staff confirm shifts.

## Acceptance
For the seeded demo center the solver meets ratios, 2-adult minimum, 40-hour cap, breaks and a lead teacher per room, or reports the exact gap; same input gives same output; an expired-CPR-only room is warned.
