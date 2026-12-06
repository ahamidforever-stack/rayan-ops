# Rayan Academy Operations Platform: Business Scope and Process Guide

**Audience:** the developer taking over the code. **Purpose:** explain the business behind every module, the full cycle of each process (who does what, what the system does by itself, what it decides, what it never does), and the rules that must not be broken. Read this before `docs/HANDOVER.md` (technical map) and `BUILD_PROMPT.md` (the original specification).

**Status of this document:** describes the system as built through Phase 7 (commit on `main`). Where a rule is a guess waiting for the director's confirmation, it says so. Every business number is a row in the `settings` table (see `docs/reference/SETTINGS.md`), never a constant in code.

---

## 0. Document map

| Part | What it covers |
|---|---|
| 1 | The organization and why the system exists |
| 2 | Glossary of business words |
| 3 | People, roles and who approves what |
| 4 | The whole business cycle at a glance |
| 5 | Module by module: purpose, full cycle, rules, emails, data, settings, exceptions |
| 6 | How the modules depend on each other |
| 7 | Worked examples with numbers |
| 8 | What is built, what is only tried against fakes, what is open |
| 9 | Out of scope, and design principles to keep |

---

## 1. The organization and why the system exists

**Who:** Al Rayyan Academy Inc., doing business as Rayan Academy, a nonprofit licensed child care center in Coralville, Iowa. Licensed by Iowa Health and Human Services (HHS). Hours: Monday to Friday, 6:30 am to 6:00 pm (Chicago time), closed on holidays and staff days that are entered one by one.

**Rooms (confirmed by the director):**

| Room | Places | Ages | Children per teacher |
|---|---|---|---|
| Infant | 16 | 6 weeks to 14 months | 1:4 |
| Toddler | 24 | 2 years to 2 years 11 months (plus the transition group, below) | 1:7, or 1:4 when children aged 14 months to 2 years are present |
| Preschool | 18 | 3 to 5 years | 1:10 |

Total licensed capacity is 58 (the system validates the sum). Roughly 25 children are enrolled today, with no waitlist, so **filling the center and staffing it correctly are the two business problems.**

**Money model:** families pay either privately (weekly tuition) or through Iowa's **Child Care Assistance (CCA)** program, where the state pays an amount per week and the parent pays a co-pay. Staff are paid every other Friday through **Gusto**.

**Systems around this one:** *Brightwheel* stays the family app and the record for enrolled children and all family paperwork (this system never connects to it). A WordPress appointment form takes tour bookings. Email is sent from `admission@rayanacademy.net` (families) and `support@rayanacademy.net` (staff). Payroll is run in Gusto; this system produces the hours file.

**The four jobs of the system:**
1. Turn enquiries into enrolled families, with timely, consistent follow-up.
2. Know which children are in which room when, and from that work out exactly how many teachers are needed in every 30-minute block; build and publish the staff schedule.
3. Forecast staffing 12 weeks ahead and warn early (hiring takes about 3 weeks).
4. Prove staff training and records are current, run the time clock and payroll hours, and show the money.

**Two principles behind every design choice:**
- **The system proposes, the director decides.** It drafts schedules, prepares offers, suggests room moves. A person approves. Nothing sensitive leaves without the director's approval of the wording, and offers and rate quotes wait for a person to release them.
- **Never surprise a family or a teacher.** Test mode is on until the director turns it off; nothing is ever sent twice; quiet hours are respected.

---

## 2. Glossary

| Word | Meaning |
|---|---|
| **Ratio** | Maximum children per teacher in a room (Infant 4, Toddler 7, Preschool 10). Set by licensing; confirmed by the director. |
| **Block** | A 30-minute slice of the open day. All staffing math is per block. |
| **Required teachers** | `ceil(children present / ratio)` per room per block. |
| **Toddler transition group** | Children 14 to 23 months. They sit inside the toddler room's 24 places and trigger the stricter 1:4 ratio. |
| **Mixed-age / combined rooms** | Rooms may be combined at opening and closing. The **youngest child present sets the ratio**. |
| **Lead teacher** | Each occupied room needs one on shift (daily, decided; `all_blocks` is an option). |
| **Teaching staff** | Lead, assistant, floater, substitute. Only they count toward ratios. Director, cook and office count only toward the 2-adult minimum. |
| **Floater** | Teacher with no fixed room. |
| **Lead (sales)** | A family enquiring about enrolling. Not to be confused with lead teacher. |
| **CCA** | Child Care Assistance, the state subsidy (HHS). |
| **Co-pay** | The parent's share of tuition when the state pays CCA. |
| **Pending paperwork** | Six forms still not completed in Brightwheel. |
| **History only** | An old lead record that must never receive automatic email. |
| **Template** | The wording of one automatic message, versioned, per language; unusable until the director approves it. |
| **Test mode** | All messages go only to an internal list. On by default. |
| **Quiet hours** | No messages at night or on weekends; queued to the next weekday 8:00. |
| **Kiosk** | The front-desk tablet where staff clock in and out. |
| **Pay period** | 14 days, Monday to Sunday, paid on the Friday inside the second week. |
| **Run rate** | What the currently enrolled children bring in per week. |

---

## 3. People, roles and who approves what

