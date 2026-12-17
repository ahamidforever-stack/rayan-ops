# Rayan Ops: Developer Change Spec (menus, forms, data, friction)

Date: 16 Dec 2026. Source: director's review of the live Odoo system (portal.rayanacademy.net) using seed data, plus a check of the Python prototype code. Work on a test server with fake data only. Business numbers go in settings, never in code.

Priority: P1 = fix before real families use it. P2 = next. P3 = polish.

## 1. Reduce friction (P1)

Rule: block only where a licensing rule or child safety requires it. Everything else is a warning with an audit trail. Every gate below is switchable in settings.

| Gate today | Change |
|---|---|
| Child check-out must pick someone from the pickup list | Keep |
| Person not on list: director/office only, name and reason required | Keep |
| Staff time clock needs a PIN (4 to 6 digits, lockout) | Tap on a center device. PIN only on personal phones. Setting: `clock_pin_required` |
| One-time pickup needs director approval | Auto-approve when the parent is verified in the app. Notify the director. Setting: `pickup_auto_approve` |
| Shift swap needs manager approval | Auto-approve when both staff are qualified and ratio stays met. Notify the manager. |
| Any edit to contract wording clears approval | Re-approval only for legal clauses. Date and name edits do not clear it. |
| Lead cannot become Active until paid (or CCA approved) and all six paperwork items done | Keep paperwork as a block for counting a child as enrolled. Paid and CCA status become warnings; director can override with a note. |

Note: the prototype code has no PIN on child check-in. If the Odoo build shows one, remove it.

## 2. Menu structure (P1)

- Group CCA into one set under Leads & Enrollment.
- Move Tours, Waitlist, Portal Invites from Marketing to Leads & Enrollment.
- One Communications group.
- Move Attendance, CACFP, Infant Care to Daily Operations.
- Move Quality Assurance & Safety Audits, Reusable Safety Checklists, Safety Things to Fix from Configuration to Daily Operations ("Safety & Audits").
- Merge five training items into "Training & Clearances".
- Staff self-service items visible to the teacher role only.
- Add a director "Today" page.
- Configuration groups: Tuition & CCA, Business Rules, Integrations (Stripe, Ask Rayan), Notifications, Compliance, Audit Log. Stripe, audit log, integrations: director only.
- Technical group (director and developer only): App Login Sessions, Push Notification Log.
- Merge Center Closed Days and Family Calendar Events into one Calendar. Closing a day updates billing and CCA school breaks.
- Merge Absence Reports, One-Time Pickups, Uploaded Records, Account Closings into "Family Requests" with a type filter and open-item count. Account Closings director only.

## 3. Renames (P2)

Names that do not fit the content come first.

| Current | New |
|---|---|
| Staff Clearances (opens Staff Member 360°) | Staff Directory, plus a "Clearances Due" view |
| Family Households (Family 360), under Marketing | Families, under Leads & Enrollment |
| Campaigns & ROI | Campaigns (show payback, not projected ROI) |
| Office To-Do Tasks | Follow-Up Tasks |
| Mobile Store-App Sessions / "Parent Store-App Sessions (Bearer ...)" | App Login Sessions (menu and title) |
| Parent-Teacher Messages, Messages Oversight, Two-Way Family Messages | One page: Family Messages |
| Room Meals (Cook), USDA CACFP Room Meal Logs, Daily Care Reports & CACFP | CACFP Meal Logs |
| Lead Schedules & Tuition | Tuition Schedules (check content) |
| Onboarding Notifications | Enrollment Message Templates (check content) |
| Weekly Attendance Slots | Weekly Attendance Schedule |
| Business Settings (Confirm) | Business Rules |
| Daily Office Settings | Merge into Business Rules |
| Room Combinations (Open/Close) | Room Combination Rules |
| Immutable Audit Log | Audit Log |
| 6-Month Tuition Rate Sheets | Tuition Rate Sheets |
| CCA Tuition History | CCA Authorization History |
| Programs & US Licensing Tiers | Programs & Licensing |
| Stripe Settings | Payment Settings (Stripe) |
| Quality Assurance & Safety Audits | Safety Audits |
| Reusable Safety Checklists | Safety Checklist Templates |
| Safety Things to Fix | Open Safety Issues |
| Training & Clearance Catalog (14) | Training & Clearance Types (remove count) |
| Family Desk: Absence Reports / One-Time Pickups / Uploaded Records / Account Closings | Drop the "Family Desk:" prefix |
| App Push Queue (VAPID & FCM) | Push Notification Log |
| Scheduled 30-Min Tours | Tours |
| Employer Back-Up Care Reservations | Back-Up Care Reservations |
| Finance & Tuition (USD), Campaigns "(USD)" | Drop "(USD)" |
| Infant Care & Primary Caregivers | Infant Care Plans & Caregivers |
| Student Milestones | Developmental Milestones |
| Message columns "A..." and "L..." | Answered, Late |

