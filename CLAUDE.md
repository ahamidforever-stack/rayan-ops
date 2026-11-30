# Rayan Academy Operations Platform

Read BUILD_PROMPT.md first; it is the source of truth for scope, rules and phases.

- Build one phase at a time and stop for approval at the end of each.
- Business numbers (ratios, hours, thresholds, weights, quiet hours) live in the settings table, never in code.
- Test mode for outgoing messages is ON by default. Never send real email or text from dev or CI.
- No real children, parents or staff data in the repo. Seed data is fake.
- Commands: `make dev`, `make test`, `make migrate`, `make seed`.
- Python: ruff and mypy clean, pytest. Frontend: TypeScript strict, Playwright smoke tests.
