# Algorithms and rules (technical)

Code references are to `backend/app/services/`. Every number below is a setting (see `docs/reference/SETTINGS.md`).

## 1. Which room a child is in (`requirements.placement`)
Inputs: birth date, the date, optional `room_override_id`, settings `toddler_transition_start_months` (14), `toddler_transition_end_months` (23), `room_move_rule` (`first_of_month`: a child moves on the 1st after reaching the age).
1. Not active, before `enrolled_from` or after `enrolled_until`: no room that day.
2. Room override wins.
3. Age in months below transition start: Infant. Below the Preschool room's minimum age: Toddler, marked "transition" when younger than transition end. Within the Preschool age range: Preschool. Older: no room (school age).

## 2. Teachers required (`requirements.day_needs`)
For each open day, each 30-minute block (setting `block_minutes`, between `open_time` and `close_time`) and each room group (a room alone, or rooms combined by an allowed combination):
- A child is present in a block if any part of one of their weekly slots overlaps the block.
- Required teachers = `ceil(children / ratio)`. In a combined group the **youngest child present sets the ratio** (smallest children-per-teacher). In the Toddler room with `toddler_mixed_mode = split_group` (default `whole_room_1_4`: the whole group uses the youngest child's ratio), transition children use the mixed ratio and the others the room ratio, each rounded up separately.
- Rooms with no children need zero. A separate rule requires `min_adults_on_site` adults of any kind in the building in every open block (director, office assistant and cook count there, not toward ratios).
- Lead teacher rule (`lead_teacher_coverage`): `daily` = one lead teacher in each occupied room each day; `all_blocks` = in every block.

## 3. Schedule solver (`scheduling.solve`)
OR-tools CP-SAT. Fixed (manual or locked) shifts stay; pattern and solver shifts are rebuilt.
- **Variables:** one yes/no per (staff member, day, shift pattern, room). Patterns are named shift templates (setup screen) with a paid-hours value and optional break.
- **Hard rules:** staff only when available (weekly availability, exceptions, approved time off) and not before their start date; one shift per person per day; weekly hours at most `max_weekly_hours` or the person's own cap.
- **Soft rules (gaps):** each uncovered teacher requirement per block, each missing lead teacher, and each block short of `min_adults_on_site` is a gap variable with a large weight.
- **Pass 1** minimises total weighted gaps (time budget half of `solver_deterministic_seconds`). **Pass 2** fixes that gap count as a ceiling and minimises cost: paid half-hours weighted by staff type, a penalty for working outside the home room, and distance from a part-timer's target hours (`part_time_target_hours`).
- All weights are in `solver_weights`. Deterministic: one worker thread, fixed seed, deterministic time limit, so the same inputs give the same schedule.
- Output: shifts plus a list of issues (any remaining gap, hours problems). Publishing emails staff once per publish.
- Call-out: `candidates()` ranks free staff by fewest hours this week who are available for all blocks of the shift and under their cap.

## 4. Forecast (`forecast.build`)
12 weeks (`forecast_horizon_weeks`), three scenarios:
| Scenario | Enrolled children | Leads |
|---|---|---|
| confirmed | counted fully | none |
| expected | counted fully | each lead counts as a fraction of a child = `forecast_lead_weights_expected[status]` x seasonal factor |
| optimistic | counted fully | `forecast_lead_weights_optimistic[status]` x seasonal factor |
- A lead is placed from `start_date_wanted` (today if in the past), on its `schedule_days` (else Monday to Friday), `forecast_lead_hours`; age from birth date, else from program via `forecast_program_age_months`. Leads without a start date, or without a birth date and program, are listed as left out, never guessed.
- Seasonal factor (`forecast_seasonal_factors`, by month) scales **lead weights only**.
- Per room group and block, fractional children are summed, then `ceil(round(n / ratio, 6))` gives teachers required. Weekly needed hours = sum over blocks.
- Available hours per week: teaching staff (lead, assistant, floater, substitute), minus availability gaps and approved time off, capped at weekly maximum.
- **Shortfall:** any block needing more teachers than available, or a week where needed hours exceed available hours. Consecutive weeks form one episode.
- **Urgent:** an episode starting within `hiring_lead_days` (21). `run_alerts` (every `forecast_alert_minutes`) emails director and office once per scenario and week (`staffing_shortfall_urgent`, key `shortfall-{scenario}-{week}`); urgent mail may bypass weekend quiet hours. Which scenario triggers is `alert_scenario` (expected).
- **Overstaffing:** scheduled teacher hours more than `overstaff_threshold_pct` (15) above need for at least `overstaff_min_weeks` (2) weeks. Only three suggestions are ever produced: shorter shifts, move a teacher, offer unpaid time off.

## 5. Messages (`notifications.prepare`, `enqueue`, `process_queue`)
1. Template must exist for the language (falls back to English) and have an **approved** current version, else `needs_approval` error.
2. Unsubscribed or history-only recipients are skipped. A reply from a family stops its automation.
3. Test mode (`test_mode`, default on): every message goes only to `test_mode_recipients` (texts: `test_mode_sms_recipients`), subject marked; the real recipient is stored in `intended_recipient`.
4. Held templates (`review_each_send_templates`, and any that insert a rate sheet when `review_when_quoting_rates`) get status `needs_review` until the director releases them.
5. Quiet hours (`quiet_hours_start/end`, weekdays only): `send_after` is moved to the next allowed time. Urgent staffing mail may skip this (`urgent_bypasses_quiet_hours`).
6. `enqueue` is idempotent by `idempotency_key`. `process_queue` sends due `queued` messages oldest first up to `max_messages_per_run`, retries with backoff up to `MAX_ATTEMPTS`, never sends a text without an SMS provider and a still-valid opt-in.

## 6. Time clock and pay (`timeclock`)
- Entries are clock-in/clock-out pairs. A break is a clock-out then clock-in. Entries are never deleted; corrections void and replace, always with a reason, and are audited.
- Pay period = 14 days from Monday `payroll_period_anchor`. Overtime = hours over `overtime_after_hours` (40) in a Monday-to-Sunday week at `overtime_multiplier` (1.5). Hours are exact (no rounding).
- Kiosk punches need a device token and the staff member's PIN; optional IP allow-list `kiosk_allowed_ips`.

## 7. Leads and follow-up (`leads`, `followups`)
Status transitions are rule-checked (a privately paying family skips `waiting_for_cca`). `run_followups` is state-driven and idempotent: for each lead it computes which emails should exist given the current status, tours and dates, and enqueues them with stable keys, so repeated runs create nothing new. The full table is in `BUILD_PROMPT.md` section 4 and the code locations per template are in `docs/reference/MESSAGES.md`.

## Classroom task assignment (Phase 6)

Code: `backend/app/services/classroom.py`. Inputs: the routine tasks (`routine_tasks`), published shifts, and the last `task_rotation_days` of assignments.

For each open day with a published schedule and each active task in a room where someone is scheduled that day:
1. **Eligible people:** staff holding a scheduled (not called-out) shift in that room whose time range includes the task time and whose break does not, and whose job title is in `task_eligible_titles`.
2. **Keep what is already right:** finished parts stay; hand-set parts (manager or teacher take-over) stay; automatic parts stay while their person is still eligible. Everything else is (re)assigned.
3. **Choose for each open part** the eligible person with the smallest tuple (parts of this task already held today, times given this task in the look-back window, tasks held so far today, rotating position `(index - day ordinal) mod n`). Counters update after each choice, so three diaper sets go to three people when three are present.
4. **Shortage:** with fewer people than parts, extra parts go to the same people and are flagged `doubled_up`; with nobody eligible the part has no person and is flagged `no_teacher`.
5. Rows for removed or switched-off tasks and for parts above the task's new part count are deleted if not done.

The run is idempotent, so it is repeated by the worker each pass and whenever a task screen loads. Status of a part: `done`, `unstaffed`, `upcoming` (before its time), `due` (after its time, inside `task_overdue_minutes`), `overdue`.

## Finance (Phase 7, `finance.summary`)
1. **Period and cut-off.** A preset or custom range is resolved, then cut off at today; nothing in the future is counted.
2. **Revenue.** Each child's billing records become segments (record start to the next record's start, limited to the child's enrolled-from and last day). Revenue in a range = sum over segments of weekly amount x overlapping days / 7, kept separately for state CCA, co-pays and private tuition.
3. **Overheads.** Each expense expands to its dates in the range (one-off, weekly every 7 days, monthly or yearly on the same day, clamped to the month's last day); amounts are grouped by category.
4. **Payroll.** One pass of the time-clock hours over whole Monday-to-Sunday weeks gives each person's hours per week; wages = regular hours x rate + overtime hours x rate x multiplier; employer cost = wages x percentage. A week partly inside the range counts by its days.
5. **Buckets.** The range is split into weeks (months when longer than about four months); each bucket is rounded to cents component by component, and every total is the sum of those rounded parts, so the table always adds up to the cards. Net income = revenue - (payroll + overheads).