Staff only. There is no parent login and no parent-facing screen.

| Role | Sees and does | Cannot |
|---|---|---|
| **admin** (technical setup person) | Everything, including user accounts, system settings, pay, finance | Approve or release swaps; correct time entries |
| **director** | Leads, children, schedules (build, approve, publish), staff, training, pay, time clock, finance, room settings, **approve template wording, release held emails, confirm settings** | Change user accounts and system-level settings |
| **office_assistant** | Leads, tasks, paperwork ticks, send follow-ups, build and publish schedules, children, staff, time clock corrections, pay and labor cost | Approve template wording, edit ratios or system settings, see finance |
| **teacher** (lead, assistant, floater), **substitute** | Own schedule, confirm shifts, request swaps and time off, own training status, own hours (no pay), classroom tasks for own room | Other people's pay, leads, others' schedules, finance |
| **cook** | Own schedule | Everything else |

**Sign-in:** email and password; admin, director and office assistant also need a six-digit authenticator code. Changing a password signs the person out everywhere. Every change to data writes an audit entry (who, when, record, before, after).

**Approval map (who must say yes):**

| Thing | Approver |
|---|---|
| Email template wording (each version, each language) | Director only |
| Held emails (waitlist spot offers, emails quoting rates) | Director only, per send |
| A setting marked "needs confirmation" | Director |
| Time off, availability changes | Director or office assistant |
| Shift swap (after the colleague accepts) | Director or office assistant (not admin) |
| Time clock corrections | Director or office assistant (not admin) |
| Publishing a schedule with remaining errors | Director or office, with an explicit confirmation |
| Classroom routine tasks (confirm) | Director |
| Room moves of children | Director confirms each |

---

## 4. The whole business cycle at a glance

```
FAMILY SIDE                                   CHILDREN AND ROOMS
enquiry / tour booking                        enrolled child + fixed weekly slots
  -> lead (new)                                   |
  -> tour scheduled -> toured                     v
  -> interested -> pending paperwork         which room, by age  --> teachers needed per 30 min
  -> (waiting for CCA) -> ACTIVE  ---------->      |                          |
  -> or waitlist / not enrolled                    |                          v
        |                                          |                  FORECAST (12 weeks)
        v                                          |                  leads weighted by status
 automatic emails (approved, held,                 |                  urgent shortfall -> email
 test mode, quiet hours)                           v                          |
                                             SCHEDULE (solver)  <-------------+
STAFF SIDE                                   build -> review -> publish -> emails
roster, availability, requests                    |   call-outs, swaps
training & records (alerts 60/30/7)               v
        |                                    DAY OF WORK
        +--------------------------------->  kiosk clock-in/out, live ratios,
                                             classroom tasks ticked by teachers
                                                  |
                                                  v
                                   PAYROLL HOURS (bi-weekly, overtime) -> Gusto file
                                                  |
                                                  v
                                   FINANCE: revenue per child, expenses, payroll
                                   -> total revenue, total expenses, net income
```

**A typical week for the director:** Monday digest email; each morning check the dashboard, operations and review queue; midweek build and publish next week's schedule; every other Friday approve hours and send the file to Gusto; monthly look at reports, rate sheets and finance.

---

## 5. Modules, with the full cycle of each

Each module lists: **Purpose**, **Cycle** (numbered, in order), **Rules**, **Automatic messages**, **Data**, **Settings**, **Edge cases and decisions**.

### 5.1 Foundation: access, audit, settings, rooms, closed days

**Purpose:** safe base for everything else.

**Cycle:** an admin creates the first director and office accounts from environment variables (temporary password, changed at first sign-in) → the director adds staff, who get temporary passwords shown once → every action is audited → business numbers are changed on the Settings screen.

**Rules**
- Every business number lives in `settings`. A setting can be flagged **needs director confirmation**; the director presses "Confirm as is" or edits it (89 settings; 44 need confirmation at go-live).
- System-level settings (secrets, test mode recipients, URLs) are admin-only; the office sees settings read-only.
- Closed days are added one at a time and are skipped by scheduling, forecasts and tasks.
- Pay rates and labor cost appear only in manager endpoints, never in "my profile" or in anything a teacher can call.
- Child data is limited to name, birth date, room and attendance pattern. Health details are never stored, logged or emailed.
- Times are stored in UTC and shown in `America/Chicago`.

**Data:** `users`, `audit_entries`, `settings`, `rooms`, `closed_days`, `room_combinations`.

### 5.2 Messaging engine (all emails)

**Purpose:** make every automatic message safe: approved wording, no duplicates, no night-time sends, no accidental real sends.

**Cycle for any message**
1. A module asks the engine to send template X to a person for an event (with an **idempotency key** naming the event).
2. The engine checks the template exists in the person's language (falls back to English) and that its **current version is approved** by the director. If not: error "needs approval", nothing sent.
3. Skips unsubscribed people, history-only leads, and families who replied (automation paused).
4. **Test mode** (default on): the message is redirected to the internal test list, the subject shows the real recipient, and the real recipient is stored.
5. **Held templates** (waitlist spot offers; any email that inserts a rate sheet) get status `needs_review` until the director releases or discards them.
6. **Quiet hours** move `send_after` to the next allowed time (weekday 8:00). Urgent staffing mail may bypass weekend quiet hours.
7. The worker sends due messages oldest first, with retry and backoff; a text is never sent without a provider and a valid opt-in.

