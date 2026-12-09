<!-- Exported from the Claude doc "Rayan Academy Operations Platform: Specifications" (rev 48, 2026-11-30). Two embedded widgets were replaced by placeholders in the export. -->

# Rayan Academy Operations Platform: Specifications

Nov 30, 2026 · Hady

## 1. Overview

This system gives Rayan Academy one place to turn enquiries into enrolled families, plan teachers around real enrollment, and prove staff training is current. It replaces spreadsheets and manual emails, and works alongside Brightwheel, which stays the family communication app.

**Goals**

- Never lose a lead: every enquiry from the website or a phone call is captured, tracked and followed up automatically.
- Staff each room to the legal ratio, without paying for teachers the enrollment does not need.
- Warn early about understaffing or overstaffing, using the lead pipeline as the forecast.
- Make every staff training and certification visible, with alerts before anything expires.
- Send email now and text later, from one notification engine with templates, consent and a log.

In scope for version 1: leads and follow-up (including the link to the website's tour booking), staff roster and scheduling, staffing forecast and alerts, staff training and records tracking, labor cost, notifications in English, Spanish and Arabic, a dashboard and reports.

**Out of scope for version 1:** billing and tuition collection, daily reports and parent messaging (these stay in Brightwheel), and a parent login. Section 10 lists these as later additions.

Current picture. Rayan Academy is a licensed nonprofit childcare center in Coralville, Iowa, open 6:30 AM to 6 PM. Capacity is 58 children in three rooms. Jean (director) and Jocelyn (office assistant) track leads in an Excel sheet with 262 families since June 2025, and 28 of them (11%) enrolled. Section 15 sets out what that sheet shows and how it is imported.

**What changed in this version (director's answers, 30 November 2026)**

- Operating hours are 6:30 AM to 6 PM, not 8 AM to 5 PM, so ratios are checked across an 11.5-hour day.
- Two adults on site at all times is confirmed.
- Children aged 14 months to 2 years go to the toddler transition group, and the ratio depends on how many of them are in the room (section 2).
- Every lead status now has the director's own definition, and a family that pays privately skips "Waiting for CCA" (section 4).
- Follow-up emails go out 24 hours after a tour and again 3 days later, not 1 and 5 days.
- Templates exist in English, Spanish and Arabic from the start, and the director approves every wording.
- Pay rates and labor cost are in version 1, visible to the director, office assistant and admin.
- Staff records tracked: background and abuse registry checks, health screening, TB test and license. Insurance is not tracked.
- The existing booking form on the WordPress website stays, and the system picks up each booking as a lead.
- Open conflict: the director listed drills and inspections as compliance items in question 7, then said no to fire drill and inspection logs in question 55 (section 14).

## 2. Facility profile and ratio rules

Each room has a capacity, an age band and a legal ratio, stored as settings the director can edit. The director confirmed the capacity of 58 (infant 16, toddler 24, preschool 18). At full capacity the ratios need 4 + 4 + 2 = 10 teachers, or 12 if the whole toddler room runs at 1:4.

| Room | Capacity | Ages | Ratio (children per teacher) | Mixed-age ratio | Teachers when full |
| --- | --- | --- | --- | --- | --- |
| Infant | 16 | 6 weeks to 14 months | 1:4 | n/a | 4 |
| Toddler | 24 | 2 years to 2 years 11 months | 1:7 | 1:4 when children aged 14 months to 2 years are in the room | 4 (6 at 1:4) |
| Preschool | 18 | 3 to 5 years | 1:10 for every child | n/a | 2 |

The director named the toddler transition room as the place for children from 14 months to 2 years. Because the total is 58, the system treats it as a transition group inside the toddler room's 24 places. If it is a separate room with its own capacity, that changes the total (question 1 in section 14).

**Rules the system enforces**

1. Required teachers per room and time block = children present divided by the ratio, rounded up. Example: 15 toddlers need 3 teachers at 1:7. Blocks are 30 minutes, from 6:30 AM to 6 PM.
2. Transition children: the director said the ratio depends on how many 1-year-olds are in the room. The system offers two modes per day: the whole toddler room at 1:4 (strict, the default), or a separate transition group at 1:4 with the 2-year-olds at 1:7. The director picks the mode until Iowa HHS rules are confirmed.
3. Preschool uses 1:10 for every child from 3 to 5 years, with no age-based split.
4. Rooms combine mainly at opening and sometimes at closing. The director marks which rooms combine and when, and the combined group uses the ratio of its youngest child (assumption, to confirm).
5. At least two adults are on site at every moment, including opening and closing. The director, cook and office staff count toward this minimum, not toward a room's ratio, unless the director says otherwise.
6. No room schedules more children than its capacity, and the three rooms must add up to 58.
7. Closed days (holidays, staff days) are entered as they come up, one by one, and scheduling and forecasts skip them.
8. A maximum group size per room is still to be decided. The setting exists and is off until a value is given.
9. Unpaid breaks must never drop a room below ratio, so the scheduler places a cover for every break (section 5).

The ratio table is a starting point for the director to confirm against current Iowa HHS child care licensing rules before launch.

## 3. Users and roles

Version 1 is for staff. The first users are Jean Grauer (director) and Jocelyn (office assistant), and teachers get logins when schedules go live. Parents have no login: Brightwheel handles daily reports, messaging and paperwork, and families reach this system only through emails and the website forms.

| Role | Who | Can do | Cannot do |
| --- | --- | --- | --- |
| Admin / owner | Board leadership | Everything: settings, users, all records, pay and labor cost | Nothing is hidden |
| Director | Jean Grauer | Manage leads, build and approve schedules, manage staff, training and pay records, edit room settings, approve email wording | Change system-level settings and users |
| Office assistant | Jocelyn | Add and update leads, add notes, tick paperwork, send follow-ups, build and approve schedules, see pay and labor cost | Edit room ratios or system settings, publish email wording without the director's approval |
| Lead teacher, assistant teacher, floater | Teaching staff | See own schedule, confirm shifts, swap shifts, request time off, see own training status | See other people's pay, edit leads or other schedules |
| Substitute | Future pool of cover staff | Same as teaching staff; listed as available cover for call-outs | Same as teaching staff |
| Cook | Kitchen staff | See own schedule | Everything else |
| Parent | Families | Not in version 1 | Not in version 1 |

Pay rates and labor cost are visible only to the director, office assistant and admin, as the director asked. Every change to a lead, a schedule or a training record is logged with the user and time. Children's personal details stay minimal (name, birth date, room, attendance pattern), with health and enrollment records kept in Brightwheel.

## 4. Module 1: Leads management and follow-up

Every enquiry becomes a lead with a status, an owner and a next action, and the system sends the right email when the status changes. Staff see all leads on a pipeline board (one column per status) and in a searchable list. The system replaces the Excel follow-up tracker the director and office assistant use today.

**Capturing leads**

- Website: the lead form on the WordPress site posts straight into the system.
- Tour booking: families already book a 30-minute tour through the appointment form on the website, choosing a slot between 9 AM and 5 PM. The director gets that booking by email and on her calendar. In version 1 the system picks up each booking (by webhook or by reading the notification email, depending on the booking plugin) and creates or updates the lead as "Tour scheduled".
- Phone calls, Google Business Profile messages, referrals and walk-ins: Jean or Jocelyn adds the lead with a quick-add form in under a minute.
- Listing sites seen in the tracker (Care.com, Daycare.com, Winnie, Facebook) are recorded as the lead source.
- Each lead stores parent name, email and phone, preferred contact method, child name and birth date, program requested, schedule needed (full-time, or part-time days and hours), start date wanted, source, language (English, Spanish or Arabic), whether the family uses Child Care Assistance (CCA), the 5% discount flag the tracker already has, and the assigned team member.
- The system suggests the room from the child's birth date and warns about a duplicate email or phone number (26 repeated emails exist in the tracker today).

**Statuses and who changes them**

The director defined each status as follows. The director and office assistant may change statuses (assumption, to confirm).

| Status | Meaning |
| --- | --- |
| New | Enquiry received, no tour booked yet (my addition; the tracker calls it "Inquired") |
| Tour scheduled | The family booked a tour through the website appointment tool and confirmed it |
| Toured | The family came to the center and toured with the director |
| Interested | The family toured and is ready to enroll |
| Pending paperwork | The director sent the enrollment paperwork through Brightwheel and the family has not finished it |
| Waiting for CCA | The family finished everything, but HHS has not yet approved their Child Care Assistance. Applies only to CCA families |
| Active | The family toured, showed interest, completed everything, paid the fees and is attending |
| Waitlist | The family wants to start later, or no spot or teacher cover is available yet |
| Not enrolled | The family chose another program, with a reason (below) |

Families who pay privately skip "Waiting for CCA": they start once registration and tuition are paid and all paperwork is uploaded. Staff tick "registration and tuition paid" by hand, because billing stays outside this system.

Reasons for "Not enrolled": price, hours, location, chose elsewhere (the director's four), plus no response, no longer needed and other, which the tracker already uses. A tour that nobody attends is recorded as a no-show on the tour, and the lead stays open (the tracker shows 4 no-shows).

**Automated follow-up (email first)**

| When this happens | Message sent | Timing |
| --- | --- | --- |
| Lead created | Thank-you with next steps and a tour link; task for the office to call | Immediately; call within 1 business day |
| Tour scheduled | Confirmation, then a reminder | At booking; 24 hours before |
| Tour no-show | Friendly note offering a new time | Next morning |
| Toured | Follow-up asking whether the family has any questions, then a second follow-up with the rate sheet | 24 hours after the tour; 3 days after the first if no reply |
| Interested | Next-step email: how to enroll and available start dates | On status change |
| Pending paperwork | The list of paperwork still missing | On status change; repeat every 3 days until complete; alert the director after 10 days |
| Waiting for CCA | Explains what happens while HHS reviews, and that the family should tell us when approved | On status change; check-in every 7 days |
| Active | Welcome email with start date, first-day details and what to bring | On status change |
| Waitlist | Confirmation that the family is on the list | On status change; check-in every 30 days |
| Not enrolled | No more automatic emails; reason recorded | On status change |

The director set the first two Toured timings (24 hours, then 3 days). The other timings are starting values the director can change. Automation stops the moment a parent replies or unsubscribes, and a message is never sent twice for the same status. Nothing is sent at night or on weekends: messages wait for the next weekday morning.

**Templates.** None exist yet. I draft the full set in English, Spanish and Arabic, the director edits and approves each one, and nothing goes live until she does. After approval, any edit to a template needs her approval again.

**Paperwork checklist.** Every lead has the six items the director listed: vaccination record, enrollment form, physical form, permission form, allergy form and parent handbook acknowledgment. All six are completed by the family inside Brightwheel, so emails give no submission steps, only the list of what is still missing. The director or office assistant opens Brightwheel, ticks what has arrived, and the system reminds the family about the rest. The system stores only done or not done, never the content of a form.

**Rate sheets and discounts.** The system keeps the current rate sheet, including the six-month discount, with its start date, and quotes it in the Toured email. Rates are valid for six months, so the system reminds the team two weeks before the end and again on the last day, to decide the new rates. The director will send the current rate sheets.

**Waitlist.** There is none today, and the director left the design to us. Version 1 keeps an ordered list per room (oldest first, director can reorder) and a button that emails the next family when a spot opens. Automatic offers come later (section 10).

**Notes.** Any team member can add a note to a lead. Notes appear in one shared timeline with author and time, are visible to everyone with lead access, and can mention a colleague to create a task for them. Status changes, emails sent and replies appear in the same timeline.

## 5. Module 2: Staff scheduling

The system drafts the weekly and daily schedule from the children's attendance patterns and each teacher's availability, the director or office assistant adjusts and approves it, and only then does each teacher get an email with their own schedule. Schedules are published weekly.

**Inputs**

- Staff roster: name, contact details, role (director, lead teacher, assistant teacher, floater, substitute, office, cook or other), full-time or part-time, usual weekly hours, room and pay rate. The director will upload the roster after the system is built, so the system needs a fast staff entry form.
- No qualification limits who may work in a room, so any teacher can be placed in any room. During a day a teacher stays in one room, and every room needs a lead teacher on shift.
- Availability: captured at the interview and stored as a weekly pattern. When it changes, the staff member sends a change request in the system and the director or office assistant approves it. One-off time off uses the same request.
- Children: each child's name, birth date, room and enrolled schedule. Attendance is fixed, so the system plans from the enrolled schedule, not from Brightwheel sign-ins. Full-time is 5 days a week. Part-time is fewer than 5 days, and some children attend part of a day (for example 8 AM to 12 PM). The children list is entered once the system is ready, by hand, using the Brightwheel export as a reference.

**Shift and hour rules**

| Rule | Value |
| --- | --- |
| Operating hours | 6:30 AM to 6 PM |
| Shift types | Opening, middle, closing |
| Full-time shift | 8 hours, sometimes different |
| Weekly hours | Maximum 40 per person, so no scheduled overtime; part-time target 20 |
| Breaks | Longer than 20 minutes is unpaid; the solver covers every break so the room stays in ratio |
| Minimum adults | 2 on site at all times |
| Fixed positions | Director, cook and office are shown on the schedule but not counted toward ratios |

**How the draft is built**

1. For every 30-minute block of every open day, the system counts the children expected and applies the room's ratio from section 2 to get the teachers required. Combined rooms at opening and closing use the combined rule.
2. A scheduling solver assigns staff to blocks to meet every requirement, using only available hours, within each person's weekly maximum, with a lead teacher in each room and breaks covered.
3. It prefers consistency: the same teacher in the same room and similar hours week to week.
4. It checks that every block has an adult with current CPR and first aid (section 7), and warns when the only certified adult in a room has an expired certificate.
5. Anything it cannot fill is shown as a gap with the names of people who could cover it.

The solver is deterministic code, so the same inputs always give the same schedule and every rule can be explained. Claude is used only to write a plain-language summary of why a gap exists and what the options are.

**Approval and notification**

| Step | What happens |
| --- | --- |
| Draft | System proposes the week; the director or office assistant sees it as a grid by room and by person |
| Edit | Drag shifts, with live warnings for ratio, hours and availability conflicts |
| Approve | Director or office assistant approves; the schedule locks and is published |
| Notify | Each staff member gets an email with their daily and weekly schedule and a calendar file (.ics) on the next weekday morning, never at night or on a weekend |
| Confirm | Staff confirm their schedule; unconfirmed ones appear on the approver's list |
| Swap | A staff member proposes a shift swap to a colleague; once the colleague accepts, the director or office assistant approves it (approval step assumed, to confirm) and both are re-notified |
| Change | A later change re-notifies only the people it affects, with what changed |

**Time off and call-outs.** Today the director decides each call-out case by case, and there are no substitutes. The roster already has a substitute role, so a pool can be added later without changes. Until then, when someone calls out the system lists available staff who stay under 40 hours, ranked by hours already worked that week.

**Labor cost.** Each person has a pay rate. The schedule shows the paid hours (unpaid breaks removed) and the cost of the week, visible to the director, office assistant and admin only.

**Views and exports.** Weekly grid by room and by person, a daily sign-in sheet for the front desk, and a printable PDF for the staff room.

## 6. Module 3: Staffing forecast and alerts

The system looks 12 weeks ahead, turns enrolled children and the lead pipeline into expected enrollment per room, converts that into teacher hours, and compares it with the staff you have. It then tells you whether to hire, hold or reduce hours. The forecast starts working once the children list is entered.

**How the forecast works**

1. Start from enrolled children and their fixed schedules.
2. Add each lead in the pipeline, weighted by how likely it is to enroll and placed on its expected start date. Starting weights are editable: Pending paperwork 80%, Waiting for CCA 60%, Interested 40%, Toured 25%. The director could not say how many toured families enroll or how long it takes, and the tracker cannot show it (section 15), so these are guesses until the system has its own history.
3. Subtract known departures, and move children between rooms as they age out. The director has not decided when a child moves up (set age, set date each year, or her decision), so the system suggests a date from the child's age and the director confirms each move.
4. Apply seasonal patterns: slower May to June, busier July to September and again December to January. The factors are editable.
5. Show three scenarios: confirmed only, expected, and optimistic.

**What it tells you**

- Understaffing risk: any room and time block where required teachers exceed available teachers. Hiring takes about three weeks (1 to 2 weeks to recruit, then 1 week of training and paperwork), so a shortfall starting within 3 weeks is marked urgent.
- Overstaffing risk: scheduled hours more than 15% above what the forecast requires for 2 weeks or more, with the estimated cost of the excess hours.
- Hiring recommendation: a concrete need, for example "Toddler room needs 1 part-time assistant, Monday to Thursday 12 PM to 5 PM, from January 12 in the expected scenario."
- Reduce options, limited to the three the director accepts: shorter shifts, moving a teacher to another room for part of the week, and unpaid time off.

The director wants to be told immediately. Understaffing and overstaffing alerts therefore go out by email to the director and office assistant the moment the forecast detects them, and also appear on the dashboard and in a weekly digest every Monday morning. Thresholds and weights are settings. The alert email is the one message exempt from weekend quiet hours when a shortfall is urgent (assumption, to confirm).

**Metrics on the dashboard**

| Metric | Why it matters |
| --- | --- |
| Occupancy by room, as a percent of capacity | Shows how far below capacity each room is |
| Children per teacher against the ratio, by room and time | Proves ratio compliance and shows slack |
| Teacher hours needed, scheduled and available | Shows the gap in full-time equivalents |
| Labor hours and labor cost per enrolled child | Tracks efficiency as enrollment grows |
| Leads by status, conversion rate and days to enroll | Measures the funnel that drives the forecast |
| Leads by source (website, Google, phone, referral, listing sites) | Shows which channel earns enrollments |
| Time to first response and tour no-show rate | Shows whether follow-up is fast enough |

At low occupancy the minimum of two adults on site often matters more than the ratio, so the forecast reports minimum safe staffing as its own line.

## 7. Module 4: Staff training and compliance

Each staff member has a record that shows what is current, what expires soon and what is missing, and the system warns before anything lapses. The director has not yet said which trainings each role needs or how often each renews (question 50 was left blank), so the list below is the starting set. She confirms it against current Iowa HHS licensing rules before launch.

**Trainings**

| Training | Who needs it | Renewal | Notes |
| --- | --- | --- | --- |
| Pediatric CPR | All teaching staff | Set by provider, usually every 2 years | Certificate uploaded |
| AED | All teaching staff | Set by provider | Often taught with CPR |
| Pediatric first aid | All teaching staff | Set by provider |  |
| Child abuse and mandated reporter | All staff | Per Iowa requirement |  |
| Safety training (health and safety, emergency procedures) | All staff | Annual |  |
| Safe sleep and infant care | Infant room staff | Annual |  |
| Medication administration | Staff who give medication | Per requirement |  |
| Orientation for new hires | New staff | Due within a set number of days of start | Deadline counted from start date; onboarding takes about one week |
| Annual professional development hours | Teaching staff | Yearly total | Hours added up per person |

**Other staff records with dates**

The same alert engine tracks these, as the director asked. Insurance is not tracked.

| Record | What is stored |
| --- | --- |
| Background check | Date cleared, renewal date |
| Child abuse registry check | Date cleared, renewal date |
| Health screening | Date, renewal date |
| TB test | Date, renewal date |
| License (where a role has one) | Number, issue and expiry dates |

The director can add, rename or remove training and record types, and set who each applies to. For each person and item the system stores completion date, provider, certificate file, expiry date (calculated) and status. Certificates and records are uploaded after launch, so the system needs a certificate upload on each record.

**Statuses and alerts**

- Current: valid with more than 60 days left.
- Expiring soon: emails to the staff member and the director at 60, 30 and 7 days before expiry.
- Expired or missing: red flag on the dashboard, a daily reminder to the staff member, and a note to the director.
- Scheduling link: confirmed by the director. When the only adult with current CPR or first aid in a room is expired, the scheduler warns before the schedule is approved.

**Not tracked in version 1.** Fire drill logs and inspection records, because the director answered no in question 55. Question 7 listed drills, inspections and postings as items to track, which conflicts with that answer (section 14). The licensing binder stays in section 10 as an option.

**Views.** A compliance matrix of staff against trainings with color status, a per-person profile, and a one-click export for a licensing visit.

## 8. Notification engine: email first, text later

All messages, to parents and to staff, go through one engine. Modules ask it to send a template to a person; the engine decides whether, when and how.

**Channels and switches**

- **Email is on first.** Text messaging is built in but stays off until you switch it on, per message type and for all messages.
- **Test mode.** While testing, every message goes only to an approved list of internal addresses, with the intended recipient shown in the subject. Real families receive nothing until the director turns test mode off.
- **Preview and dry run.** The director can see exactly what would be sent for any lead or schedule, and for a whole day, before it is sent.

**Templates.** Each message is a template with merge fields (parent name, child name, tour date, missing documents, schedule). The director edits them in the system, sees a live preview, and every edit is versioned. Every template exists in English, Spanish and Arabic from the start, each lead and staff member has a language setting, and the director approves each wording before it goes live.

**Rules built in**

- Email is sent from support@rayanacademy.net and admission@rayanacademy.net, with sender authentication (SPF, DKIM, DMARC) set up on the rayanacademy.net domain so messages reach inboxes rather than spam. The director will share the domain details later, and we assume admission@ is used for families and support@ for staff messages (to confirm). Replies go to the office mailbox.
- Every marketing-style email has an unsubscribe link; a reply or unsubscribe stops automation for that lead.
- Texting requires a recorded opt-in from the parent, honors STOP, and sends only within set hours. US business texting needs carrier registration, which takes some days, so it should be started early.
- No health information and no sensitive child details are sent by email or text, only names, dates, and links to Brightwheel.
- Messages are queued, rate-limited and retried, and never sent twice for the same event. Quiet hours: nothing is sent at night or on weekends, so messages wait for the next weekday morning (exact hours to confirm).

**Message log.** Every message is stored with recipient, template, time, delivery status (sent, delivered, bounced) and the lead or staff record it belongs to. It appears in that record's timeline, so the team can see what a family has already been told.

## 9. Working alongside Brightwheel

Brightwheel stays the place where families get daily reports, messages and submit paperwork. This system does not replace it; it handles what sits before and around it, which is the lead funnel, staffing and training. The one gap is how information moves between the two.

| Option | What it means | Effort | Recommendation |
| --- | --- | --- | --- |
| A. Keep separate, link by instruction | Emails tell parents what to submit in Brightwheel; staff tick the paperwork checklist by hand | Low | Use in version 1 |
| B. Scheduled file import | Export the child and enrollment list from Brightwheel and import it here on a schedule, so the children list and schedules stay current | Low to medium | Use in version 1 (export confirmed) |
| C. Official integration | Direct connection if Brightwheel gives Rayan Academy API or partner access | Medium | Not available on the current plan; revisit only if Brightwheel offers it |
| D. Automating the Brightwheel website | A script that clicks through the Brightwheel site | High, fragile | Do not do this: it may breach their terms and breaks whenever the site changes |

The director confirmed that Brightwheel can export the children and enrollment list, that the current plan includes no API access, and that she and the office assistant both administer it. Options A and B are therefore the plan: the system works fully with A, and B removes double entry of the children list.

The main risk is the children list living in two places. Brightwheel is treated as the source of truth for enrolled children, and this system only reads from it.

## 10. Recommended additions

These go beyond your list. Priority means: V1 is included in the first release, Next is the following release, Later is optional. Items the director asked for that are now part of the core modules (staff record tracking, labor cost, three-language templates) are no longer listed here.

| Addition | What it gives you | Priority |
| --- | --- | --- |
| Openings view by room and start date | Staff answer "when is the next infant spot?" instantly, and emails quote real availability | V1 |
| Room transition planner | Shows which children age up (infant to toddler, toddler transition group to toddler, preschool to kindergarten) and when; feeds the forecast | V1 |
| Weekly director digest email | Monday summary: new leads, tours, open paperwork, alerts, expiring training | V1 |
| Website booking connection | Each tour booked on the existing WordPress form becomes a lead and starts the follow-up | V1 |
| Rate sheet and six-month reminder | Emails quote the current rates, and the team is reminded when the six-month rates end | V1 |
| Tour no-show recovery email | The tracker shows 4 no-shows; a next-morning note offers a new time | V1 |
| Fast lead entry and duplicate check | The team enters leads by hand, and the system warns about repeated emails or phones (section 15) | V1 |
| Waitlist with automatic spot offers | When a spot opens, the next family on the list is notified automatically (version 1 has the list and a manual offer button) | Next |
| Substitute and call-out board | Message qualified substitutes when a teacher is absent; the director wants this once she has a substitute pool | Next |
| Calendar sync for tours | Tours and approved schedules appear in the director's calendar (which calendar app is still to confirm) | Next |
| Child Care Assistance tracking | Authorization dates, renewals and reminders per family; today the director checks approval in the DHS portal | Next |
| Revenue forecast | Expected tuition from enrolled children and the weighted pipeline, using your rate sheet | Next |
| Live ratio check for today | Real-time alert if a room drops below the legal ratio | Next |
| Licensing and inspection binder | Fire drill log, required postings and one-click export for visits; the director said no for now (question 55) | Later |
| AI-drafted replies | Claude drafts a personal reply to a parent's question for staff to review and send | Later |
| Two-way text inbox for leads | Handle parent texts in one shared inbox | Later, after text is enabled |
| Parent portal and online forms | Parents see their own status and submit forms | Later |
| Staff time clock and payroll export | Hours worked against hours scheduled | Later |
| Board and nonprofit calendar | Meeting dates, resolutions, annual filings and grant deadlines | Later |

The first seven rows cost little and make the core modules noticeably better. I recommend including them in version 1.

## 11. Data model overview

These are the main records the database holds. The build prompt turns them into a full schema with relationships and rules.

| Record | Key fields | Used by |
| --- | --- | --- |
| Lead | Parent contacts, preferred contact method, language, child name and birth date, program requested, status, source, start date, schedule needed, CCA flag, 5% discount flag, lost reason, owner, last contact, next action date | Leads, forecast |
| Tour | Lead, date and time, source (website booking or manual), outcome (attended, no-show, cancelled) | Leads, forecast |
| Lead note and task | Text, author, time, mentioned person, due date, done | Leads |
| Paperwork item | Lead, one of the six items, status, date received | Leads |
| Waitlist entry | Lead, room, date added, position, offer sent | Leads |
| Rate sheet | Rates by room and full or part time, six-month discount, start date, end date | Leads, notifications |
| Room | Name, capacity, age range, ratio, mixed-age ratio, mixed-age mode | Scheduling, forecast |
| Room combination | Rooms combined, days, start and end time | Scheduling |
| Closed day | Date, reason | Scheduling, forecast |
| Child | Name, birth date, room, days and hours attending, start and end date | Scheduling, forecast |
| Staff member | Name, role, full or part time, weekly hours, maximum 40, room, pay rate, language, start date | Scheduling, training |
| Availability and time-off request | Staff, weekday pattern, exceptions, request status, approver | Scheduling |
| Shift and schedule week | Staff, room, date, start and end, break, status (draft, approved, published), confirmed | Scheduling |
| Shift swap | Two staff, shifts, status, approver | Scheduling |
| Training type and staff record type | Name, who needs it, renewal period | Training |
| Training or staff record | Staff, type, completion date, expiry date, certificate file | Training |
| Message template | Name, channel, language, subject and body with merge fields, version, approved by and when | Notifications |
| Message log | Recipient, template, channel, time, delivery status | Notifications |
| Alert | Type, room or person, severity, date raised, resolved | Staffing, training |
| Setting | Ratios, thresholds, pipeline weights, quiet hours, test mode | All |
| User and audit entry | Login, role, who changed what and when | All |

## 12. Technical architecture, security and privacy

One web application and one database serve all four modules. A background worker sends the follow-up emails, runs the daily checks and builds the forecast, so nothing depends on someone being logged in.

&#91;embedded content: architecture · 3 groups, 9 components\]

Staff and the website's lead form use one web app and server; the worker reads the same database and sends email, text and Claude requests, and Brightwheel's exported file flows in.

**Recommended stack**

| Layer | Choice | Why |
| --- | --- | --- |
| Web app | React with TypeScript, mobile-friendly | Teachers check schedules on a phone |
| Server | Python with FastAPI | Clean APIs, and strong libraries for scheduling and email |
| Database | PostgreSQL | Reliable, relational data with history |
| Background jobs | Celery or RQ with Redis | Timed follow-ups, reminders, daily and weekly checks |
| Scheduling solver | Google OR-Tools (CP-SAT) | Finds a schedule that meets every ratio and availability rule |
| Email | Amazon SES or Postmark | Good delivery and delivery tracking |
| Text (later) | Twilio | Carrier registration, opt-out handling and logs |
| Files | S3-compatible storage | Training certificates and uploads |
| Hosting | Managed cloud in the United States, one small production setup and one test setup | Low running cost, simple to maintain |
| AI | Claude via the Anthropic API, optional | Plain-language summaries and drafted replies only; never makes scheduling or ratio decisions |

**Security and privacy**

- Role-based access as in section 3, with two-step sign-in required for the owner, director and office staff.
- Encryption in transit and at rest; daily backups with a tested restore.
- Minimal data about children, and no health information, which stays in Brightwheel.
- A full audit log of who changed what, and staff pay data visible only to the director, office assistant and admin.
- Nothing sent to the AI provider that identifies a child; drafted replies use first names and lead details only, and staff review before sending.
- Retention rules for lead and staff records set after checking Iowa HHS record requirements.
- Staging environment with test mode on, so no real family or teacher is contacted by a test.

## 13. Phased delivery plan

The system is built in five phases, each ending at a gate you can test with real data before the next begins. Leads come first because they bring in revenue, and training comes before scheduling because it is the quickest compliance win and the staff roster is shared by both.

&#91;embedded content: roadmap · 5 phases, 5 gates\]

Each gate is a test with real data that you approve before the next phase starts.

The minimum useful release (the MVP) is Phases 1 and 2: every lead tracked and followed up by email, and every staff training visible with alerts. Phase 3 adds scheduling, Phase 4 the forecast and staffing alerts, and Phase 5 text messaging and the extras from section 10.

Each phase is built with Claude Code from a build prompt written from this document, with automated tests, a test environment and a short demo before you approve it.

**Loading your data.** The team will enter the staff roster, the children list, the leads and the training records by hand once the system is built, so there is no spreadsheet import. Each phase therefore needs fast entry forms, with certificates uploaded as files.

## 14. Open questions and assumptions

The director answered most of the 66 questions. These items are still open, and each has a default so the build can start.

**Please confirm before the related phase**

| Open item | Default the build uses until you answer |
| --- | --- |
| Required trainings per role and renewal periods (question 50, blank) | The starting list in section 7; confirm before Phase 2 |
| Is the toddler transition room a separate room with its own capacity, and how many 1-year-olds put the toddler room at 1:4? | A transition group inside the toddler room's 24 places; the whole room at 1:4 whenever any child is in it |
| When rooms combine at opening and closing: which hours, and which ratio? | The ratio of the youngest child present |
| When does a child move to the next room (question 13)? | System suggests a date from age; director confirms each move |
| Maximum group size per room (question 9) | Off |
| Monthly budget and existing accounts such as Google Workspace or Microsoft 365 (question 64, blank) | Small managed cloud setup in the United States; cost estimate before the build |
| Integrations: payroll, accounting, calendar (question 65, blank) | None in version 1; which calendar receives the tours? |
| Which booking plugin runs the WordPress appointment form, and who can edit the site? | Needed to connect tours in Phase 1 |
| Domain and sender details for support@ and admission@ rayanacademy.net (question 56), logo and signature (question 60) | Shared later; test mode until then |
| Exact quiet hours, and may an urgent staffing alert bypass them? | Weekdays only, daytime; urgent staffing alerts allowed |
| Who may change a lead status, and who approves shift swaps? | Director and office assistant |
| Is MailSuite (named in the tracker's email sheet) still used, and does this system replace it? | Imported as a contact list only |
| Current rate sheets and the date the six-month rates started | Director to send |
| Text messaging start date and consent (question 58) | Later; off |

**Inconsistencies flagged**

- Drills and inspections: question 7 lists drills, inspections and postings to track, and question 55 says no to fire drill logs and inspection records. Version 1 tracks neither until you decide.
- Moving between rooms: question 39 says teachers do not move between rooms, and question 49 accepts moving between rooms when overstaffed. The system schedules one room per teacher per day and offers a move only as an overstaffing option.
- Hours against enrollment: the center is open 6:30 AM to 6 PM, but families have mostly dropped off at 8 and left by 5. Two adults on site for 11.5 hours is 23 adult-hours a day, about 115 a week or close to 3 full-time staff before any ratio applies. Confirm that early and late cover is needed even when few children are present.
- Alerts "immediately": question 45 asks for immediate warnings, and question 59 asks to avoid nights and weekends. Treated as: staffing alerts go at once on weekdays, and urgent ones may break the weekend rule.
- Capacity: the earlier figure of 59 is settled at 58 (question 1).

**Assumptions I used**

- Central time; templates in English, Spanish and Arabic; 10 to 25 staff, until the roster is uploaded.
- Jean Grauer and Jocelyn are the only users at first, and either can approve a schedule or a template change.
- Staff use the system from a phone as well as a computer.
- Brightwheel remains the record for enrolled children, paperwork content and family communication.
- The director, cook and office staff count toward the two-adult minimum but not toward room ratios.
- Ratios and training requirements are settings checked against Iowa HHS rules by the director, not legal advice from this document.

## 15. Existing follow-up tracker: findings and import plan

The Excel tracker holds 262 leads (one from June 2025, the rest from February 2026 to 20 November 2026) and a second sheet of 76 email addresses. Four findings shape the design.

**What the tracker shows**

| Finding | Number | What it means for the system |
| --- | --- | --- |
| Families who enrolled | 28 of 262 (11%) | The baseline the forecast and funnel report start from |
| Families marked "Enrolled Elsewhere" | 161 of 262 (61%) | The biggest loss; the reason sits only in free-text notes (price comes up often), so the new lost-reason field matters |
| Leads with no source recorded | 94 (36%) | Source becomes a required field |
| Leads with no child birth date | 126 (48%) | The room cannot be suggested; birth date becomes required for tours |
| Leads with no program recorded | 63 (24%) | Program becomes a required choice |
| Repeated email addresses | 26 | Duplicate warning on entry |
| Ways the status is written | 12 spellings for 8 meanings | A fixed status list with a drop-down |

**Where leads come from, and what became of them**

| Source | Leads | Enrolled |
| --- | --- | --- |
| Website and online search | 75 | 7 |
| Care.com | 35 | 1 |
| Facebook and social | 17 | 2 |
| Google (search and reviews) | 13 | 1 |
| Daycare.com | 12 | 0 |
| Winnie | 6 | 0 |
| Referral | 5 | 4 |
| Other (phone, email, Yelp, CCA) | 5 | 0 |
| Not recorded | 94 | 13 |

Referrals enrolled 4 of 5, while Care.com and Daycare.com together enrolled 1 of 47. Counts are small and the source is missing for a third of leads, so treat this as a direction, not a verdict. The dashboard will report it properly once source is required.

**What families ask for.** Program requested, where recorded: infant 71, transition 41, preschool 36, toddler 28, school-age, summer or drop-in 17 (some families list more than one), and 63 blank. Transition demand is nearly as large as toddler demand, which supports giving the 14-month-to-2-year group its own planning (section 2). Inquiries peaked in July 2026 (40), then August (33), October (25) and June (22).

**The tracker cannot show tour-to-enrollment.** Families who toured and then enrolled elsewhere are marked "Enrolled Elsewhere", with no tour date. The new system records each tour as its own record, so the forecast weights improve with real data.

**Mapping for manual entry (Phase 1)**

| Tracker value | Becomes |
| --- | --- |
| Inquired, blank status | New |
| Scheduled | Tour scheduled |
| Toured | Toured (the director reviews which are ready to move to Interested) |
| Enrolled | Active |
| Enrolled Elsewhere | Not enrolled, reason "chose elsewhere" (price noted in the free text is flagged for review) |
| No Show, no-show for visit | New, with a no-show recorded on the tour |
| Unable to Contact | Not enrolled, reason "no response" |
| No longer needed | Not enrolled, reason "no longer needed" |

The 5% discount flag (42 leads), notes and last contact date come across as they are, and the free-text notes become each lead's first note. Each lead has a "history only" switch. Leads copied in from the tracker are marked history only, so no automatic email goes to those 262 families, and automation starts only from status changes made after entry. The 76 addresses on the email sheet are not carried over.


---
## Addendum, 9 December 2026: what was built after this document
The build went beyond the five phases described in section 13. Phases 7 to 11 were added at the president's request after the Odoo menu review: finance, parent portal with check-in and health records, incidents and daily care with CACFP meals, safety audits, enrollment agreements with e-sign, and invoices, payments and auto-pay with Stripe-hosted pages in test mode. Details and decisions are in `docs/PHASE_7_PLAN.md` to `docs/PHASE_11_PLAN.md`, `docs/BUILD_PROMPT_ADDENDUM.md` and `docs/ASSUMPTIONS.md`. Where this document and those files differ, the newer files win.