## 4. Dashboard (P1)

- Net +$1,240 with margin -182.9% contradict each other. Fix the formula and show the inputs.
- Marketing ROI 13354.5% is (est. annual tuition 340,400 minus spend 2,530) / spend. Replace with actual revenue and payback months.
- Staff requirements 0% / "No rules" / "No rate": show "not configured" with a link, not 0%.
- Staffing forecast shows no shortage only because data is missing. Show "no data".
- Weekly revenue card: split State CCA (Weekly CCA Amount), Parent co-pay, Private.
- Action Board: tasks dated Dec 5 to 8 are overdue. Add an overdue filter and named owners.

## 5. CCA (P1)

See `docs/CCA_AUTHORIZATION_SPEC.md` section 0 (three typed fields: Weekly Units, Weekly CCA Amount, Co-pay). Open question to the director: is Weekly CCA Amount the figure after the co-pay is taken out? Assumed yes.

## 6. Staff and Family forms (P2)

Staff: all 13 staff show "Requirements Not Configured". Childcare Role is empty on the new form. Add required rate, primary room, emergency contact, and a "Clearances complete" indicator.

Family: the form is the stock Odoo contact form. Hide Job Position, Website, tags, TIN, Sales & Purchase, Partner Assignment. Rename Opportunities, Invoiced, No Meetings. Show the Family 360 tab first. Default State and Country. Language EN / ES / AR. Contacts: guardian, emergency, authorized pickup. Add children, status, payer, balance, portal, consent fields.

## 7. Marketing and enrollment pages (P2)

- Campaigns: 23 attributed enrollments but only 18 enrolled children. Reconcile.
- Parent Referral Program: referrers "Administrator" and "Amina Hassan, M.Ed." are staff. Issue Reward button shows at "Toured" status. "5% Ongoing" conflicts with the rate sheet offer rule. Check CCA family reward rules with HHS.
- Tours: Dec 14 4:00 AM time zone bug. Weekend tours on Dec 5 and 6. Outcomes unmarked. Test names. Add Cancelled and Rescheduled.
- Back-Up Care: past Dec 12 reservation still Requested. Statuses: Requested, Confirmed, Attended, No-show, Cancelled, Invoiced. Capacity and ratio check on Confirm. Records required. $95 drop-in rate from settings. Employer Partners page.

## 8. Academics and daily operations (P2)

- Willow Room appears in attendance, CACFP and messages but is not one of the three rooms totaling 58. Remove or add with a capacity.
- Infant Care lists preschoolers and toddlers. Primary caregiver must be staff assigned to that room.
- Milestones need age bands. Faith-based items are opt-in per family.
- Define age bands once in settings (toddler room 14 to 23 months vs lesson 14 to 35 vs rate sheet transition 16 to 35 conflict). Use for rooms, rates, CCA ceilings, milestones.
- Attendance form: time pickers, not decimals.
- CACFP: only Dec 10 logged plus a "test" record. Infant meal pattern, no cow's milk under 12 months. Missing days should alert.
- Curriculum: week of Dec 7 still In Progress, nothing for Dec 14. Alert when next week has no plan.
- Pickup authorization changes must use a verified form with director approval, not chat.
- Feeding plans are health information: visible to that room's staff and the director only.

## 9. Messages and app sessions (P1)

- Wait time counts weekends. Count open hours only (settings: open, close). Example: Sat 7:32 AM message shows 83.6 hours on Tue evening. Reply deadline in settings; alert the director when passed.
- Log who opens a message in Audit View.
- Remove test sessions (Mobile QA Parent, Developer API, Public DB Boot) and "test" messages before launch. Confirm tokens are never displayed in full.
- Seed dates must fall on open days.

## 10. Business Settings confirmation (P1)

Rows with a ticked box and green "Confirm As Is" need a person to confirm: combined rooms ratio (youngest_child), contract expiry 14 days, CCA check-in 7 days, pending alert 10 days, paperwork reminder 3 days, waitlist check-in 30 days, lead teacher coverage daily, portal invite validity 7 days, primary caregiver room Infant, rate sheet reminder 14 days. Confirmed By must show a person, not OdooBot. Review the remaining rows of 136.

## 11. Seed and test data (P1)

All names must be fake. Remove "test", "Ranyatoo", "linaa" style records, and any real family. No real children, parents or staff data in the repo, dev or test.
