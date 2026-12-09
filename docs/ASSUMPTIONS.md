# Assumptions and items for the director to confirm

All of these are settings (edit under Settings), not code. Settings marked **confirm** carry `needs_director_confirmation` until the director edits them.

| Setting or rule | Value used | Status |
| --- | --- | --- |
| Toddler mixed-age mode | `whole_room_1_4` (whole room at 1:4 when a child aged 14 months to 2 years is present) | confirm against Iowa HHS rules and the director's practice |
| Combined-room ratio | ratio of the youngest child present | confirm |
| Minimum adults on site | 2 at all times | confirmed by director |
| Break length | 30 minutes, unpaid above 20 | length: confirm |
| Quiet hours | no messages before 08:00 or after 18:00 Chicago time, none on weekends | confirm hours |
| Urgent staffing alerts | ignore quiet hours | confirm |
| Sender addresses | admission@ for families, support@ for staff, on rayanacademy.net | confirm which is which |
| Room age bands | Infant 1 to 14 months, Toddler 24 to 35 months, Preschool 36 to 71 months. Children aged 14 to 24 months are the toddler transition group and sit inside the toddler room's 24 places | confirm whether it is a separate room |
| Template wording | English, Spanish and Arabic starters are drafts. Spanish and Arabic need a native-speaker review before approval | director |
| Test mode | ON by default; real email is impossible outside `ENV=production` | by design |
| Worker | simple loop in Phase 0; Celery from Phase 1 | engineering |
| Email provider | Postmark implemented; SES planned for Phase 5 | engineering |
| Unsubscribe | link on every family email, honoured by the engine | by design |
| Reply stops automation | manual "replied" toggle in Phase 1 (no inbound email parsing) | engineering |

## Phase 1 assumptions (please confirm)

- **Worker, not Celery.** Follow-ups are computed from lead state and a clock, and every message has an idempotency key naming its event, so a missed, late or repeated run is harmless. A one-minute loop is enough; Celery can replace `worker.py` later without touching the rules.
- **Thank-you email** goes only to leads created as "new", within a day of creation. A lead entered straight into a later status gets no thank-you.
- **A parent's reply** (the "Parent replied" box) pauses toured follow-up 2, paperwork repeats, CCA check-ins and waitlist check-ins. Changing the status starts a fresh conversation and clears it.
- **Repeats send only the current interval.** If the system was down for two weeks, a family gets one reminder, not a backlog.
- **No-show or cancelled tour** moves the lead back to "new" so it is not forgotten; the no-show email goes out at 08:00 the next morning (Chicago), still subject to the approved-template and quiet-hours rules.
- **Auto-enrollment:** a private-pay lead in pending paperwork becomes active once all six items are done and "paid" is ticked. A CCA lead moves to waiting for CCA when paperwork is done, then to active when "CCA approved" is ticked. Staff can still move statuses by hand, but "active" always requires the paperwork and payment/approval.
- **New lead task:** a call task is created, due the next business day (weekends and closed days skipped).
- **Waitlist room** is guessed from the lead's program, else the child's age; if neither is known the lead is on the waitlist status but needs a room chosen.
- **Booking webhook:** needs `tour_webhook_secret` set by an admin (otherwise it answers 503). Field names can be mapped with `tour_webhook_field_map`. The real booking plugin's payload is unknown, so this must be tested against it.
- **All 13 family templates (English, Spanish, Arabic) and 3 staff templates are starter wording and start unapproved.** Nothing sends until the director approves each one. Spanish and Arabic wording was reviewed and approved by Hady on 2026-11-30 (wording unchanged). The director still approves each template in the app before it can send.
- **Screens:** Leads board, Tasks, Waitlist (reorder, offer a spot), Rate sheets and Reports are all in the app for admin, director and office assistant.

## Phase 2 assumptions (please confirm)

**Needs director confirmation against Iowa HHS rules** (all editable under Training > Training and record types, none fixed in code):
- Which jobs need which training or record. Starting set: CPR, AED, first aid, medication administration and professional development for teachers and the director; mandated reporter, safety, orientation and every record type (background check, abuse registry check, health screening, TB test) for everyone including the cook and office assistant; safe sleep for teachers; licence for the director only.
- Renewal periods. Starting values: CPR, AED, first aid every 24 months; mandated reporter every 36 months. Every other type is set to "does not renew" because the real period is not known; until the director sets one, those items never show "expiring".
- Orientation is due 30 days after the start date.
- Annual professional development: hours are summed over the last 12 months. The required number of hours is blank, so any recorded hours count as current until the director enters the real number.
- Alerts go out at 60, 30 and 7 days before expiry. An item entered late (say, 20 days left) gets only the alert for its current window (30), not all of them.
- A missing item stays quiet for 14 days after the start date, then triggers a daily reminder.

