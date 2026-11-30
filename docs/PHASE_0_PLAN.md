# Phase 0 plan: Foundation

- [x] Repo layout, docker-compose, Makefile, CI, `.env.example`
- [x] Auth: argon2 passwords, required TOTP for admin, director and office assistant, signed session cookie, CSRF double-submit token, login lock after 5 failures in 15 minutes
- [x] Roles and a permission test matrix
- [x] Audit log (user, time, entity, before, after; passwords and TOTP secrets never stored)
- [x] Settings table with defaults for every business number (system vs operations scope)
- [x] Rooms (58 capacity check), closed days, room combinations
- [x] Notification engine: templates with director approval and versions, queue, providers, test mode, quiet hours, idempotency, unsubscribe, SMS switch, retry with backoff, rate limit, dry run, message log
- [x] Alembic migration verified on PostgreSQL 16 (upgrade, downgrade, upgrade) and SQLite
- [x] Small web shell: sign-in with two-step setup, rooms, template approval
- [ ] Not in this phase: Celery (Phase 1), Playwright smoke tests (Phase 1, once there are real screens), SES provider (Phase 5)
