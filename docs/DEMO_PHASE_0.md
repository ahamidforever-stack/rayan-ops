# Phase 0 demo (about 10 minutes)

Start: `cp .env.example .env`, `make dev` (or run `alembic upgrade head`, `python -m app.seed`, `uvicorn app.main:app` in `backend/` and `npm run dev` in `frontend/`). Open http://localhost:5173.
Demo users (password is `SEED_PASSWORD`, default `ChangeMe!2026`): `admin@`, `director@`, `office@`, `teacher@`, `cook@demo.example`.

1. **Roles.** Sign in as `teacher@demo.example`: you see only Rooms (58 of 58 licensed). Sign out.
2. **Two-step sign-in.** Sign in as `director@demo.example`: the app shows a key to add to an authenticator app. Confirm with the 6-digit code. Next sign-in asks for the code.
3. **Approval.** As the director, the Message templates table shows three "Lead thank you" templates (English, Spanish, Arabic) as "Needs approval". Approve English. Sign in as the office assistant: the Approve button is not there.
4. **Nothing sends unapproved.** In the API docs (`/docs`), try the dry run on the Spanish template: it answers 409 "not approved".
5. **Test mode.** The admin sets `test_mode_recipients` to an internal address. Dry run on the English template shows the message going to that address only, with the real recipient in the subject.
6. **Quiet hours.** Dry run with a Saturday date: `send_after` is Monday 8:00 Chicago time. Urgent dry run sends at once.
7. **Audit.** As the director, change a room's capacity, then open `/api/audit`: the before and after are recorded.

Automated proof of every step: `make test` (50 tests, 85% coverage).