**Rules**
- A template cannot be used until approved; any edit creates a new version and resets approval. Version history and who approved are kept.
- Same event, same key: never twice. A late or repeated worker run creates nothing new.
- Family emails carry an unsubscribe link, honoured immediately.
- Family messages come from `admission@`, staff messages from `support@`.
- Arabic renders right to left in previews and emails. Spanish and Arabic wording was reviewed by Hady (2026-11-30, unchanged), but the director still approves each template in the app before it can send.
- 28 templates exist (13 family emails in en/es/ar, the rest staff). The full list with triggers is `docs/reference/MESSAGES.md`; the director's printable copy is the email templates PDF.

**Data:** `message_templates`, `template_versions`, `messages`, `unsubscribes`.

**Settings:** `test_mode`, `test_mode_recipients`, `quiet_hours_start/end`, `urgent_bypasses_quiet_hours`, `review_each_send_templates`, `review_when_quoting_rates`, `sender_family`, `sender_staff`, `max_messages_per_run`.

**Edge cases:** real sending is impossible outside `ENV=production`. Delivered/bounced tracking, a message-log screen and an on-screen template editor are not built (templates change through the API). See part 8.

### 5.3 Leads: from enquiry to enrolled

**Purpose:** a record for every family enquiry and its stage, so no family is forgotten and the funnel can be measured.

**Cycle (the pipeline)**
1. **Enquiry arrives:** by website tour booking (webhook), phone, walk-in, or referral. Staff may quick-add. The system warns on a duplicate email or phone.
2. **new:** a call task is created for the office, due the next business day; the thank-you email goes out (only for leads created as "new").
3. **tour_scheduled:** booked through the website tool; confirmation email now, reminder 24 hours before.
4. **toured:** the 30-minute tour with the director took place (a tour record has its own outcome: `attended`, `no_show`, `cancelled`).
5. **interested:** toured and ready to enroll; next-steps email.
6. **pending_paperwork:** the director sent the paperwork through Brightwheel; six items to complete.
7. **waiting_for_cca:** paperwork done but HHS has not approved assistance. **Only for CCA families.**
8. **active:** toured, interested, all six paperwork items done, and (private pay) registration and tuition marked paid, or (CCA) approval ticked.
9. Alternative endings: **waitlist** (wants to start later, or no place or teacher cover) or **not_enrolled** (a reason is required: price, hours, location, chose elsewhere, no response, no longer needed, other).

**Rules**
- Statuses: `new`, `tour_scheduled`, `toured`, `interested`, `pending_paperwork`, `waiting_for_cca`, `active`, `waitlist`, `not_enrolled`.
- **Privately paying families skip `waiting_for_cca`.** A private-pay lead in pending paperwork becomes active automatically when all six items and "paid" are ticked. A CCA lead moves to waiting for CCA when paperwork is done, then to active when "CCA approved" is ticked. Staff can still move statuses by hand, but "active" always requires paperwork and payment or approval.
- **Six paperwork items exactly:** vaccination record, enrollment form, physical form, permission form, allergy form, parent handbook acknowledgment. The system stores only done or not done and the date. Families complete them in Brightwheel; emails list what is missing and give no submission steps.
- A **no-show or cancelled tour** returns the lead to `new` so it is not lost; the no-show email goes out the next morning (08:00 per quiet-hours setting).
- A parent reply (the manual **Replied** toggle) pauses toured follow-up 2, paperwork repeats, CCA check-ins and waitlist check-ins. A status change starts a fresh conversation.
- **History only** leads never get automatic email.
- Lead fields: parent name, email, phone, preferred contact, child name and birth date, program (infant, transition, toddler, preschool, school-age/summer/drop-in), schedule needed, start date wanted, source (required: website, phone, google_business_profile, referral, walk_in, care_com, daycare_com, winnie, facebook, other), language (en/es/ar), CCA flag, 5% discount flag, assigned user, last contact, next action date, notes.
- The app keeps current status, not full status history, so funnel stages in reports are approximate.

**Tour booking webhook:** `POST /api/webhooks/tour-booking` with a shared-secret header creates or updates the lead as `tour_scheduled` and writes a tour record. Field names are mappable (`tour_webhook_field_map`) because the real booking plugin's payload is unknown. Needs `tour_webhook_secret` (otherwise 503). **Not yet tried against the real plugin.** The fallback parser for booking notification emails is not built.

**Data:** `leads`, `tours`, `paperwork_items`, `lead_notes`, `lead_tasks`.

### 5.4 Follow-up automation

**Purpose:** consistent, timely contact with every family without anyone remembering to send it.

**How it works:** state-driven and idempotent. Each worker pass, for every lead, the system works out which emails should exist given current status, tours and dates, and enqueues them with stable keys. A repeated run creates nothing new. After downtime a family gets only the current interval's reminder, not a backlog.

