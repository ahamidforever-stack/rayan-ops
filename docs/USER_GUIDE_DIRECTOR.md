# Rayan Academy Operations Platform: Guide for the Director and Office

This guide explains what each part of the system is for, what you do there, and what the system does by itself. You do not need technical knowledge. The examples use the demo (fake) data.

---

## 1. The big picture

The system has four jobs:

1. **Families:** track every family from first enquiry to enrolled, and send the right follow-up emails at the right time.
2. **Children and rooms:** know which children are in which room and when, and from that work out how many teachers are needed in every 30-minute block.
3. **Staff:** schedules, time clock, training and records, time-off and swap requests.
4. **Looking ahead:** a 12-week forecast that warns you early when you will be short of teachers (or have too many), plus a dashboard and reports.

Everything is built around two ideas:

- **The system proposes, you decide.** It drafts schedules, prepares offers and suggests room moves. You approve.
- **Nothing sensitive leaves without your say.** Every email wording must be approved by you. Offers and rate quotes wait for you to release each one. While **test mode** is on, no real family or staff member receives anything.

### Who sees what

| Role | Sees |
|---|---|
| Director | Everything except user accounts and system-level settings. Sees pay. Approves email wording and confirms settings. |
| Office assistant | Leads, schedules, children, staff, time clock and pay. Cannot approve email wording or change system settings. |
| Admin (technical setup person) | Everything, including user accounts and system settings. |
| Teachers, substitutes, cook | Their own schedule, hours (no pay), training, time-off and swap requests. |

### Signing in
Director and office staff sign in with email and password, then a six-digit code from the authenticator app on their phone. The first time, you are asked to choose a new password. If you change your password, you are signed out everywhere else.

### Map of the screens (top menu)
**Dashboard, Operations, Forecast, Leads, Tasks, Waitlist, Rate sheets, Reports, Children, Schedule, Room tasks, Finance (director and admin only), My schedule, Scheduling setup, Time clock, Email review, My calendar link, Staff, Training, Requests, My profile, Settings, Rooms and templates.**

---

## 2. A suggested rhythm

**Every morning (10 minutes)**

1. **Dashboard:** any red staffing alert? Any training expired?
2. **Operations:** are any rooms short on teachers right now? Any call-outs to cover?
3. **Tasks:** today's calls and follow-ups.
4. **Email review:** release or discard anything waiting.
5. **Requests:** approve or decline time off and swaps.

**Every week**

- **Schedule:** build next week, check the warnings, publish (staff are emailed).
- **Leads and Waitlist:** move families forward; read the Monday digest email.
- **Forecast:** look at the next 12 weeks.

**Every two weeks (payday Friday)**

- **Time clock, Hours and pay:** check the pay period, fix any missed punches, download the file for Gusto.

**Every month**

- **Reports:** enrollment, leads, labor, training. **Rate sheets:** are rates about to expire?
- **Finance:** last month's revenue, expenses and net income; update amounts for any child whose rate changed.

---

## 3. The modules

### 3.1 Dashboard
**Purpose:** one screen to see how things stand today.
**Shows:** staffing alerts (with a link to the Forecast), occupancy by room (children enrolled against capacity), children per teacher at the busiest time of the day, teacher hours needed vs scheduled vs available, labor hours and cost per child, the enquiry funnel (last 90 days), where enquiries come from, how fast the team responds, and the state of team records (training, schedules waiting).
**You do:** read it. Click a card to go to the detail.
**Watch for:** red or "urgent" items. They link to where you fix them.

### 3.2 Operations
**Purpose:** what is happening right now.

