# Phase 8: parent portal, daily attendance, health records, infant primary caregivers

Requested by the president on 2026-12-09. This changes the original v1 scope (BUILD_PROMPT.md listed parent login, billing and daily reports as out of scope). The change is recorded in `docs/BUILD_PROMPT_ADDENDUM.md`.

## Roadmap (one phase at a time, stop for approval after each)
- **Phase 8 (this one):** parent accounts and portal, check-in and pickup board with actual attendance, health records, infant primary caregivers.
- **Phase 9:** incident and safety reports, daily care reports and CACFP meal counts (with parent daily updates and two-way messages), quality and safety audits.
- **Phase 10:** enrollment contracts with built-in e-signature.
- **Phase 11:** tuition and subsidy invoices, payments received, Stripe (hosted pages, test mode first) and auto-pay.

Phase 7 (finance) is still waiting for approval and is untouched.

## Decisions (president, 2026-12-09)
- Parents get a **portal with login** (not just email links): they see their children, check in and out, and later see daily updates, messages, contracts and invoices.
- Stripe stays hosted by Stripe, test mode only, no card numbers in our system (Phase 11).
- Contracts are signed inside the app (Phase 10).

## What Phase 8 does
1. **Parents and guardians.** A guardian record (name, email, phone, language) is linked to one or more children with a relationship, "primary contact" and "may pick up" flags. Staff can also list **authorized pickup people** who have no login. Staff can create a portal account for a guardian; the system gives a one-time set-password link (valid for a setting, default 7 days, single use).
2. **Check-in and pickup board.** Per room, who is expected today (from the fixed schedule), who is here, who has left, who is absent. Teachers and the office check children in and out, record who dropped off and who picked up, and mark absences. A pickup must be a guardian marked "may pick up" or a listed authorized person; anyone else needs a manager and a written reason. A manager can void a mistaken entry with a reason. Children still checked in from an earlier day are flagged.
3. **Parent check-in and check-out** in the portal (a setting can turn it off). Only for the parent's own children, only if the guardian may pick up for check-out.
4. **Health records.** Allergies, medications, conditions, diet, physician, last physical, immunizations and special instructions, per child. Managers see everything. Teachers see only the safety alert (allergies, diet, medication yes or no) for children in the room. Parents see and update their own child's record; a parent's edit is marked "needs staff review". Overdue physicals and incomplete immunizations are listed for the director.
5. **Infant primary caregivers.** Each child in the infant room should have one primary caregiver (a teacher) and optional backups, with dates. Children without one are listed on the Health tab and as an alert.
6. **Operations** shows children actually here now next to children expected.

## Rules
- Health details are never written to logs, emails, text messages or audit values. The audit log records who viewed or changed a record and which fields changed, never the values.
- A parent can reach only the `/api/parent` routes (and sign-in, password and sign-out). Every other route refuses parent sessions. A test calls every route as a parent to prove it.
- A parent can only ever see children linked to their own guardian record.
- Times use the center time zone setting. Records are voided, never deleted.
- Numbers (invite days, physical validity months, which room needs a primary caregiver, parent check-in on or off) are settings.

## Tests
Attendance flows and edge cases, pickup authorization, parent isolation, a sweep of every route as a parent, invite token single use and expiry, health privacy (audit and responses by role), caregiver rules, plus Playwright smoke and accessibility scans for the board and portal.

## Not in scope (later phases)
Daily reports, messages, incidents, contracts, invoices, payments, emailed portal invitations (the link is handed over by staff in this phase), photo upload, and changing the scheduling solver to prefer primary caregivers.

Stop for approval at the end of the phase.
