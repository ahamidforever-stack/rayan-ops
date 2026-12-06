# Module prompt 0: Foundation (access, audit, settings, rooms, messaging engine)

> Reusable Claude Code prompt for this module. Paste it into a fresh Claude Code session opened in the repository root. It is self-contained: the module's purpose, scope, rules, acceptance tests and stop point. Background reading it names is in the repository.

## Before you start
1. Read `CLAUDE.md`, `BUILD_PROMPT.md` and `docs/BUILD_PROMPT_ADDENDUM.md` (later decisions win), then `docs/BUSINESS_SCOPE_AND_PROCESS.md` section 5.1 and 5.2 for the business cycle of this module and `docs/ASSUMPTIONS.md` for every earlier decision.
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
A safe base for every other module: sign-in, roles, audit, settings, rooms and closed days, and the notification engine.

## Build
- Repo layout `backend/`, `frontend/`, `docs/`, `docker-compose.yml`, `.env.example`, `Makefile`, CI (lint, types, tests).
- Backend FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 (SQLite in tests), Pydantic v2. Frontend React + TypeScript (Vite), mobile-first. Store UTC, show `America/Chicago`.
- Auth: email and password (argon2), required authenticator-app two-step code for admin, director and office assistant, secure cookies, CSRF, login rate limit. First director and office accounts come from environment variables with a temporary password changed at first sign-in. Changing a password signs the person out everywhere.
- Roles: admin, director, office_assistant, teacher (lead, assistant, floater), substitute, cook, with the permission table in `BUILD_PROMPT.md` section 2. Audit log (who, when, record, before, after).
- `settings` table with a Settings screen: director confirms or edits; system-level settings admin only; office read-only. Flag `needs_director_confirmation`.
- Rooms (Infant 16 at 1:4, Toddler 24 at 1:7 or 1:4 mixed, Preschool 18 at 1:10, total 58 validated), closed days, room combinations.
- Notification engine: templates per language with versions and director approval (any edit resets approval), queue, idempotency keys, providers (console, Postmark, SES interface), test mode, quiet hours (queue to next weekday 08:00; urgent staffing may bypass weekend), held templates for director release, unsubscribe, dry-run preview, retries with backoff.
- Seed: rooms, ratios, statuses, six paperwork items, training types, demo templates, demo users (refused in production).

## Acceptance
Log in as each role and see only what the role allows; a template cannot send until approved; test mode redirects every message; quiet hours defer a message to the next weekday; the same event never sends twice.
