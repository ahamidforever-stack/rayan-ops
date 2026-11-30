# Trying Phase 1

1. `make migrate && make seed && make dev`; sign in as `director@demo.example` (password from `SEED_PASSWORD`, TOTP setup on first login).
2. Approve the templates under Home > Message templates (director only). Leave test mode on and add your own address under Settings > test_mode_recipients to see the emails arrive.
3. Leads tab: add a lead with quick-add; add the same email again to see the duplicate warning.
4. Open the lead: book a tour, mark it attended, tick paperwork items, tick Paid. It moves itself to active.
5. Try a CCA family: tick "CCA family", move to pending paperwork, finish paperwork: it goes to waiting for CCA, then active when you tick "CCA approved".
6. `POST /api/followups/run` (director) or wait a minute for the worker to queue what is due; see results under the messages log.

Run `make test` to see every rule exercised against a fake clock.