**How I built it:**
- **Who sees what.** Pay is returned only by manager endpoints (admin, director, office assistant) and never by "my profile". Only admin and director can add staff, change pay or edit training types; office assistant can enter training records, upload certificates and approve requests.
- **Roster accounts.** Adding a staff member creates their login with a random temporary password shown once to the director. They must replace it before they can use anything else. There is no emailed invite or reset link yet (Phase 5).
- **Daily reminders** go to the staff member (one email listing their items) and to the director (one summary of everyone), not one email per item per day. Expiry alerts at 60, 30 and 7 days are per item.
- **Only the director gets training alerts**, not the office assistant, as the acceptance test says "staff member and the director only".
- **Staff cannot enter their own training.** They see their status; the office enters records and uploads certificates (PDF, PNG or JPEG, up to 10 MB, checked by file content, not file name).
- **Availability** is a weekly pattern plus date exceptions. Staff request changes; the director or office assistant approves. Managers can also set a pattern directly. The scheduler (Phase 3) will read the approved pattern and exceptions.
- **No per-person exemptions** from a training type yet: change the job mapping or tell me if you need "not applicable for this person".
- **Certificate files** are stored on the server's disk (`UPLOAD_DIR`), so production needs a persistent volume and a backup (Phase 5).
- **Playwright smoke tests** cover the teacher screens only, because director and office logins need a two-step code.

## Phase 3 assumptions (please confirm)

