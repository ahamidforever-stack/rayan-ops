# Phase 6 plan: classroom routine and daily task assignment

Requested by the director. Decisions confirmed with Hady on 2026-12-01:
rotate fairly; record who and when; director sees missed tasks live; optional note; daily summary email to the director (held until the template is approved); all three rooms at launch; same routine every weekday.

## What the director gets
- A **routine** for each room: a list of timed tasks (for example toddler: diaper change 9:00 morning, 11:00 lunch, 13:00 after nap; lunch clean-up; nap-time preparation; nap-time clean-up; snack clean-up).
- Each task says how many **parts** it has (diapers: three sets, so three teachers each take one set).
- Every day the system **assigns each task** to the teachers who are scheduled in that room at that time, rotating so the work is shared evenly from day to day.
- The teacher sees **My day** on her own account: her tasks in time order, with a tick box for each. Ticking records who and when. She can add a short note.
- The director sees a **Room tasks** board: done, due soon, overdue, who, and when. Overdue tasks show live on the dashboard. A **daily summary email** lists done and missed tasks.

## Rules
1. Assignment uses the published schedule (room, start, end, break). A teacher is eligible for a task only if she is in the room and not on break at the task time.
2. Rotation: for each task, give the part to the eligible teacher who has done that task least in the last N days (N is a setting); ties are broken by a rotating order. Director can reassign any task by hand; manual changes are kept.
3. If fewer teachers are present than the task has parts, the task is flagged "not enough staff", not silently dropped. If nobody is present, it is flagged for the director.
4. If a teacher calls out or a shift changes after tasks were assigned, unticked tasks are reassigned automatically; ticked tasks stay as recorded.
5. Mixed-age room combining is respected: when rooms are combined, the combined room uses the merged routine of the room the children are in (shown to the director for confirmation).
6. Roles that get tasks: lead teacher, assistant teacher, floater, substitute. Director, office and cook do not (a setting).
7. A task is overdue after `task_overdue_minutes` past its time (setting). Business numbers (overdue minutes, rotation window, summary time) live in the settings table.

## Data (new tables, migration 0010)
- `routine_tasks`: room, name, time of day, parts, active, sort order, optional note.
- `task_assignments`: date, task, part number, user, status (assigned / done / flagged), done_at, note, assigned_by (system or manager), shift reference.

## Screens
- Teacher: **My day** (tick tasks, add note).
- Director and office: **Room tasks** (board by room and day, reassign, edit routines in a simple editor).
- Dashboard card: overdue and unstaffed tasks.

## Messages
- `daily_task_summary` (director and office, English). Starts unapproved. Held until approved; sent after the day ends.

## Seed data (fake, editable)
Toddler routine from the director's example. Infant and preschool routines are **drafts** marked "needs director confirmation" because we do not have the director's lists.

## Tests
Rotation fairness over a month; break and call-out handling; shortage flags; permissions (teacher can tick only her own tasks); overdue timing; summary content; Playwright smoke for My day and the board; accessibility scan; docs regenerated (`make docs`).

## Not in scope
Photos, per-child records (diaper logs by child), parent visibility, different routines by weekday or season.

## Open questions for the director
1. The infant and preschool task lists and times.
2. How many diaper sets in each room (toddler: three?).
3. Should a floater or substitute receive tasks, or only room teachers?
4. What is "late" for each task (a default of 30 minutes is proposed)?
5. When the summary email should go (proposed: 6:30 pm).

Stop for approval at the end of the phase.
