# Module prompt 8: Finance (revenue by child, expenses, payroll, net income)

> Reusable Claude Code prompt for this module. Paste it into a fresh Claude Code session opened in the repository root. It is self-contained: the module's purpose, scope, rules, acceptance tests and stop point. Background reading it names is in the repository.

## Before you start
1. Read `CLAUDE.md`, `BUILD_PROMPT.md` and `docs/BUILD_PROMPT_ADDENDUM.md` (later decisions win), then `docs/BUSINESS_SCOPE_AND_PROCESS.md` section 5.17 for the business cycle of this module and `docs/ASSUMPTIONS.md` for every earlier decision.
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
Show what the center earns and spends, weekly and over any period. Director and admin only.

## Build
- `child_billing` (child, start date, payer cca or private, state weekly amount, parent weekly amount, note, voided): CCA child = state amount plus co-pay; private = weekly tuition. A rate change is a new record with a start date. Validate: private has no state amount, CCA needs a state amount, amounts between $0 and $3,000 a week.
- `expenses` (name, category from the `expense_categories` setting, amount, recurrence none, weekly, monthly, yearly, start and optional end date, note, voided). Monthly on the 31st lands on the month's last day; yearly 29 February lands on 28 February; weekly keeps the weekday.
- Payroll is computed, not stored: clocked hours times rate, overtime per the time clock rules, plus `payroll_employer_cost_pct` (7.65, needs confirmation). People who do not clock in are entered as an expense in "Salaries not on the time clock".
- Revenue spreads a weekly amount one seventh per calendar day from the child's enrolled-from date to last day; figures run only up to today; periods: this week, last week, this month, last month, last 6 months, this year, custom. Buckets by week (months for long periods), each part rounded to cents so totals add up. Net income = revenue minus payroll minus overheads. Warnings for children with no amounts, people with no rate, no overheads, periods partly in the future.
- Endpoints under `/api/finance/*` for director and admin only (the office and teachers get 403, and the office-visible dashboard endpoint carries no money). Dashboard cards: total revenue (state CCA, co-pays, private), total expenses (payroll, overheads), net income, weekly run rate, with a period picker; Finance screen with series table, payroll by person, revenue by child (set amounts, history, remove) and expenses (add, edit, remove).

## Acceptance
Partial weeks, rate changes, children leaving, month-end and leap-day repeats, overtime and employer cost, missing rates, totals that add up, every role's permission, audit entries, Playwright and accessibility checks.
