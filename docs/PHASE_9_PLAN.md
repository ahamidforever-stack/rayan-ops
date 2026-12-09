# Phase 9 plan: incidents, daily care, CACFP, parent updates, safety audits

Roadmap: Phase 8 families and attendance (done), **Phase 9 (this)**, Phase 10 contracts and e-sign, Phase 11 invoices, payments, Stripe and auto-pay.

## Scope
1. **Incident and safety reports.** Any floor staff files a report for one child (type, seriousness, what happened, what was done, medical attention). The system tracks whether the parent was told and flags it when it takes longer than the setting `incident_notify_minutes`. The parent sees a report only after staff share it; they confirm they read it. Managers close reports once the parent has been told. Reports are voided, never deleted.
2. **Daily care.** Teachers add entries (nap, diaper, potty, bottle, meal eaten, activity, mood, note) for children who are checked in, then send the day to the family. After sending, the day is locked.
3. **CACFP meal records.** The cook or teachers record each meal per room: what was served, which parts (milk, fruit or vegetable, grain, protein) and how many children. Incomplete meals are flagged against the pattern in the setting `cacfp_pattern`. Managers get monthly totals. This is a planning aid, not a claim form.
4. **Parent updates and messages.** The portal shows sent daily reports, shared incidents and a two-way message thread per child. Emails only say "there is something new"; they never carry the text.
5. **Quality and safety audits.** Reusable checklists (daily, weekly, monthly, quarterly) with four sample lists the director edits. A failed item needs a note and creates a "thing to fix" that can be assigned and closed.

6. **Room-wide shortcut.** Tick several children on the Daily care list and add one entry (a nap, a snack, a mood) to all of them. Children who are not checked in, or whose day is already sent, are skipped and named.
7. **Photos.** A teacher adds a photo of one child to the day, only when the family has agreed (a per-child permission the office or the parent can turn on or off). Each photo is re-encoded as a plain JPEG and shrunk, which removes camera data such as location. Up to `photo_max_per_child_day` (10) per child per day; JPEG, PNG or WebP up to 6 MB. Parents see a photo only after the day is sent, and only their own child's.

## Rules
- Report text, messages and care notes never go to the audit trail, logs or emails (field names only).
- A parent sees only their own linked children; another family's child answers "not found". A test calls the staff routes as a parent.
- Roles: floor staff (admin, director, office, teacher, substitute) use all of it. The **cook** can only record meals. Managers edit checklists, close or void incidents, assign fixes and see CACFP totals.
- Numbers live in settings: `incident_notify_minutes`, `cacfp_meals`, `cacfp_pattern`, `parent_message_max_per_day`.
- New email templates start unapproved: `parent_daily_update`, `parent_new_message`, `parent_incident_notice` (English, Spanish, Arabic; the director approves each, a native speaker should review Spanish and Arabic).

## Not in this phase
Videos, staff-to-staff chat, message attachments, state licensing report forms, official CACFP claim forms, infant meal pattern checks (infant feeding is recorded as care entries), push notifications, text-message alerts for incidents.