| Trigger | Message | Timing |
|---|---|---|
| Lead created as new | `lead_thank_you` (next steps, tour link) plus a call task | Now; call within 1 business day |
| Tour scheduled | `tour_confirmation`, `tour_reminder` | At booking; 24 hours before |
| Tour no-show | `tour_no_show` (offers a new time) | Next morning |
| Toured | `toured_followup_1` (quotes the current rate sheet; **held for director release**); `toured_followup_2` (gentle check-in) | 24 hours after; 3 days after the first if no reply |
| Interested | `interested_next_steps` | On change |
| Pending paperwork | `paperwork_missing` (list of items still missing); `paperwork_overdue_alert` to the director | On change; every 3 days; alert after 10 days |
| Waiting for CCA | `cca_waiting` (what happens during review) | On change; every 7 days |
| Active | `welcome_active` (start date, what to bring) | On change |
| Waitlist | `waitlist_confirmation`; `waitlist_checkin` | On change; every 30 days |
| Not enrolled | nothing | n/a |

**Stops:** parent replied, unsubscribed, history-only, or the lead left that status.

**Also here:** `weekly_digest` (Monday leads digest to staff) and `rate_sheet_expiring` reminders. All intervals are settings (`followup_*`, `digest_weekday`).

### 5.5 Tasks

**Purpose:** the to-do list the system writes and staff add to. Examples: "call this family within one business day".

**Cycle:** a trigger (new lead, overdue paperwork) creates a task with a due date (weekends and closed days skipped) → the assignee sees it under Tasks (today and overdue first) → marks done. Notes can mention a colleague. Tasks with due dates also appear on the calendar link.

**Data:** `lead_tasks`, `lead_notes`.

### 5.6 Waitlist and rate sheets

**Waitlist purpose:** keep families who want to start later in order, per room, oldest first.

