# Technical scope: Iowa CCA authorization (units and co-pay)

Status: proposed, not built. Written 12 December 2026 for the developer. Not legal or HHS advice: every Iowa rule and number below must be checked against the current Iowa HHS pages before release (sources at the end).

## 1. Goal

When staff tick **Iowa HHS CCA Approved** on a lead (or a child), a panel opens where the director or office assistant records what the state approved: **units** and the family's **co-pay**. The record can be edited at any time. Every edit is kept as history. The numbers then drive expected state revenue, the family's share, billing and the dashboard.

Today the lead form has only the tick (`Lead.cca`, `Lead.cca_approved`) and the finance side has a flat weekly amount per child (`ChildBilling.state_weekly_cents`, `parent_weekly_cents`). Nothing records units, the certificate period or how the co-pay was set.

## 2. Iowa rules this must respect (confirm before release)

- **Unit** = a half day, up to 5 hours of care in a 24-hour period. Store the 5 as setting `cca_unit_hours`.
- **Authorization** comes from the state's **Certificate of Enrollment** and Notice of Decision: units per day for school days and for non-school days, a begin date and an end date. The program pays only for the dates, days, hours and units on it. More units need a new authorization from the family's eligibility worker.
- **Caps** (from the state's family guide, settings not code): school days 2 units/day and 7/week; non-school days 3 units/day and 15/week.
- **Hours covered** are the parent's work, class or job-search hours plus travel; the state decides the units, the center only records them.
- **Co-pay** is set by the state from a sliding fee schedule (income and family size). It is a **per-unit fee charged for one child only: the child with the most units**, however many children in the family get assistance. Exit-program families pay a **percentage of the cost of care** per child instead. Some families pay no co-pay. The schedule is dated (currently July 2026) and changes each July.
- **Payment to the center** uses the provider's half-day rate (if none: full-day rate divided by 2; if none: hourly rate times 4.5), never above the state ceiling for provider type (licensed center), age group (infant and toddler: 2 weeks to 3 years; preschool: 3 years to school age; school age) and basic or special-needs. If the center charges more than the ceiling, the family owes the difference.
- **Redetermination** happens about once a year; the family must report changes. The authorization end date drives a reminder.

## 3. User flow

1. The user ticks **Iowa HHS CCA Approved** on the lead form (or on the child's record after enrollment).
2. A panel **"CCA authorization"** opens (inline on tab 3 "Iowa CCA Subsidy Tracking", plus an **Edit CCA authorization** button on the form header whenever the tick is on).
3. The user fills the fields in section 4 and saves. Unticking is allowed only if no invoice used the authorization; otherwise the record is **ended**, not removed.
4. Saving is not required to tick the box, but a lead that is approved with no saved authorization shows a red banner and appears on the dashboard list "CCA approved, units missing".
5. **Edit anytime:** the same panel opens with the current record. Saving creates a new version with an effective date (section 5). The old version stays visible in a history table.

## 4. Fields

**Authorization (one record per child per certificate period)**

| Field | Type | Rule |
|---|---|---|
| child | link | Lead before enrollment; linked to the Child once enrolled (carry the record over) |
| case_number | text | Family's CCA case number. Staff only. |
| certificate_begin, certificate_end | date | End after begin. Reminder 60, 30 and 7 days before end. |
| status | choice | pending, approved, ended, denied |
| special_needs | bool | Selects the higher ceiling |
| units_school[Mon..Fri] | int 0..2 | Units on a school day, per weekday |
| units_nonschool[Mon..Fri] | int 0..3 | Units on a non-school day (summer, breaks) |
| weekly_units_school / weekly_units_nonschool | computed | Sum of the days. Hard limit 7 and 15. |
| copay_type | choice | per_unit, percent_of_cost, none |
| copay_per_unit_cents | int | For per_unit. Whole cents. |
| copay_percent | decimal | For percent_of_cost, 0 to 100 |
| copay_child_flag | bool | This child carries the family's per-unit fee. At most one child per family has it. The app warns if two do, and suggests the child with the most units. |
| fee_schedule_date | date | e.g. 2026-07-01, for the record |
| provider_half_day_rate_cents | int | Defaults from the rate sheet (see 6). Editable. |
| state_ceiling_cents | computed, editable | From the ceiling table by age group and special needs |
| notes, attachment | text, file | Photo or PDF of the certificate. Stored with the same rules as other family documents. |

**Version fields on every record:** effective_from, created_by, created_at, reason for change (required), voided flag. Never edited in place.

**Computed, read-only on the panel**
- Units per week and per month (weekly units times the number of open days in the month, counting the center's closed days).
- Expected state payment per week: weekly units times the lower of provider half-day rate and ceiling.
- Co-pay per week: per_unit fee times that child's weekly units (only if `copay_child_flag`); or percent times the cost of care.
- Family share per week: co-pay plus any amount above the ceiling plus tuition for days or units not authorized.
- Warnings (section 7).

## 5. Editing and history

- Edits create a new row with `effective_from` (default today, can be backdated by director or admin only, with a reason).
- The active record for any date is the latest non-voided row with `effective_from` on or before that date. Same pattern as `ChildBilling`.
- Invoices already issued keep the numbers they used. A **Re-run invoices from date X** action (director only, with preview) is the only way to change past money.
- Audit log entry for every create, change and void: who, when, old values, new values.
- Roles: director and admin edit; office_assistant edits; teachers cannot see CCA amounts or case numbers.

## 6. Integration with what exists

- **Billing and finance:** on save, write a `ChildBilling` record (`payer = cca`, `state_weekly_cents`, `parent_weekly_cents` from the computed weekly figures, `effective_from` as above). The finance and dashboard "State CCA" and "co-pays" cards then pick it up with no change. Keep one source of truth: the authorization record drives `ChildBilling`; direct edits to a CCA child's `ChildBilling` are blocked while an authorization exists.
- **Rate sheet:** the center's declared rates for the child's age group give the provider half-day rate. Show the rule used (declared half-day, full-day divided by 2, or hourly times 4.5).
- **Ceiling table:** a settings table, effective-dated, by provider type, age group and basic or special-needs. HHS changes it; the developer must not hard-code the numbers (CLAUDE.md rule). The director confirms the loaded values.
- **Lead status automation (unchanged):** a CCA lead moves to `waiting_for_cca` when all six paperwork items are done and stays until `cca_approved` is ticked; it then becomes `active`. Add one condition: an approved lead with no saved authorization is flagged, not blocked.
- **Forecast:** no change. It counts children, not money. The `cca_approved` status only matters through the lead status weights.
- **Attendance:** when units used in a month exceed units authorized, or a child attends on a day with no authorized unit, show "outside authorization" on the billing screen so the excess is billed to the family, not to the state.
- **Family portal and parent app:** parents see only their own co-pay and balance, never the case number. Wording is generic in notifications.

## 7. Validation and warnings

- Per-day and per-week caps (hard errors).
- Certificate end before begin (error). Overlap with another active record for the same child (error).
- Units more than the requested care needs (requested hours per day divided by 5, rounded up): warning, because the state, not the center, decides.
- Co-pay missing while status is approved (warning).
- Two children in one family with the per-unit fee flag (warning).
- Authorization ends within 60, 30 or 7 days: task for the office and a dashboard item.
- Child age group changes at age 3 (infant and toddler to preschool): recompute the ceiling from that date and show a notice.
- Provider rate above the ceiling: show the family's difference per week.

## 8. Example (illustration only, numbers are made up)

Preschool child, Monday to Wednesday, 8:30 to 12:30 (4 hours a day):
- Units: 1 per day, 3 per week.
- Provider half-day rate $30.00; state ceiling for the age group $25.00 (made up). State pays the lower, $25.00 per unit: $75.00 per week.
- Per-unit fee $4.00 and this is the fee child: co-pay $12.00 per week.
- Family also owes the over-ceiling difference $5.00 times 3 = $15.00.
- Expected from the state: $75.00 minus the co-pay the family owes the center: confirm with HHS whether the state payment is reduced by the co-pay before building this line; the developer must follow the official provider billing guide, not this example.

## 9. Settings (never in code)

`cca_unit_hours` (5), `cca_school_units_per_day` (2), `cca_school_units_per_week` (7), `cca_nonschool_units_per_day` (3), `cca_nonschool_units_per_week` (15), `cca_rate_hourly_multiplier` (4.5), reminder days (60, 30, 7), and the effective-dated ceiling table. All marked "needs director confirmation".

## 10. Tests the developer should write

- Caps: 3 school units in a day is rejected; 8 in a week is rejected.
- Weekly and monthly unit totals with a closed day.
- Co-pay per unit applies to one child only; a second flagged child warns.
- Rate rule order: half-day, then full-day divided by 2, then hourly times 4.5.
- Ceiling by age group at age 3; special-needs ceiling.
- Edit creates a new version; the old invoice is unchanged; re-run preview shows the difference.
- Backdating needs a reason and the right role.
- Teacher role cannot read amounts or case numbers (add routes to `FLOOR_ONLY` checks).
- Saving writes the matching `ChildBilling` record and the finance cards change.
- Expiry reminders at 60, 30 and 7 days with a fake clock.

## 11. Open questions for the director and Iowa HHS

1. How exactly does the state reduce its payment by the family's co-pay for your billing (provider billing guide)?
2. Which ceiling rates and fee schedule date apply on the day of release?
3. Do you want school and non-school day units both recorded, or only the units shown on the certificate you receive?
4. Who may backdate a change?
5. Should an approved lead without units block activation, or only warn?

## 12. Platform note

The forms in the photos are in the **Odoo** system. This spec is written so it can be built in either: as new fields and a child model in Odoo, or as a new table, service and screen in Rayan Ops (suggested: migration 0025, `services/cca.py`, `routers/cca.py`, a `CcaPanel` component). Decide which system is the live one before the developer starts.

## Sources

- Iowa Administrative Code 441.170 and 441.170.4 (units, fee rule): https://www.legis.iowa.gov/docs/iac/rule/11-25-2026.441.170.4.pdf
- Iowa HHS CCA family eligibility guide, September 2025 (units, caps, co-pay): https://hhs.iowa.gov/media/17109/download
- Iowa HHS CCA provider rates and co-pay example: https://hhs.iowa.gov/media/15517/download
- Iowa HHS CCA employees' manual: https://hhs.iowa.gov/media/3816