**Needs director confirmation** (all are settings, none fixed in code):
- **Shift patterns** the solver may use (Settings > `shift_templates`): opening 06:30 for 8 paid hours, middle 08:00, closing 09:30, plus half shifts (opening 06:30 for 4 hours, closing 14:00 for 4 hours). These are my guesses; give me your real ones.
- **Breaks:** any shift over 5 paid hours gets an unpaid 30-minute break, placed by the solver between hour 3 and hour 5 of the shift. The break is not counted in paid hours, and the person is not counted toward the ratio during it.
- **Lead teacher rule:** `lead_teacher_coverage` is "daily" (a lead teacher in each room at some point every day). "all_blocks" requires one at every 30 minutes. Which one does Iowa HHS and your own policy mean?
- **Toddler transition (14 to 23 months)** and **when a child moves up** (`on_date` = the day they reach the age; `first_of_month` = the 1st after). You did not answer these, so the defaults are in place.
- **Room combining** is read from the room combination rules in Settings (youngest child's ratio applies to a combined group). None are on by default.
- **Part-time target** is 20 hours; the solver aims for it but never breaks the 40-hour cap.

**How I built it:**
- **What counts for ratios:** only teachers (lead, assistant, floater, substitute) who are assigned to a room. Director, cook and office assistant count as adults for the 2-adult minimum, not for ratios. A teacher with no room is flagged.
- **Presence:** a person counts in a 30-minute block only if their shift covers the whole block and they are not on break. A child counts if their time overlaps the block at all.
- **Staff with no availability pattern on file are treated as available any time** (and the screen shows this). Once a pattern exists, a shift must fit inside it and any time off.
- **Director, cook and office assistant** are scheduled automatically from their approved weekly pattern (longest available stretch each day), not by the solver.
- **Errors vs warnings:** errors are ratio, minimum adults, lead teacher, 40-hour cap, availability, two shifts in a day, and teacher with no room. Warnings are no one on shift in a room with current CPR or first aid, and capacity or max group size. Publishing with errors needs an explicit confirmation.
- **The solver is plain rules and arithmetic** (Google OR-tools CP-SAT), not an AI model. It first minimizes uncovered blocks, then cost. Same input gives the same output (single worker, fixed seed, fixed search budget, checked by a test). If it cannot cover everything it reports the exact day, time, room, how many teachers are needed and who could cover.
- **Locked shifts:** shifts you add or edit by hand are locked, and the solver keeps them and works around them.
- **Published weeks cannot be re-solved or edited.** Changes after publishing go through call-outs and swaps.
- **Call-out ranking:** people who are available, not already working that day, and under the cap, fewest hours this week first. Phone numbers come from the staff profile; texting is a later phase.
- **Swaps:** the requester picks a colleague, the colleague accepts, then the director or office assistant approves (admin cannot). Approval hands the whole shift to the colleague and re-checks availability, same-day conflict and the 40-hour cap at that moment.
- **Labor cost** uses hourly pay times paid hours and is visible only to managers. People with no pay rate are listed, not guessed.
- **Emails:** the schedule email attaches a calendar file (.ics, times in UTC so any calendar app shows the right local time). The four new staff templates start unapproved like the rest. Staff must sign in to confirm shifts.
- **Demo center** (24 made-up children, 9 made-up extra staff) is created by `make seed` in development and is refused in production.
- **Playwright** covers the teacher view only (director and office logins need a two-step code).

## Phase 3 follow-up (added after your answers)

- **Shift patterns are editable** under Scheduling setup (director and admin). Any number of patterns (up to 15), any half-hour start, 1 to 10 paid hours, as long as the shift plus its break fits inside opening hours. The next Build schedule uses them. Changing patterns never touches a week that is already published.
- **Combining rooms** can be set up under Scheduling setup: pick rooms, weekdays and a time window. Mixed ages are allowed; the youngest child present sets the ratio for the combined group and a teacher from any of the combined rooms counts toward it. **Please confirm with Iowa HHS** that this is allowed at the times you choose.
- **Emails held for the director to read and release:** waitlist spot offers, and any family email that quotes the rate sheet (this currently includes the first post-tour follow-up). They wait on the Email review screen; only the director can release or discard. Both rules are settings (`review_each_send_templates`, `review_when_quoting_rates`) and can be switched off.
- **Calendar link (one-way):** each manager can create a private link under My calendar link. It shows tours (parent name only, no child names), tasks with a due date, training that expires within 60 days, rate sheet end dates and the person's own published shifts. Making a new link stops the old one at once; Turn off removes it. Anyone who has the link can read the calendar, so treat it like a password. The link works only with the public web address set in `public_base_url`.
- **Two-way Google link** stays a later item (Phase 5).

## Time clock (added after Phase 3)

**Needs your or your accountant's confirmation** (all settings, none fixed in code):
- **Overtime:** hours over 40 in a Monday to Sunday week are paid at 1.5 times the hourly rate (`overtime_after_hours`, `overtime_multiplier`). Please confirm the workweek definition and the rule with your accountant.
- **Pay period:** bi-weekly, starting on a Monday anchor date (`payroll_period_days` = 14, `payroll_period_anchor` = 2026-01-05). Please set the anchor to your real first pay-period Monday so the periods line up with payday.
- **Rounding:** none by default (exact minutes). `punch_rounding_minutes` can round to the nearest 5, 6 or 15 minutes if your payroll policy requires it.
- **Late grace:** 5 minutes (`late_grace_minutes`). A clock-in with no clock-out after 14 hours is flagged (`open_entry_alert_hours`).

**How it works**
- **Who clocks in:** everyone except people marked salaried. The director is marked salaried (not on the kiosk, not in hours or payroll). The director or admin can change this per person under Time clock.
- **Breaks:** as you asked, a break is clock out then clock in again. Any number of stretches a day; the day's total is the sum. There is no automatic break deduction.
- **Tablet:** `/kiosk` on the front-desk tablet. The director creates a tablet code once (shown once, stored only as a hash). The tablet lists names; the person taps their name and types a 4 to 6 digit PIN. A printed QR badge works with a USB or Bluetooth barcode scanner (the tablet's own camera is not used). 5 wrong PINs lock that person for 5 minutes. A second tap within 20 seconds is ignored.
- **Network lock:** `kiosk_allowed_ips` can limit the tablet to the center's public IP address. It is empty by default (off); set it after the tablet is working. If the app runs behind a proxy, the proxy must pass the real client address.
- **Photo at punch** is not built (privacy and storage questions). The PIN, device code and optional IP lock are the controls for now.
- **Corrections:** only the director and office assistant (not admin) can add, correct or remove a time record. A reason is required, overlaps and future times are refused, and nothing is ever deleted: removed entries are kept and marked removed. Every change is in the audit log.
- **Schedule link:** the Today board compares punches to the published schedule: In, In (late), Not in yet, Done, plus a "missing clock-out" flag.
- **Pay visibility:** hours and pay totals are managers only; staff see their own hours (no pay) under My schedule.
- **Payroll CSV:** one row per person with regular hours, overtime hours, rate and gross pay for the period. It has not been tested against any payroll service's import format. Tell me which service you use and I will match its columns.
- **Records:** time entries are never purged by the system. Keep them as long as your accountant and labor rules require.
- **Demo:** `make seed` creates a demo tablet (code `demo-kiosk-token`) and gives every demo staff member the PIN 123456. This only exists for fake data and is refused in production.
- **Set hours for a day:** the director or office assistant can enter the total hours a person worked on one day when they forgot to punch (a reason is required). It replaces that person's punches for the day with one entry starting at their scheduled start (or opening time), keeps the old punches marked removed, and logs who changed what and why. Future days and more than 16 hours are refused. Entering 0 records the day as not worked.

### Pay periods and the payroll export (Gusto)
- **Pay schedule:** every other Friday. The last payday was Friday 27 Nov 2026, so the app starts fresh on Monday 30 Nov 2026. Periods run Monday to Sunday for 14 days (30 Nov to 13 Dec, then 14 Dec to 27 Dec, and so on). The setting `payroll_period_anchor` holds that first Monday; it is a setting, not code.
- **Pay date:** the Friday inside the period's second week (11 Dec for the first period). The center is closed on weekends, so hours are complete when the Friday closes. Hours should be reviewed and any forgotten punches fixed (Time clock, "Set hours for a day") before submitting to Gusto that Friday. Gusto processes on Monday and staff are paid on Tuesday.
- **Export columns (until we see Gusto's own template):** Employee ID, First name, Last name, Job title, Period start, Period end, Pay date, Regular hours, Overtime hours, Hourly rate, Gross pay. First and last name must match Gusto exactly. Gross pay is an estimate for checking; Gusto does the real payroll, taxes and deductions.
- **Still open:** Gusto's blank import template (Pay, Run payroll, Import payroll data, Download the CSV template). When we have it we match its columns and order exactly. Rounding is exact (no rounding) until decided.

## Phase 4: forecast, alerts, dashboard, reports

All of these are settings (director confirms each: `needs_director_confirmation`).

- **Lead chances:** expected = pending paperwork 80%, waiting for CCA 60%, interested 40%, toured 25% (from BUILD_PROMPT). Optimistic = 100%, 90%, 70%, 50% (my starting guess, please confirm). Other statuses are not counted.
- **Seasonal factors:** the chance of a lead enrolling is scaled by month: May and June 0.85, July to September and December to January 1.1, other months 1.0 (capped at 100%). Applied to leads only, never to children already enrolled. Starting guesses, please confirm.
- **Leads in the forecast:** placed from `start_date_wanted` (today if it is in the past); days from the lead's `schedule_days`, otherwise Monday to Friday; hours 7:30 to 17:30; age from the birth date, otherwise by program (infant 9, transition 18, toddler 30, preschool 48 months). Leads without a start date, or without a birth date or program, are listed and left out, never guessed.
- **Required teachers:** same rule as Phase 3 (ceil(children / ratio), youngest child sets the ratio in combined rooms). Fractions of a child are added before rounding up.
- **Available teachers:** teaching staff (lead, assistant, floater, substitute) with an availability pattern or none (none = available), minus approved time off, and not before their start date. Weekly hours capped at the weekly maximum. Shortfall = any block with more needed than available, or a week where needed hours exceed available hours. Breaks are not added to needed hours.
- **Urgent:** a shortfall starting within `hiring_lead_days` (21: 1 to 2 weeks to recruit plus 1 week onboarding, as in BUILD_PROMPT). The email goes to the director and office assistant once per affected week and repeats weekly while the shortage lasts; urgent emails may go out at weekends (`urgent_bypasses_quiet_hours`). `alert_scenario` (default expected) decides which scenario triggers it. The email template needs the director's approval first.
- **Overstaffing:** scheduled teacher hours (draft or published schedules) more than 15% above need for 2 or more weeks in a row. Only the three allowed suggestions are ever shown. Cost uses each scheduled teacher's own hourly rate.
- **Funnel:** the app keeps current status, not full history, so stages are approximate: Enquiries; Tour booked (a tour or a later status); Toured (attended a tour or a later status); Ready to enroll; Enrolled.
- **Dashboard ratio:** at each room's busiest block of the next open day, children against teachers scheduled in that room. Needs a saved schedule.
- **Not built:** alert acknowledge/snooze, staff departure dates, texting alerts.

## Phase 5: hardening and extras

Director to confirm (all are settings):
- **Backups:** keep daily copies 30 days (`backup_keep_days`) plus the first copy of each month for 12 months (`backup_keep_months`). Encrypt with `BACKUP_PASSPHRASE`; keep that passphrase somewhere other than the server. Copy backups off the server too.
- **Sessions:** changing or resetting a password signs that person out everywhere.
- **Text messages:** built and OFF (needs `SMS_ENABLED=true` and the `sms_enabled` setting). No text without a recorded opt-in; STOP always works; texts follow quiet hours, template approval and test mode. See `docs/SMS.md`. Wording for the opt-in should be checked with counsel before use.
- **Waitlist offers (`waitlist_auto_offers`, default off):** when a room has more open places than offers already outstanding, the next family on that room's list gets a prepared offer. The email always waits for the director in Review. Checked every 5 minutes by the worker.
- **CCA board (`cca_followup_days`, 7):** families marked as needing Child Care Assistance and not yet approved, oldest first; flagged after 7 days.
- **Substitute call-out board:** open called-out shifts from today on, with free staff ranked substitutes first, then fewest hours. It does not contact anyone; you call or text yourself.
- **Live ratio:** children expected now (from the plan for this time block) against teachers clocked in whose shift today is in that room. Floaters with no room on their shift are not counted, so a room can show Short while a floater is covering. No alert email is built for it yet.
- **Google Calendar (two-way, off):** tours are pushed to a separate "Rayan Ops" calendar (parent first name and time only). With `calendar_two_way` on, moving or deleting a tour on that calendar moves or cancels it in the app (audit-logged, no automatic email to the family). Pull runs before push each cycle. The real Google connection (service account JSON in `GOOGLE_SERVICE_ACCOUNT_JSON` plus `google_calendar_id`) has NOT been tried against a live calendar; the logic is tested with an in-memory calendar only. Never contacts Google outside production.
- **Load:** one server process handled 3 simultaneous users well; with 8 the dashboard took about 5 seconds. Run at least 2 workers. A schedule solve for 25 staff takes about 30 seconds.
- **Solver weights (`solver_weights`, found in final QA):** how the scheduler trades things off was hard-coded; it is now a setting with the same values as before (gaps in ratio and two-adult cover cost 10000 each, lead cover 3000, cost per paid half-hour 40 substitute / 8 full-time / 10 part-time, 6 for working outside a home room, 2 per half-hour from a part-timer's target). Director confirms; changing them changes how schedules are chosen.
- **No-show email timing:** "next morning" now follows the `quiet_hours_end` setting (08:00) instead of a fixed 8:00.
- **Settings screen (added in final QA):** earlier phases could only change settings through the API, so the director could not confirm them in the app. A Settings screen now exists (director confirms or edits; system-level settings admin only; office read-only). Template wording can still only be changed through the API, not on screen.

## Phase 6: classroom routines and daily tasks

Confirmed by the director (Hady, 2026-12-01): rotate fairly; record who and when; the director sees missed tasks live; optional note; daily summary email; all three rooms at launch; same routine every weekday; only the room's own teachers get tasks; overdue after 30 minutes; summary at 6:30 pm; three diaper sets in the toddler room.

Starting guesses for the director to confirm or change:
- **Sample routines:** the toddler list uses the director's tasks; the times other than the three diaper changes, the infant list (four diaper groups) and the preschool list were written as a plausible daycare day. All start unconfirmed ("sample"). The real routines are edited on the Room tasks screen.
- **Who gets tasks (`task_eligible_titles`):** lead and assistant teachers. Floaters and substitutes do not, even when scheduled in the room. Needs confirmation.
- **Fair sharing (`task_rotation_days`, 28):** each task part goes to the eligible teacher who has no part of that task yet, then who has done it least in the last 28 days, then whoever has the lightest day so far, then a rotating order. Tasks are counted when assigned, not when done.
- **Fewer teachers than parts:** one teacher covers extra parts and the task is marked "covering more than one part". With nobody in the room at that time, the task is "nobody scheduled" and is counted as needing attention. A room with nobody scheduled all day gets no tasks (it is treated as not in use).
- **Overdue (`task_overdue_minutes`, 30):** minutes after the task time. A task that is past its time but inside the 30 minutes shows as "Due now".
- **Hand-overs:** a manager's choice or a teacher's "take over" is kept when the day refreshes. If a handed-to person is not scheduled in that room then, it is flagged but kept.
- **Call-outs:** tasks not yet done are reassigned the next time the day refreshes (every worker pass, and whenever a screen opens); tasks already done stay as recorded.
- **Daily summary (`task_summary_time`, 18:30):** sent once per open day to the director and office after that time, even though normal quiet hours start at 18:00 (it is treated like an urgent internal message). If `urgent_bypasses_quiet_hours` is turned off it waits for the next weekday morning. Any task not done by then is listed as NOT DONE.
- **Edits:** an edit by the office needs the director's confirmation again; a director edit is confirmed at once. Deleting a task that has history only switches it off.
- **Not built:** combined rooms use each room's own routine; no photos or per-child diaper logs; no parent visibility; routines do not differ by day of week or season; no push or text reminders to teachers; floaters cannot be given tasks automatically.
- **Found and fixed during this phase:** in production, `python -m app.seed` refused to run, so the app could not start from the Docker file. It now seeds reference data and creates the first director and office accounts from `FIRST_DIRECTOR_EMAIL` and `FIRST_OFFICE_EMAIL` (temporary password `SEED_PASSWORD`, changed at first sign-in), and never creates demo users in production. Also fixed: the message catalogue left out the first family email (`lead_thank_you`).

## Phase 7: finance

Confirmed by the president (Hady, 2026-12-05): amounts are entered per child; payroll is estimated from the time clock; director and admin only; the "new income" card is net income (revenue minus all expenses including payroll).

Starting guesses to confirm:
- **Revenue is expected, not cash received.** It is what the children's records say they bring in each week. It does not know about late or missed payments, discounts applied once, or registration fees. Add those later if wanted.
- **Counted by the day.** A weekly amount is spread over 7 calendar days (one seventh a day, weekends and closed days included), so a child who starts on Wednesday counts for part of that week. A child counts from their enrolled-from date to their last day. A child marked not active with no last day on file is left out.
- **Change of amounts = new record with a start date.** The earlier record keeps counting until the new one starts.
- **Payroll estimate:** clocked hours (with the rounding setting) times the hourly rate on the staff profile, overtime at the overtime multiplier above the weekly limit, plus `payroll_employer_cost_pct` (7.65, Social Security and Medicare only; needs your accountant, since unemployment tax and workers' compensation are extra). A week that straddles the period edge counts by its days. It will not match Gusto to the cent (taxes withheld, bonuses, unpaid breaks policy).
- **People not on the clock** (the director) are not in payroll; enter the salary as an overhead in "Salaries not on the time clock".
- **Only up to today.** Future days are never counted, so "this month" is month to date.
- **Repeating expenses:** a monthly expense on the 31st falls on the last day of shorter months; yearly on 29 February falls on 28 February in other years; weekly keeps the same weekday.
- **Safety limits on input:** a weekly amount over $3,000 is refused as a probable typing error.
- **Not built:** invoices, payments received, taxes, accounting or bank links, budgets, per-room profit, exports to a spreadsheet.
- **Found and fixed during this phase:** two earlier tests depended on the real date and failed on a Saturday (they now use a fixed test clock). No product code was affected.


## Phase 8: families, attendance, health, primary caregivers

- **Parent accounts** are made by the office from a guardian record. The office gets a one-time set-password link (valid `portal_invite_days`, dead once used). It is not emailed yet; staff pass it on. Parents do not need two-step sign-in; staff managers still do.
- **A parent sees only their own linked children.** Another family's child answers "not found". A test calls every route as a parent to prove it.
- **Pickup:** only a guardian marked "can pick up" or a listed authorized person. A manager may override with a name and reason. Records are voided, never deleted.
- **Health records:** values are never written to logs, emails or the audit trail (only which fields changed and who viewed). Managers see everything; teachers see a safety view (allergies, diet, "has medication" yes/no); the board shows flags only. A parent edit marks the record "needs review"; parents cannot mark immunizations complete.
- **Primary caregivers:** the system shows infants without a primary caregiver. It is an alert only; the scheduler does not yet force the match.
- **Settings added:** `portal_invite_days`, `parent_checkin_enabled`, `physical_valid_months`, `primary_caregiver_room`.
- **Not built yet:** emailing the invite, parent messages and daily reports (Phase 9), contracts (Phase 10), invoices and Stripe (Phase 11).

## Phase 9: incidents, daily care, CACFP, messages, audits

- **Sample CACFP pattern.** Breakfast: milk, fruit or vegetable, grain. Lunch and supper: milk, fruit or vegetable, grain, protein. Snacks: any two of the four. This is a simplified default. Your state or sponsor decides; change it in Settings (`cacfp_pattern`). Infant meals follow a different pattern and are not checked.
- **Meal counts** default to children checked in for that room that day; the cook may type a number. Records can be entered for today or up to 7 days back; older ones need the director.
- **Incident rules.** A report can be dated up to 14 days back. Parents are told within `incident_notify_minutes` (default 60) or the report is flagged. Closing needs the parent notice recorded. Text may not name other children (a reminder, not enforced).
- **Who sees messages.** Any floor staff member can read and answer any child's thread (not limited to their room). The cook cannot.
- **Email wording.** Notices say something new is waiting; they never include report or message text. One new-message email per child per hour. Templates are unapproved until the director approves them; until then the portal still shows everything.
- **Locked days.** Once a day is sent to the family its entries cannot change; add a message instead.
- **Sample checklists** (playground, classroom walk, fire drill and emergency, kitchen) are examples for the director to edit.
- **Not checked by the system:** fire-drill timing, temperatures, state licensing report formats.
- **Photos.** Permission is per child and starts **off**. Either the office or the parent can change it; turning it off stops new photos but does not remove photos already sent (the director can remove those). One child per photo: do not photograph or caption other children. Photos are stored in the database (included in backups), re-encoded to JPEG at most 1600 pixels on the long side, and are only reachable by signed-in staff or the child's own parents, never by a public link. Emails never include photos. Videos are not supported.
- **Room-wide entries** go only to children who are checked in; the same text and time are used for each.

## Phase 10: enrollment agreements and e-signature

- **Not legal advice.** The sample wording is a plain starting point. Have your attorney review the agreement wording and the electronic-signature notice before real use. Iowa child care licensing and your CCA agreement may require specific clauses.
- **What counts as a signature here:** the person agrees to electronic records, types their full name, ticks the agreement box, and re-enters their password. We record the time, network address and browser. This is the usual approach under the U.S. ESIGN and UETA laws; it is not a certified third-party signature service.
- **Network address.** If the system sits behind a proxy the address recorded may be the proxy's; set up forwarding headers at go-live if you want the real address.
- **Tuition in the text** is copied from Finance on the day the draft is made. Later rate changes do not change a signed agreement; make a new one.
- **One open agreement per child** (draft, sent or waiting for the center). Renewals come after the earlier one is complete or cancelled.
- **Who signs for the center:** director or admin, using their own login. The office can draft and send but cannot sign.
- **Spanish and Arabic wording** can be written and signed on screen; the PDF copy supports Latin letters only for now.
- **Parents without a portal login** cannot be chosen as signers; create their login in Families first.
- **Email wording** for "agreement ready" starts unapproved like the others.

## Phase 11: billing and payments
- **Test mode only.** Real Stripe test keys are needed to try the real hosted pages. Nothing here has contacted Stripe from the build environment, so the Stripe code is tested against a practice provider and signed sample events only. A real test-mode run is the first thing to do after approval.
- **Billing is for director and admin**, not the office assistant, matching Finance.
- **Weekly and monthly billing both supported**, chosen per child (default from `invoice_frequency`, weekly out of the box). Weekly runs Monday to Sunday, monthly the 1st to month end, due on the first day. Part periods are prorated by scheduled days from the child's enrollment dates.
- **Legal name** in agreements is set to "Rayan Academy". CACFP meal settings are left at their defaults until the sponsor confirms them.
- **Billed to the primary parent** (the first linked parent marked primary). Other parents see nothing unless they are the one billed.
- **State portion** is tracked as expected from the state and recorded by the office when the state pays. Parents are never asked for it.
- **Auto-pay** charges the full family balance on the due date (after notice days) at the set hour, one try a day, up to three tries, then leaves it for the office.
- **Bank (ACH) payments** can be slow; a bank charge stays "processing" until Stripe confirms. Return and dispute handling is manual in Stripe's dashboard for now.
- **Card fees** are paid by the center (not passed on). Late fees and payment plans are not built.
- **The permission wording** for auto-pay is a plain-language draft; have an attorney review it with the enrollment agreement.
