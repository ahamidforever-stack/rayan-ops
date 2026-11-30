# Phase 5 plan: hardening, runbook, text-message module, approved extras

Scope from BUILD_PROMPT.md plus the director's go-ahead for the "Next" items.

## Core
1. Security review: automated route-access test (every route needs a login unless it is on a short public list), security headers, production start-up guard (no default secret or password), API docs off in production, sessions end when the password changes. Written findings in `docs/SECURITY_REVIEW.md`.
2. Backups and restore test: `python -m app.backup create|restore|verify|prune` for PostgreSQL and SQLite, uploads included, checksums, retention from settings; automated restore test; PostgreSQL restore drill run once by hand.
3. Load test for 25 staff and 100 leads (`python -m app.loadtest`): timings for the busiest screens and the solver, with a budget checked by a test.
4. Accessibility pass: labelled controls, landmarks, keyboard use, contrast, automated axe check in Playwright.
5. `docs/RUNBOOK.md`: deploy, environment variables, backups, restore, worker, email go-live checklist, upgrades, who to call.
6. Text-message module behind `SMS_ENABLED=false`: recorded opt-in, STOP/START/HELP handling, quiet hours, test mode, provider interface. Not switched on.

## Approved extras (all off or held for the director by default)
7. Automatic waitlist offers (held for the director to release).
8. Live ratio check on the dashboard.
9. CCA tracking board and report.
10. Substitute call-out board.
11. Google Calendar two-way link (separate "Rayan Ops" calendar), behind a switch, tested against a fake calendar.

Each item adds tests; stop at the end for approval.
