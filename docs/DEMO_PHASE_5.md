# Demo: Phase 5

`make dev`, then sign in as the demo director (fake data).

1. **Operations tab:** ratios right now, substitute call-outs, CCA board, waitlist offers button, text-message status (OFF).
2. **Security:** `make test` runs `test_security.py`: every route needs a login except a short public list; staff cannot reach manager routes.
3. **Backups:** `make backup`, then `python -m app.backup verify <file>`; restore with `python -m app.backup restore <file> --yes-overwrite` into a scratch database. See `docs/RUNBOOK.md`.
4. **Load test:** `make loadtest`.
5. **Accessibility:** `npx playwright test e2e/a11y.spec.ts` (every screen scanned).
6. **Text messages:** `docs/SMS.md`; try it only in test mode with staff phones.
7. **Calendar:** needs a Google service account; not testable here. See the Phase 5 notes in `docs/ASSUMPTIONS.md`.
