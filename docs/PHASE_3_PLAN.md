# Phase 3: Scheduling

**Scope (from BUILD_PROMPT):** children with fixed schedules, room transitions, required teachers per 30-minute block, automatic schedule builder, gaps with suggested cover, hand editing with live warnings, approve and publish with emails and calendar files, confirmation, shift swaps, call-out list, labor cost, daily sign-in sheet with printable PDF.

**Built:**
1. Children list and weekly slots, room move planner, headcount vs capacity.
2. Requirement engine: ratios (1:4, 1:7, mixed 1:4 transition, 1:10), combined rooms, closed days.
3. Solver (CP-SAT) plus an independent checker that runs on every edit.
4. Weekly schedules: build, edit, lock, publish (with .ics), confirm.
5. Swaps (colleague, then manager), call-outs ranked by hours, labor cost, sign-in sheet and PDF.
6. Migration 0004 (checked up and down on PostgreSQL and SQLite).

**Out of scope until later:** forecast and alerts (Phase 4), texting, hardening and extras (Phase 5).

**Acceptance check:** see `docs/DEMO_PHASE_3.md`. Automated: `backend/tests/test_scheduling.py`.
