# Rayan Academy Operations Platform

Leads and follow-up, staff scheduling, time clock and payroll hours, training tracking, staffing forecast, dashboard and reports for Rayan Academy (nonprofit licensed child care center, Coralville, Iowa).

**Status:** all planned phases (0 to 11) and the time clock are built, tested and approved by the president: leads, scheduling, time clock and payroll hours, training, forecast, finance, parent portal with check-in, health records, incidents, daily care and CACFP meals, safety audits, enrollment agreements with e-sign, and invoices, payments and auto-pay (Stripe hosted pages, test mode only). Not yet deployed, and Stripe has not yet been run against a real test account. See `docs/STATUS_AND_REMAINING_WORK.md` for what is proven and what is left. Start with `docs/HANDOVER.md`.

- Scope, rules and phases (source of truth): `BUILD_PROMPT.md`
- Working rules for contributors: `CLAUDE.md`
- Developer handover: `docs/HANDOVER.md`
- Deploying and running it: `docs/RUNBOOK.md`
- Decisions and assumptions awaiting the director: `docs/ASSUMPTIONS.md`

## Quick start
```
cp .env.example .env
make dev            # API :8000, worker, PostgreSQL, frontend dev server :5173 (demo data, fake)
make test           # backend tests with coverage (needs no database server: uses SQLite)
make lint           # ruff + mypy
make e2e            # Playwright browser tests (first: cd frontend && npm ci && npx playwright install chromium)
make migrate        # alembic upgrade head
make seed           # starting data (rooms, templates, settings, first accounts)
make backup         # encrypted backup, see docs/RUNBOOK.md
make loadtest       # 25 staff and 100 leads timing check
make docs           # regenerate docs/reference from the code
```

No real children, parents or staff data belongs in this repository. Demo data is fake. Outgoing email is in test mode by default and text messages are off.

## Documents
| Topic | File |
|---|---|
| **Business scope and process guide (for developers)** | `docs/BUSINESS_SCOPE_AND_PROCESS.md` |
| **Original specification** | `docs/SPECIFICATIONS.md` |
| **Prompts for every module** | `docs/prompts/` |
| **User guide for the director and office** | `docs/USER_GUIDE_DIRECTOR.md` |
| Architecture and algorithms | `docs/ARCHITECTURE.md`, `docs/ALGORITHMS.md` |
| Data model, API, settings, messages (generated) | `docs/reference/` |
| Phase plans and demo scripts | `docs/PHASE_*_PLAN.md`, `docs/DEMO_*.md` |
| Assumptions to confirm | `docs/ASSUMPTIONS.md` |
| Email setup and go-live | `docs/EMAIL_SETUP.md` |
| Text messages (off) | `docs/SMS.md` |
| Security review | `docs/SECURITY_REVIEW.md` |
| Accessibility | `docs/ACCESSIBILITY.md` |
| Operations runbook | `docs/RUNBOOK.md` |
