# Module prompts

Reusable Claude Code prompts, one per module, in the order the system was built. Each is self-contained and tells the session what to read first, the module's scope and rules, the acceptance tests and where to stop. Use them to rebuild, extend or audit a module.

**Read first for all of them:** `BUILD_PROMPT.md` (original master prompt, phases 0 to 5), `docs/BUILD_PROMPT_ADDENDUM.md` (later requirements and confirmed decisions; wins on conflict), `docs/SPECIFICATIONS.md` (the full original specification, sections 1 to 15), `docs/BUSINESS_SCOPE_AND_PROCESS.md` (the business cycle of every module).

| File | Module | Business guide section |
|---|---|---|
| `00-foundation.md` | Foundation (access, audit, settings, rooms, messaging engine) | 5.1 and 5.2 |
| `01-leads-and-follow-up.md` | Leads, tours, paperwork, follow-up automation, waitlist, rate sheets | 5.3 to 5.7 |
| `02-staff-and-training.md` | Staff roster, availability, requests, training and compliance | 5.10 and 5.11 |
| `03-children-and-scheduling.md` | Children, ratio engine, scheduler, swaps, call-outs, sign-in | 5.8, 5.9, 5.12 |
| `04-forecast-alerts-dashboard.md` | Forecast, alerts, dashboard, digest, reports, operations | 5.13 and 5.14 |
| `05-hardening-and-extras.md` | Hardening and optional extras | 5.18 |
| `06-time-clock-and-payroll.md` | Time clock and payroll hours | 5.15 |
| `07-classroom-routines.md` | Classroom routines and daily tasks | 5.16 |
| `08-finance.md` | Finance (revenue by child, expenses, payroll, net income) | 5.17 |

## How to use one
1. Open Claude Code in the repository root.
2. Paste the contents of the module file (or tell it to read that file and follow it).
3. It plans, writes tests first, builds only that module, runs the checks, then stops for approval.

The prompts describe the module as built, so on the current code they work as an audit or extension brief: Claude checks the code first and extends rather than rebuilds.