**Cycle**
1. A lead moves to `waitlist` (a room is guessed from program, else the child's age; if neither is known the director chooses one).
2. Confirmation email now; a check-in email every 30 days.
3. The director can reorder the list.
4. When a place opens the director presses **Send spot offer**, or (setting `waitlist_auto_offers`, off by default) the system prepares an offer for the next family when open places exceed outstanding offers. **Either way the offer waits in Email review for the director.** Offers are never sent automatically in version 1.

**Rate sheets purpose:** the tuition rates quoted to families, each with a start and end date (valid six months).

**Cycle:** the director enters a rate sheet with dates → the `toured_followup_1` email quotes the current sheet (and is held for release) → 14 days before the end date and again on the end date the team is reminded to decide new rates (`rate_sheet_expiring`).

**Data:** `waitlist_entries`, `rate_sheets`.

### 5.7 CCA tracking (Operations)

**Purpose:** families that need Child Care Assistance and are not yet approved can silently stall.

**Cycle:** a lead flagged CCA sits in `waiting_for_cca` → the CCA board lists them, longest waiting first → after `cca_followup_days` (7) the family is flagged → the family gets a `cca_waiting` email every 7 days → the office ticks "CCA approved" when HHS approves → the lead becomes active.

### 5.8 Children and rooms

**Purpose:** the enrolled children and their **fixed weekly schedules** (days and hours). Everything in staffing is built on this, so it must be kept current.

**Cycle**
1. Add a child: name, birth date, enrolled-from date, optional last day, weekly slots (day, start, end).
2. Each day the system decides the room by age (below).
3. The director sees upcoming **room moves**; each move needs the director's confirmation. A child's room can be overridden by hand.
4. When a child leaves, set the last day; the child stops counting from the next day.

**Room placement rules (`requirements.placement`)**
- Not active, before the start date, or after the last day: no room that day.
- A room override wins.
- Age under 14 months: Infant. 14 to 23 months: **Toddler room, flagged as transition**. From 24 months until the preschool minimum age: Toddler. Preschool age range: Preschool. Older: no room (school age).
- Move rule (`room_move_rule`): the child moves on the first of the month after reaching the age (alternative: on the day).
- Maximum group size per room is a nullable setting, off by default; total capacity is validated against 58.

**Data:** `children`, `child_slots`, `rooms`.

### 5.9 Staffing requirement (the ratio engine)

**Purpose:** answer, for every room and every 30-minute block, "how many teachers are legally and practically needed?"

**Cycle (`requirements.day_needs`)**
1. For each open day and each block, find the children present (any overlap of their slot with the block counts).
2. Group by room, or by combined group where rooms are combined.
3. Required teachers = `ceil(children / ratio)`. In a combined group the youngest child present sets the ratio. In the toddler room, when a transition child is present and `toddler_mixed_mode = whole_room_1_4` (default), the **whole room** uses 1:4; with `split_group`, transition children use 1:4 and the rest 1:7, each rounded up separately.
4. Rooms with no children need zero.
5. Separate rule: at least `min_adults_on_site` (2) adults of any kind in the building in every open block.
6. Lead teacher rule: one lead per occupied room per day (`lead_teacher_coverage = daily`).

Teachers must stay in one room per day; any teacher may work any room (no qualification limits).

### 5.10 Staff roster, availability and requests

**Purpose:** the facts the scheduler and payroll need about each person.

**Roster:** job title (lead, assistant, floater, substitute, cook, office, director), employment type, start date, phone, hourly rate (managers only), home room, weekly hour cap (or the default), whether they clock in (the director is marked salaried and does not), notes.

**Availability cycle**
1. Staff has a weekly availability pattern (and date exceptions). Staff with no pattern on file are treated as available any time (the screen says so).
2. Staff **request** a change, time off or an unavailable day; the director or office assistant **approves or declines with a note**; the staff member is emailed the decision.
3. Approved time off and exceptions are respected by the scheduler and the forecast.

**Rules:** managers can also set a pattern directly. Ending employment removes the person from future schedules and clocks. There are no per-person training exemptions yet.

**Data:** `users`, `staff_profiles`, `availability_windows`, `availability_exceptions`, `change_requests`.

### 5.11 Training and compliance

**Purpose:** prove, at a licensing visit, that every person's training and records are current, and warn before they lapse.

**Types (editable):** Pediatric CPR, AED, Pediatric first aid, Child abuse and mandated reporter, Safety training, Safe sleep and infant care, Medication administration, Orientation (due 30 days after start), Annual professional development hours; records: background check, child abuse registry check, health screening, TB test, license. No insurance.

**Cycle**
1. Office or director enters a completion (date, provider, certificate PDF/PNG/JPEG up to 10 MB, checked by content). Staff cannot enter their own.
2. The system calculates expiry from the renewal period and sets status: `current`, `expiring`, `expired`, `missing`.
3. **Alerts** to the staff member and the director at 60, 30 and 7 days before expiry (an item entered late gets only its current window's alert). Once expired or missing: one daily reminder per person and one daily summary for the director. A missing item stays quiet for 14 days after the start date.
4. The compliance matrix shows everyone against every requirement, colored; an export supports a licensing visit.
5. The scheduler warns when the only adult with current CPR or first aid in a room is expired.

**Needs the director's confirmation (starting guesses):** which jobs need which items; renewal periods (CPR, AED and first aid 24 months; mandated reporter 36 months; others do not renew until set); required professional development hours (blank, so any hours count as current).

**Data:** `training_types`, `training_records`.

### 5.12 Scheduling

**Purpose:** a weekly staff schedule that meets ratios, minimum adults, hour caps, breaks and lead cover, or tells the director exactly where it cannot.

**Cycle**
1. **Setup (rare):** shift patterns (editable; starting set opening 6:30 for 8 paid hours, middle 8:00, closing 9:30, plus half shifts) and room combinations.
2. The director or office picks the week and presses **Build schedule** (about 30 seconds for 25 staff).
3. The system proposes a draft. **Anything it cannot cover** is listed in plain words (day, time, room, teachers short, who could cover).
4. People review and may edit shifts by hand. Hand-edited and locked shifts are kept on rebuild.
5. Review **labor cost** (managers only; people without a pay rate are listed, not guessed).
6. **Publish.** Each staff member gets one email with an .ics attachment. Published weeks cannot be re-solved or edited. Staff sign in to confirm shifts.
7. After publishing, changes go through **call-outs** and **swaps**.

**Solver rules (plain arithmetic, OR-Tools CP-SAT; no AI model; deterministic):**
- *Hard:* staff only when available (pattern, exceptions, approved time off, after start date); one shift per person per day; weekly hours at most 40 (or the person's own cap); no scheduled overtime.
- *Gaps (weighted):* uncovered teacher need per block, missing lead teacher, blocks below the minimum adults.
- Pass 1 minimizes gaps; pass 2 minimizes cost (paid half-hours weighted by staff type, a penalty for working outside the home room, distance from a part-timer's 20-hour target). Weights are the `solver_weights` setting.
- A shift over 5 paid hours gets an unpaid 30-minute break placed between hour 3 and 5; the person does not count toward the ratio during it. Breaks over 20 minutes are unpaid.
- Director, cook and office are scheduled automatically from their approved pattern, not by the solver.
- Errors (block publishing without confirmation): ratio, minimum adults, lead teacher, 40-hour cap, availability, two shifts in a day, teacher with no room. Warnings: no one with current CPR or first aid in a room; capacity or max group size.

**Call-outs:** a manager marks a shift as called out; the system ranks who can cover (available for every block, not already working that day, under the cap, fewest hours this week first; substitutes first on the Operations board). It never contacts anyone; the director phones.

**Swaps:** requester picks a colleague → colleague accepts → director or office approves → the whole shift moves, after re-checking availability, same-day conflict and the 40-hour cap at that moment.

**Daily sign-in sheet:** a printable PDF for the day.

**Data:** `schedules`, `shifts`, `shift_swaps`, `room_combinations`; shift templates are a setting.

### 5.13 Forecast, alerts, dashboard, digest and reports

**Purpose:** see staffing problems weeks ahead and measure the business.

**Forecast cycle (12 weeks, 30-minute blocks)**
1. Inputs: enrolled children (counted fully), leads weighted by status, known departures, room transitions, seasonal factors.
2. Lead weights (expected): pending paperwork 80%, waiting for CCA 60%, interested 40%, toured 25%. Optimistic: 100, 90, 70, 50 (guess). A lead counts as a fraction of a child placed from its wanted start date on its days (default Monday to Friday, 7:30 to 17:30); age from birth date or from program. Leads with no start date, or no birth date and no program, are **listed as left out, never guessed**.
3. Seasonal factor scales **lead weights only**: May to June 0.85; July to September and December to January 1.1; else 1.0 (editable).
4. Three scenarios: **confirmed** (enrolled only), **expected**, **optimistic**.
5. Compare required teachers with available teaching hours (availability, time off, weekly cap).
6. **Shortfall:** any block needing more than available, or a week where needed hours exceed available. Consecutive weeks form one episode. **Urgent** if it starts within 21 days (hiring takes about 3 weeks).
7. Urgent shortfalls email the director and office once per scenario per week (`staffing_shortfall_urgent`), repeat weekly while it lasts, and may bypass weekend quiet hours. The scenario that triggers is `alert_scenario` (expected).
8. **Overstaffing:** scheduled teacher hours more than 15% above need for at least 2 weeks. Only three suggestions are ever shown: shorter shifts, move a teacher to another room for part of the week, offer unpaid time off, with the cost of the excess hours.
9. Minimum safe staffing (two adults all day) is its own line. Director, cook and office are excluded from ratio-based need.

**Dashboard:** occupancy by room against capacity; children per teacher at the busiest block of the next open day; hours needed vs scheduled vs available; labor hours and cost per child; funnel (last 90 days); enquiry sources; response time; record status. **Reports:** leads and conversion, enrollment, forecast, labor cost, staff hours, training; screen or CSV.

**Digest:** the Monday email summarizing leads and the week.

### 5.14 Operations (the "right now" screen)

- **Ratios right now:** for each room, children expected this half hour (from the plan) against teachers clocked in whose shift today is in that room. A floater with no room on the shift is not counted, so a room can show **Short** while a floater is covering. No alert email yet for live ratio.
- **Substitute call-out board:** open called-out shifts from today, with free staff ranked (substitutes first, then fewest hours).
- **CCA board** and **waitlist offers** buttons (see 5.6, 5.7).
- **Classroom tasks needing attention** (5.16).
- Text messaging status (off).

### 5.15 Time clock and payroll hours

**Purpose:** accurate, auditable hours for payroll, linked to the published schedule.

**Cycle**
1. **Setup:** the director registers the front-desk tablet (a device code shown once, stored only as a hash) and creates each person's 4 to 6 digit PIN or QR badge (shown once). Optional IP allow-list for the center's address.
2. **Daily:** a person taps their name on the tablet, enters the PIN (or scans the badge), taps Clock in or Clock out. **A break is clocking out and in again**; the day is the sum of stretches. There is no automatic break deduction. A second tap within 20 seconds is ignored; five wrong PINs lock that person for 5 minutes.
3. The office **Today** board compares punches to the published schedule: In, In (late, after a 5-minute grace), Not in yet, Done, and flags a missing clock-out (open after 14 hours).
4. **Corrections:** only the director and office assistant (not admin) can add, correct or void an entry; a reason is required; overlaps and future times are refused; nothing is deleted (voided entries are kept). The director can also **set the total hours for one person for one day** (replaces that day's punches with one entry; future days and more than 16 hours refused; 0 records the day as not worked).
5. **Every other Friday (pay date):** review the period, fix forgotten punches, download the file for Gusto. Gusto processes on Monday; staff are paid Tuesday.

**Rules**
- Everyone except people marked salaried (the director) clocks in.
- **Pay period:** 14 days, Monday to Sunday. App starts fresh on Monday 30 Nov 2026 (the day after the 27 Nov 2026 payday); anchor is the setting `payroll_period_anchor`.
- **Overtime:** hours over 40 in a Monday to Sunday week paid at 1.5 times (`overtime_after_hours`, `overtime_multiplier`). Hours are exact unless `punch_rounding_minutes` is set.
- Hours and pay totals are for managers only; staff see their own hours without pay.
- **Export columns (until Gusto's own template is matched):** Employee ID, First name, Last name, Job title, Period start, Period end, Pay date, Regular hours, Overtime hours, Hourly rate, Gross pay. Names must match Gusto exactly. Gross pay is an estimate; Gusto does the real payroll and taxes. **Not tested against Gusto's import.**
- A personal-device clock-in is not built (proposed as a later phase, pending the director's decision).

**Data:** `time_entries`, `kiosk_devices`, plus fields on `staff_profiles` (PIN and badge hashes, lock).

### 5.16 Classroom routines and daily tasks (Phase 6)

**Purpose:** every room has a daily routine of timed tasks (for example toddler diaper changes at 9, 11 and 1, lunch clean-up, nap preparation, nap clean-up, snack clean-up). The system assigns them to the room's own teachers who are working then, and teachers tick them off, so the director can see what was done and what was missed.

**Cycle**
1. The director edits and confirms each room's routine (samples ship unconfirmed: toddler follows the director's list; infant and preschool are proposals).
2. Once the week is **published**, the worker generates assignments for today and the next open day (and whenever a task screen opens), so call-outs move unfinished tasks to someone else.
3. A task may have several **parts** (three diaper sets = three teachers). The system gives each part to an eligible person using fair rotation (look-back `task_rotation_days` 28). With fewer teachers than parts, one covers extra parts and the screen says so; with nobody present the task is flagged "nobody scheduled".
4. The teacher opens **My day**, presses **Mark done** (optional note), and the time and person are recorded; she can undo the same day. Another teacher can take over a task; a manager can reassign.
5. A task is **overdue** 30 minutes after its time (`task_overdue_minutes`); overdue tasks show on Operations.
6. At 18:30 on open days the director and office get the `daily_task_summary` email listing done and not-done tasks per room with notes (sent even though quiet hours start at 18:00, treated as an urgent internal message).

**Rules:** eligible people are those scheduled in that room whose shift covers the task time and not on break, with a job title in `task_eligible_titles` (lead and assistant by default; floaters and substitutes get none). A room nobody is scheduled in all day gets no tasks. An edit by the office resets confirmation; deleting a task with history only switches it off.

**Not included:** photos, per-child diaper logs, parent visibility, routines differing by weekday or season.

**Data:** `routine_tasks`, `task_assignments`.

### 5.17 Finance (Phase 7; director and admin only)

**Purpose:** show what the center earns and spends, weekly and over any period, without a spreadsheet.

**Cycle**
1. **Revenue by child:** for each enrolled child the director records how they pay. **CCA child:** the state weekly amount plus the parent co-pay. **Private family:** the weekly tuition. Revenue per child per week = state + parent. A rate change is a **new record with a start date** so past weeks keep their old amounts.
2. **Expenses and overheads:** rent, utilities, food, supplies, insurance and so on, entered once as one-off, weekly, monthly or yearly (categories from a setting). The director's own salary is entered here under "Salaries not on the time clock".
3. **Payroll** is not typed: it is the time-clock hours times each person's hourly rate (overtime applied), plus an employer-cost percentage (`payroll_employer_cost_pct`, 7.65 starting value; the accountant must confirm unemployment tax and workers' compensation).
4. **Dashboard cards** (director and admin): total revenue (state CCA, co-pays, private tuition), total expenses (payroll and overheads), **net income** (revenue minus all expenses including payroll), and the weekly run rate. A period picker offers this week, last week, this month, last month, last 6 months, this year, or custom dates.
5. The Finance screen repeats the cards and adds the week-by-week (or month-by-month) table, payroll by person, revenue by child, and the expense list.

**Rules**
- Revenue is **expected**, not cash received; the system does not know about late or missed payments.
- A weekly amount is spread one seventh per calendar day, so a child starting on Wednesday counts part of that week. A child counts from the enrolled-from date to the last day; a child marked not active with no last day is left out.
- Figures run **only up to today**; future days are never counted, so "this month" is month to date.
- Monthly on the 31st lands on the last day of shorter months; yearly on 29 Feb lands on 28 Feb in other years; weekly keeps the weekday.
- Money is whole cents; every total is the sum of rounded parts so tables always add up.
- Records are voided, never deleted; every change is audited. The office assistant and teachers receive "not allowed" from every finance endpoint and the office-visible dashboard endpoint carries no money.
- Warnings shown: children with no amounts, people with no hourly rate (counted as $0), no overheads entered, period partly in the future.

**Not included:** invoices, payments received, taxes, accounting or bank connections, budgets, per-room profit, spreadsheet export.

**Data:** `child_billing`, `expenses`.

### 5.18 Optional and supporting features

- **Calendar link (one-way, on):** each manager can create a private link that shows tours (parent name only), tasks with due dates, training expiring within 60 days, rate sheet end dates and the person's own published shifts. A new link kills the old one. Needs `public_base_url`.
- **Two-way Google Calendar (off):** tours pushed to a separate calendar; with `calendar_two_way` on, moving or deleting a tour there changes it in the app (audited, no automatic family email). **Never tried against a live Google calendar.**
- **Text messaging (built, OFF):** `SMS_ENABLED=false`. Requires a recorded opt-in, STOP handling, quiet hours, approved templates and test mode. See `docs/SMS.md`; the opt-in wording needs counsel review before use. Decision pending: texting stays off.
- **Backups:** daily encrypted copies kept 30 days plus the first of each month for 12 months; the passphrase must be kept off the server; a restore test was run.
- **Email review screen:** where held emails wait for the director.

---

## 6. How the modules depend on each other

| Module | Needs from | Feeds |
|---|---|---|
| Settings, rooms | nothing | every module |
| Messaging engine | templates, settings | leads, training, scheduling, forecast, tasks |
| Leads and follow-up | messaging, rate sheets | waitlist, forecast (weighted), reports, dashboard |
| Children | rooms, leads (on enrollment staff add the child) | requirement engine, finance |
| Requirement engine | children, rooms, combinations, closed days | scheduler, forecast, live ratios |
| Staff and availability | requests | scheduler, forecast, time clock, payroll |
| Training | staff | schedule warnings (CPR cover), alerts, compliance export |
| Scheduler | requirement engine, staff, availability, training | publish emails, call-outs, swaps, labor cost, classroom tasks, time clock (Today board) |
| Forecast | requirement engine, leads, staff | urgent alert emails, dashboard, digest |
| Time clock | staff, schedule | payroll file, live ratios, finance (payroll) |
| Classroom tasks | published schedule, time clock not needed | Operations, daily summary email |
| Finance | child billing, expenses, time clock, staff rates | dashboard cards |

**Important link to understand:** a family becoming `active` does **not** automatically create a child record; staff add the child with their weekly schedule. Until the child exists, they do not count for staffing or finance, only as a weighted lead in the forecast.

---

## 7. Worked examples

**A. Required teachers.** Toddler room, 10:00 block, 12 children present, one is 20 months old (transition). `whole_room_1_4`: `ceil(12/4) = 3` teachers. With no transition child: `ceil(12/7) = 2`. Preschool with 15 children: `ceil(15/10) = 2`. Infant with 9: `ceil(9/4) = 3`. Whatever the rooms need, at least 2 adults must be in the building.

**B. Forecast contribution.** In December a lead in `pending_paperwork` for a toddler start on 4 January: expected weight 0.80 times seasonal 1.1 = 0.88 of a child on each of their scheduled blocks from that date. It is added to the enrolled children before dividing by the ratio and rounding up, so a single lead may or may not tip a room into needing another teacher.

**C. Lead lifecycle (private pay).** Monday: phone enquiry entered, status `new`, call task due Tuesday, thank-you queued (sent 8:00 if outside quiet hours). Wednesday: tour booked, confirmation sent, reminder the day before. Thursday: attended → `toured`; next morning follow-up 1 is prepared **and held** because it quotes rates; the director releases it. Family says yes → `interested`, then `pending_paperwork`; missing-paperwork email every 3 days; the director is alerted on day 10 if still open. All six items and "paid" ticked → `active` automatically, welcome email sent. Staff then add the child with a weekly schedule.

**D. Overtime.** A teacher clocks 9 hours Monday to Friday = 45 hours at $20.00. Regular 40 x $20 = $800; overtime 5 x $30 = $150; gross $950. With employer cost 7.65%: $950 x 1.0765 = $1,022.68 shown in finance.

**E. Finance week.** CCA child: state $210 + co-pay $35 = $245 a week. Private child: $305 a week. A third child starts Wednesday at $305: counts 5 of 7 days = $217.86 that week. Overheads (rent monthly, food weekly) fall on their own dates. Net income = revenue minus (payroll estimate + overheads).

**F. Called-out teacher.** A toddler teacher calls out at 6:00. The manager marks the shift; the room is now short one teacher for the morning. The Operations board lists free staff (substitutes first, then fewest hours, available for the whole shift, under 40 hours). The director phones; whoever accepts is added as a locked shift. Unfinished classroom tasks for that teacher move to the others on the next refresh.

---

## 8. What is built, what is only tried against fakes, what is open

Measured at final QA (1 December 2026), before Phase 7: 55 scope items; 73% built and proven by tests, 11% built but only tried against a fake service, 9% partial, 7% not built; about 88% of the planned system is built. Phase 7 adds finance on top (235 backend tests, 16 browser tests pass).

**Built but only proven against fakes (needs a real-service test):** Postmark email delivery; Google Calendar (two-way and one-way push); Gusto import of the payroll file; Twilio texting (off); the WordPress booking webhook payload; the Docker production stack (never started; no Docker daemon was available).

**Not built:** S3-compatible file storage (certificates sit on local disk, so production needs a persistent volume and backup); SES email provider; parser for booking notification emails; delivered/bounced tracking and a message-log screen; an on-screen template editor; personal-device clock-in; frontend unit tests; testing on real phones.

**Needs the director or a native speaker:** 44 settings await confirmation; every template needs approval in the live app (approvals made during the build chat must be redone); the three sample classroom routines; Spanish and Arabic template wording is reviewed by Hady but not by a licensed translator; the real per-role required trainings and renewal periods against Iowa HHS rules; whether toddler mixed-age and combined-room ratios are allowed as configured; Gusto's blank import template; the employer-cost percentage with the accountant.

**Open business decisions:** waitlist auto-offers (off), the CCA 7-day flag, texting staying off, personal-device clock-in, maximum group size, MailSuite replacement, current rate sheets, the booking plugin and calendar app.

---

## 9. Out of scope, and principles to keep when extending

**Out of scope (version 1):** billing and invoicing, daily reports, parent messaging, parent login, spreadsheet import (all data typed by hand), fire drill and inspection logs, any connection to Brightwheel.

**Principles a developer must preserve:**
1. **No business number in code.** Add a setting (with a description and a needs-confirmation flag) and read it through the settings service.
2. **No AI model in scheduling or ratio decisions.** Plain rules and arithmetic; deterministic output.
3. **Never send a real email or text from development or CI.** Test mode stays on until the director turns it off in production.
4. **Idempotency everywhere a message or assignment is generated.**
5. **Never delete money, time or audit records.** Void with a reason and keep history.
6. **Pay and finance are manager-only data.** Add a test whenever a new endpoint could expose them.
7. **No real children, parents or staff data in the repository.** Seed data is fake.
8. **One phase at a time, stop for approval** (see `CLAUDE.md`).

**Where to look next:** `docs/HANDOVER.md` (map of the code), `docs/ARCHITECTURE.md`, `docs/ALGORITHMS.md` (the rules as code), `docs/ASSUMPTIONS.md` (every guess and decision, phase by phase), `docs/reference/` (generated: API, data model, settings, messages), `docs/RUNBOOK.md`, `docs/STATUS_AND_REMAINING_WORK.md` (backlog), `docs/USER_GUIDE_DIRECTOR.md` (the same system through the director's eyes).