- **Ratios right now:** for each room, children expected this half hour (from the children's schedules) against teachers clocked in. "Short" means fewer teachers clocked in than the ratio requires. A floating teacher whose shift has no room assigned is not counted for a room.
- **Substitute call-outs:** shifts where someone called out, with the free staff you can ask, substitutes first, then those with the fewest hours that week. The system does not contact anyone; you call or text yourself.
- **CCA board:** families waiting for Child Care Assistance approval, longest waiting first. Flagged after 7 days (changeable in Settings).
- **Waitlist offers:** a button that prepares spot offers for open places. The offer emails wait in Email review for you.
- **Text messages:** shows that texting is OFF.

### 3.3 Forecast
**Purpose:** see staffing problems weeks before they happen.
**How it works:** it takes the enrolled children's schedules, adds families still in the process (each counted as a fraction according to how likely they are to enroll), and compares the teachers needed with the teachers available over the next 12 weeks.

- **Three views:** *confirmed* (only enrolled children), *expected* (plus likely families), *optimistic* (plus more of the hopeful ones).
- **Shortfall:** weeks or time blocks where you need more teachers than you have. If one starts within 3 weeks (the time it takes to hire), it is **urgent** and the system emails you and the office at once.
- **Overstaffing:** more than 15% extra scheduled hours for 2 weeks or more. It only suggests three things: shorter shifts, moving a teacher to another room for part of the week, or offering unpaid time off, and shows the cost of the extra hours.
- **Minimum safe staffing:** the two adults needed all day, shown as its own line.
- **Left out:** families without a start date (or without a birth date or program) are listed, not guessed.
**You do:** check weekly; decide whether to hire, adjust hours or wait.

### 3.4 Leads (families interested in enrolling)
**Purpose:** a record for every family enquiry and the stage they are at.
**Stages:** New, Tour scheduled, Toured, Interested, Pending paperwork, Waiting for CCA, Active, Waitlist, Not enrolled (with a reason).
**You do:**

- Add a lead (website enquiries and tour bookings arrive automatically; phone and walk-in enquiries you enter). The system warns about duplicates.
- Change the stage as things happen. Privately paying families skip "Waiting for CCA" and become Active once registration and tuition are marked paid and all six paperwork items are done.
- Tick the six paperwork items (vaccination record, enrollment form, physical form, permission form, allergy form, handbook acknowledgment). The system stores only done or not done and the date; families complete them in Brightwheel.
- Record a tour outcome: attended, no-show, cancelled. A no-show keeps the family open.
- Use **Replied** when a parent answers, so automatic emails stop. Use **History only** for old records that should never get automatic email.
- Write notes and tag a colleague.
**Automatic emails (when approved and test mode is off):** thank-you and tour link when created, tour confirmation and 24-hour reminder, next-morning offer of a new time after a no-show, follow-ups after a tour (the first one quotes the current rates and waits for your release; the second is a gentle check-in), next steps when Interested, missing-paperwork lists every 3 days (and an alert to you after 10 days), CCA explanation every 7 days, welcome when Active, waitlist confirmation and a check-in every 30 days. The same message is never sent twice for the same event.

### 3.5 Tasks
**Purpose:** the to-do list that the system creates and you add to (for example "call this family within one business day").
**You do:** work through today's and overdue tasks, mark done, assign to office staff.

### 3.6 Waitlist
**Purpose:** an ordered list per room, oldest first.
**You do:** reorder if needed, and press **Send spot offer** when a place opens. The offer goes to **Email review** for you to read and release. If you switch on automatic offers in Settings (`waitlist_auto_offers`), the system prepares the offer for the next family when a place opens, but still waits for your release.

### 3.7 Rate sheets
**Purpose:** your current tuition rates, each with a start and end date (valid six months).
**What happens:** the follow-up email after a tour quotes the current sheet. The system reminds you 14 days before a sheet ends and again on its end date so you can decide new rates. Any email quoting rates waits for your release.

### 3.8 Reports
**Purpose:** download numbers for meetings, the board or the state.
**Reports:** leads and conversion, enrollment, forecast, labor cost, staff hours, training. Choose dates, view on screen or download a spreadsheet (CSV).

### 3.9 Children
**Purpose:** the enrolled children and their fixed weekly schedules (days and hours). This is what the whole staffing calculation is built on, so keep it current.
**You do:** add or edit a child, set the days and times, set start and end dates. The system chooses the room from the child's age (infants to 13 months, a transition period from 14 to 23 months in the toddler room, preschool after the age set for that room); a child moves on the first of the month after reaching the age.
**Room moves coming up:** the system suggests move dates; you confirm each one. You can also override a child's room.
**Watch for:** the room list shows whether total room capacity matches your license.

### 3.10 Schedule
**Purpose:** the weekly staff schedule.
**You do:**

1. Pick the week and press **Build schedule**. The system builds a draft that meets the ratios (about 30 seconds). Anything it cannot cover appears under **Problems and warnings** in plain words (for example "Toddler room is short one teacher from 3:00 to 5:30 on Tuesday").
2. Edit shifts by hand if you like. Hand-edited and locked shifts are kept when you rebuild.
3. Check the **labor cost** shown.
4. Press **Publish**. Each staff member is emailed their schedule once.
5. **Call-outs:** when someone calls out, mark the shift; the system proposes who can cover.
6. **Swaps:** staff ask each other; you approve (see Requests).
It also warns when the only adult with current CPR or first aid in a room has an expired certificate.

### 3.11 Scheduling setup
**Purpose:** the building blocks the scheduler uses: **shift patterns** (for example 7:00 to 3:30 with a break) and **room combinations** (for example infants and toddlers may be combined at the start and end of the day). Rarely changed.

### 3.12 Time clock
**Purpose:** record who worked when, for payroll.
**On the tablet (kiosk):** staff tap their name and enter a PIN (or scan a QR badge), then Clock in or Clock out. A break is clocking out and in again. Everyone except the director clocks in.
**In the office screen:**

- **Today:** who is in, late, or not in yet.
- **Hours and pay:** choose a pay period (two weeks). See regular and overtime hours (overtime after 40 hours in a Monday to Sunday week, paid at 1.5 times) and pay. Download the payroll file, or the "names and hours" file for Gusto. Pay periods follow your Friday payday.
- **Timesheets and corrections:** add a missed punch or correct one. A reason is required, and every change is recorded; nothing is ever deleted. You may also set the total hours for one person for one day.
- **Tablets, PINs and badges:** register tablets and create PINs or badges (shown once).
**Before each payday:** check for missing or open punches, then download the file.

### 3.13 Staff
**Purpose:** each person's profile: role, employment type, start date, weekly hours, availability, pay rate (visible only to director and office), and training status.
**You do:** add staff, set the home room, maximum hours and hourly rate, end a person's employment when they leave.

### 3.14 Training
**Purpose:** keep licensing records current.
**Training and record types (editable):** pediatric CPR, AED, pediatric first aid, child abuse and mandated reporter, safety training, safe sleep, medication administration, orientation, annual professional development hours; and records such as background check, child abuse registry check, health screening, TB test.
**Compliance matrix:** everyone against every requirement, color-coded: current, expiring, expired, missing.
**What happens:** each item stores completion date, provider, expiry and the uploaded certificate. Alerts go to the staff member and to you 60, 30 and 7 days before expiry, and daily once expired or missing.

### 3.15 Requests
**Purpose:** time off, unavailable days, shift swaps.
**Staff:** ask for time off or mark a day unavailable, set their weekly availability, ask a colleague to swap.
**You:** approve or decline (with a note). The staff member is emailed the decision. Approved time off is respected by the scheduler and the forecast.

### 3.16 Email review
**Purpose:** your control over sensitive emails. **Spot offers** and **emails that quote rates** wait here until you read and release (or discard) each one.

### 3.17 Rooms and templates

- **Rooms:** capacity, ages and the number of children per teacher for each room.
- **Message templates:** every automatic email. A template cannot be used until you press **Approve**. Wording is available in English, Spanish and Arabic for family emails. If the wording is edited, it needs your approval again.

### 3.18 Settings
**Purpose:** every business number: ratios, weekly hours, quiet hours, forecast weights, overtime rules and more. Nothing is hidden in the code.
**You do:** open **Settings**, tick **Show only items that need confirmation**, and go through them. For each one press **Confirm as is** if you agree, or change the value and press **Save**. Values are typed as numbers, text in quotes, or lists such as `["a@b.org"]`. All changes are logged.
**Important settings:**

| Setting | What it controls |
|---|---|
| `test_mode` | When on, every email goes only to the test list. Turn off only when you are ready for real sends. |
| `quiet_hours_start`, `quiet_hours_end` | No emails at night or weekends; they wait for the next weekday morning. |
| `min_adults_on_site` | Minimum adults in the building in every open block (2). |
| `hiring_lead_days` | How early a shortfall is "urgent" (21 days). |
| `forecast_lead_weights_expected` | How likely each stage of family is to enroll. |
| `overtime_after_hours`, `overtime_multiplier` | Overtime rule (40 hours, 1.5 times). |
| `waitlist_auto_offers`, `sms_enabled`, `calendar_two_way` | Optional extras, all off. |
System-level settings can be changed only by the admin.

### 3.19 My calendar link
**Purpose:** a private web address you add to Google Calendar or your phone to see tours and key dates. Keep the link private; you can create a new one at any time.

### 3.20 My schedule and My profile
Your own shifts (if you work shifts), hours this week, your own training, and your password.

### 3.21 Room tasks and My day (classroom routines)
**Purpose:** every room has a daily routine of timed tasks (for example, in the toddler room: diaper changes at 9, 11 and 1, lunch clean-up, nap-time preparation, nap-time clean-up, snack clean-up). The system gives each task to the teachers who are working in that room at that time, and each teacher ticks her tasks off on her own account. You can see who did what and when.

**How the tasks are shared:**
- A task can have several **parts**. Three diaper sets means three teachers each take one set. If only two teachers are in the room, one covers two sets and the screen says so.
- Tasks **rotate**, so nobody always gets the same job. The system looks back four weeks and gives each task to whoever has done it least.
- Only the room's own teachers (lead and assistant teachers by default) get tasks, and only if they are scheduled in that room at that time and not on break. Floaters, substitutes, the office and the cook do not.
- Tasks appear once the week's schedule is **published**. If someone calls out or a shift changes, tasks not yet done move to someone else. Tasks already ticked stay as recorded.

**Teacher (My day):** a checklist for today. She presses **Mark done** (optionally with a short note, for example a concern), and the time is recorded. She can undo a tick the same day.

**You (Room tasks):**
- See today (or any day) by room: assigned to, status, who ticked it and when, notes.
- **Overdue** means more than 30 minutes past the task's time (changeable in Settings). Overdue tasks also show on **Operations**.
- Use the **Change** list on a task to hand it to someone else by hand; your choice is kept.
- **Edit routines** to change times, names, how many parts, switch tasks off, or add tasks. The routines that came with the system are **samples** (the toddler list follows your example; the infant and preschool lists are proposals). Press **Confirm** on a task, or **Confirm the whole routine** for a room, when it is right. If the office edits a task, it needs the director's confirmation again.
- At 6:30 pm on open days, the director and office get a **daily summary email**: tasks done and not done in each room, with any notes. The wording needs the director's approval first like every other email.

**Watch for:** "nobody scheduled" (no teacher in the room at that time: check the Schedule), and tasks marked "covering more than one part" (the room is short of hands).

### 3.22 Finance (director and admin only)
**Purpose:** see what the center earns and spends, week by week, without a spreadsheet. The office assistant and the teachers never see money.

**The cards (Dashboard and Finance):** Total revenue (split into state CCA, parent co-pays and private tuition), Total expenses (payroll and overheads), Net income (revenue minus all expenses including payroll), and what the enrolled children bring in per week now. Pick the period: this week, last week, this month, last month, last 6 months, this year or your own dates. Figures run up to today only.

**Revenue by child:** press **Set amounts** next to a child. Choose *Child Care Assistance* (enter the state weekly amount and the parent's co-pay) or *Private tuition* (enter the weekly tuition). Pick the date it starts. When rates change, add a new record with the new start date; older weeks keep the old amounts. Children with no amounts are flagged, because their revenue is missing from the totals.

**Expenses and overheads:** add rent, utilities, food, supplies, insurance and so on, once or repeating (weekly, monthly, yearly). Remember to add the director's own salary under "Salaries not on the time clock", because payroll below only covers people who clock in.

**Payroll:** worked out from the time clock (hours times hourly rate, overtime at time and a half after 40 hours, plus the employer-cost percentage in Settings). It is an estimate, not the Gusto total. A person without an hourly rate is flagged.

**Watch for:** revenue is what children are *expected* to bring in, not money received; and an empty overheads list makes net income look better than it is.

---

## 4. The safety rules

1. **Test mode is on until you turn it off.** In test mode every email goes only to the internal test list with the real recipient shown in the subject. You can preview ("dry run") what any family, schedule or day would receive.
2. **Wording approval:** no email is ever sent from a template you have not approved.
3. **Review for offers and rate quotes:** you release each one.
4. **Quiet hours:** nothing at night or on weekends; messages wait for the next weekday morning. Urgent staffing alerts may go out at weekends.
5. **Unsubscribe:** every family email has an unsubscribe link. A parent who replies, or whose lead you mark "Replied", stops receiving automatic follow-ups.
6. **Text messages are built but OFF** and will stay off until you approve them. A family must give recorded permission first, and the reply STOP always works.
7. **Nothing is deleted from the time clock or the audit log.** Corrections are recorded with a reason.
8. **Backups:** the system backs itself up (encrypted) so the data can be restored.

---

## 5. Going live: your checklist

| # | Task | Where |
|---|---|---|
| 1 | Sign in as director, set your password and authenticator | Sign-in |
| 2 | Check rooms, capacity and license number | Rooms and templates |
| 3 | Go through **Settings** with "needs confirmation" ticked | Settings |
| 4 | Read and **Approve** each email template (family emails in all three languages, and the daily task summary) | Rooms and templates |
| 5 | Add staff, hours, availability, pay rates | Staff |
| 6 | Enter enrolled children and their weekly schedules | Children |
| 7 | Enter training dates and upload certificates | Training |
| 8 | Add current rate sheet | Rate sheets |
| 9 | Register the clock-in tablet, create staff PINs | Time clock |
| 10 | Build and publish a first schedule | Schedule |
| 10a | Read each room's sample routine, change it to match real life, then **Confirm** it | Room tasks, Edit routines |
| 11 | With test mode on, create a test lead and watch the emails reach the test list | Leads, Email review |
| 12 | Try one Gusto import with a sample period | Time clock, Hours and pay |
| 13 | When satisfied, turn **test mode off** (routine emails begin; offers and rate quotes still wait for you) | Settings |

The payroll in the system starts fresh on the Monday after payday, 30 November 2026.

---

## 6. What the system does not do

- It does not send texts (off), take payments, or replace Brightwheel for family paperwork.
- It does not decide for you: schedules, offers, room moves and approvals are proposals until you confirm.
- It never invents data: families with missing dates are listed as "left out" of the forecast.
- It does not edit email wording from the screen yet; template wording changes are made by your developer, then you approve.

## 7. Words used

- **Block:** a 30-minute slice of the day.
- **Ratio:** children per teacher allowed (set by Iowa rules and entered per room).
- **Shortfall:** a time when the teachers required exceed the teachers available.
- **CCA:** Child Care Assistance from Iowa HHS.
- **Idempotent / never twice:** the system will not send the same email twice for the same event.
- **Test mode:** emails go only to the test list.
- **Dry run:** preview of what would be sent, without sending.

## Families, check-in and health (Phase 8)
See `docs/DEMO_PHASE_8.md` for a walk-through. Families: link guardians, create a portal link, add authorized pickups. Check-in: daily board with who is here. Health: managers only; parents can update their child's record and you review it.

## Daily care, incidents, meals and safety checks (Phase 9)
Walk-through in `docs/DEMO_PHASE_9.md`. Watch for the red notice on Incidents when a parent has not been told. Meals: rows turn red when a part of the meal is missing. Safety checks: failed items become a fix list you can assign.

## Agreements and e-sign (Phase 10)
Walk-through in `docs/DEMO_PHASE_10.md`. You approve the wording, the office drafts and sends, parents sign in the portal, and you sign last for the center.

## Invoices, payments and auto-pay (Phase 11)
Walk-through in `docs/DEMO_PHASE_11.md`. Billing is yours and the admin's only. Make draft invoices for a week, read what was skipped and why, issue them, then record checks and state payments as they arrive. Families can pay in the portal and can set up auto-pay. Watch "Payments to check" for money that arrived after an invoice was closed.
 Each child can be billed weekly or monthly (set it under "Weekly or monthly billing for each child"; run weekly and monthly invoices separately). Under "Families on auto-pay" you can turn off any family's auto-pay.
