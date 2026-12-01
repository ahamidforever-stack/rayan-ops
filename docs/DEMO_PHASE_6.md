# Demo: Phase 6, classroom routines and daily tasks

`make dev` (fake data), then:

1. Sign in as the demo director, open **Room tasks**, press **Edit routines**: sample routines for Infant, Toddler and Preschool, each marked "Sample". Change a time, then press **Confirm the whole Toddler routine**.
2. Build and publish a schedule (**Schedule**), then open **Room tasks** again: each task is assigned to the teachers scheduled in that room at that time. The three toddler diaper sets go to three different teachers when three are in the room.
3. Sign in as a teacher who has a shift today: **My day** lists her tasks. Press **Mark done** on one, add a note, and refresh the director's **Room tasks**: it shows who ticked it and when.
4. Call a teacher out (Schedule): unfinished tasks move to someone else.
5. **Operations** shows overdue tasks; change the minutes in **Settings** (`task_overdue_minutes`).
6. The daily summary: approve the `daily_task_summary` template, then run `python -c "from app.db import SessionLocal; from app.models import utcnow; from app.services import classroom; classroom.run_classroom(SessionLocal(), utcnow())"` after 6:30 pm local; the email appears in the test list.
7. Tests: `make test` (`tests/test_classroom.py`, `tests/test_seed.py`), `PW_CHANNEL=chrome npx playwright test`.
