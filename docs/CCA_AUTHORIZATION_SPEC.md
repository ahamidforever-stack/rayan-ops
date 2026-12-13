# Technical scope: Iowa CCA authorization (units and co-pay)

Status: proposed, not built. Written 12 December 2026 for the developer. Not legal or HHS advice: every Iowa rule and number below must be checked against the current Iowa HHS pages before release (sources at the end).

> **FINAL SIMPLE MODEL (12 Dec 2026, director's decision): read section 0 first. It replaces every calculation, tuition, override and rate field in sections 4 to 8 and 13.** The system does not calculate units, rates, ceilings or co-pay. The director types what the state certificate says. Sections 2 (Iowa rules, for reference), 5 (versions) and 7 (warnings) still apply.

## 0. Three typed fields per child

When "Iowa HHS CCA Approved" is ticked on the child or lead, a small panel opens with exactly three fields:

| Field | Type | Meaning |
|---|---|---|
| Weekly Units | whole number | Units approved per week on the state certificate. For information and reporting only. |
| Weekly CCA Amount | $ amount, typed | What the state pays the center per week, as shown on the state notice. |
| Co-pay | $ amount per week, typed, editable | What the parent pays the center per week. |

Plus the small certificate record: case number, certificate begin and end dates, status (pending, approved, ended, denied), effective from, reason for change.

**No calculation.** The system never works out the CCA amount or the co-pay from units, rates, ceilings, fee schedules or percentages. No tuition, override, provider rate or ceiling fields for CCA children.

**What the system does with the three fields**
1. **Invoice:** the parent is billed the Co-pay amount, one line "Parent share of care" per period, plus separate lines for registration, extra care or other fees. Nothing else.
2. **Dashboard and revenue:** Weekly CCA Amount is shown as State CCA revenue. Co-pay is shown as parent revenue. Total revenue for the child = Weekly CCA Amount + Co-pay.
3. **Forecast and finance cards:** `cca_state` = sum of Weekly CCA Amounts, `cca_copay` = sum of Co-pays. Saved as the child's weekly state and parent amounts in `ChildBilling` (`state_weekly_cents`, `parent_weekly_cents`, effective-dated). Only `units_weekly` is a new column.
4. **Monthly invoice:** weekly amounts for the weeks in the month (setting `cca_weeks_method`: weeks open x weekly amount, default). Absence rules are not applied by the system.

**Editing:** all three fields can be edited at any time. Each save creates a new version with an effective-from date and a reason; earlier versions are kept; invoices already issued do not change. Backdating is for director and admin only, with a reason. Every change goes in the audit log.

**Warnings only (never block):**
- Approved but units, CCA amount or co-pay is empty (an empty co-pay must be confirmed as $0 with a tick "No co-pay").
- Certificate end within 60, 30 or 7 days, or ended.
- Co-pay or CCA amount changed by more than 50 percent in one edit.

**Example:** Layla, full time, 10 units, CCA amount $165.00, co-pay $35.00. Invoice line $35.00 per week. Dashboard shows $165.00 State CCA plus $35.00 parent revenue = $200.00.

**Tests:** three fields save and reload; invoice equals co-pay; dashboard State CCA equals typed CCA amount; edit creates new version and old invoice unchanged; empty co-pay needs confirmation; reason required on edit; roles and audit; no calculation code path exists.

**Settings:** `cca_weeks_method`, reminder days (60, 30, 7), `cca_change_warn_percent` (50).

## 1. Goal

When staff tick **Iowa HHS CCA Approved** on a lead (or a child), a panel opens where the director or office assistant records what the state approved: **units** and the family's **co-pay**. The record can be edited at any time. Every edit is kept as history. The numbers then drive expected state revenue, the family's share, billing and the dashboard.

Today the lead form has only the tick (`Lead.cca`, `Lead.cca_approved`) and the finance side has a flat weekly amount per child (`ChildBilling.state_weekly_cents`, `parent_weekly_cents`). Nothing records units, the certificate period or how the co-pay was set.

## 2. Iowa rules this must respect (confirm before release)

- **Unit** = a half day, up to 5 hours of care in a 24-hour period. Store the 5 as setting `cca_unit_hours`.
- **Authorization** comes from the state's **Certificate of Enrollment** and Notice of Decision: units per day for school days and for non-school days, a begin date and an end date. The program pays only for the dates, days, hours and units on it. More units need a new authorization from the family's eligibility worker.
- **Caps** (from the state's family guide, settings not code): school days 2 units/day and 7/week; non-school days 3 units/day and 15/week.
- **Hours covered** are the parent's work, class or job-search hours plus travel; the state decides the units, the center only records them.
- **Co-pay** is set by the state from a sliding fee schedule (income and family size). It is a **per-unit fee charged for one child only: the child with the most units**, however many children in the family get assistance. Exit-program families pay a **percentage of the cost of care** per child instead. Some families pay no co-pay. The schedule is dated (currently July 2026) and changes each July.
- **Payment to the center** uses the provider's half-day rate, never above the state ceiling for provider type (licensed center), age group (infant and toddler: 2 weeks to 3 years; preschool: 3 years to school age; school age), basic or special-needs, and the center's **quality rating level** (see section 13). If the center charges more than the ceiling, the family owes the difference. The current rule text (IAC 441.170.4, Nov 2026) says the half-day rate is the **weekly rate on the CCA Provider Agreement divided by 5, then by 2**. Older rule text used a declared half-day rate, full-day divided by 2, or hourly times 4.5; confirm which applies on the release date.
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
- **Rate sheet:** see section 13. The provider half-day rate comes from the weekly rate declared on the CCA Provider Agreement (divided by 10), not from the family's own part-time price. Show the rule used.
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
- Declared weekly rate for preschool $200.00 gives a half-day rate of $20.00; ceiling for the age group with no quality rating $19.50. State pays the lower, $19.50 per unit: $58.50 per week (see section 13 for the real numbers).
- Per-unit fee $4.00 and this is the fee child: co-pay $12.00 per week.
- State payment is the ceiling allowance minus the co-pay: $58.50 minus $12.00 = $46.50 a week. The HHS handout's example works this way (HHS payment plus co-pay equals the ceiling allowance; the rest of the cost of care is the "additional provider payment").
- Family's tuition on the rate sheet is $110.00 a week. Family total = tuition minus net state = $110.00 - $46.50 = $63.50, which is the $12.00 co-pay plus $51.50 (tuition above the ceiling allowance). Edge case: if the co-pay exceeds the allowance, net state must not go below $0; warn.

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

1. Confirm with the provider billing guide that the state payment is the ceiling allowance minus the co-pay (the HHS example suggests so).
2. Which ceiling rates and fee schedule date apply on the day of release, (the center has no quality rating today)?
3. Do you want school and non-school day units both recorded, or only the units shown on the certificate you receive?
4. Who may backdate a change?
5. Should an approved lead without units block activation, or only warn?

## 12. Platform note

The forms in the photos are in the **Odoo** system. This spec is written so it can be built in either: as new fields and a child model in Odoo, or as a new table, service and screen in Rayan Ops (suggested: migration 0025, `services/cca.py`, `routers/cca.py`, a `CcaPanel` component). Decide which system is the live one before the developer starts.

## 13. Tuition inputs (the center's rate sheet, "New Rates as of 10/1")

The rate sheet is weekly, per child, by age group, schedule and days a week. Part-time means five half days. Load it as an effective-dated table (seed data, editable by the director), never in code.

| Age group (center) | Full-time 5 / 4 / 3 / 2 days | Part-time 5 / 4 / 3 / 2 half days |
|---|---|---|
| Infants, 6 weeks to 11 months | $295 / $275 / $275 / $200 | $235 / $210 / $165 / $140 |
| Toddlers, 12 to 15 months | $295 / $275 / $275 / $200 | $235 / $210 / $165 / $140 |
| Transition, 16 to 35 months | $285 / $275 / $250 / $185 | $230 / $205 / $160 / $140 |
| Preschool, 3 to 5 years | $200 / $180 / $180 / $135 | $160 / $145 / $110 / $95 |

Other: summer school-age $190 a week, drop-in $95, registration $100 per child or $150 per family. The new-family offer needs a six-month commitment, replaces other discounts and can be applied by the director at enrollment. The lead form's $110 for a preschool child on 3 half days matches this table.

**How it feeds the CCA panel**
- **Provider half-day rate:** weekly rate on the CCA Provider Agreement divided by 5, then by 2. The developer needs to know which weekly rate the center declared per age group. If the declared rate is the full-time 5-day rate, the half-day rates are: infant and toddler $29.50 (infant and toddler: $295 / 10), transition $28.50, preschool $20.00. These are not the same as the part-time prices (preschool part-time $160 / 5 = $32.00 per half day), so the tuition a family is charged and the rate reported to HHS can differ. Confirm with the Provider Agreement.
- **Age groups differ:** the center has four groups; HHS has two for ceilings (infant and toddler, up to age 3; preschool from age 3). Map by age on the first day of the month. Note a gap on the sheet: ages 15 to 16 months fall in neither Toddlers nor Transition. Ask the director to fix the sheet.
- **State ceilings (licensed center, per half day, basic / special needs), as read on the IAC 441.170.4 page:** infant and toddler $25.66 / $51.94 (quality rating 5: $27.00 / $51.94); preschool $19.50 / $30.43 with no rating, $20.25 with rating 1 or 2, $21.50 with 3 or 4, $22.97 with 5; school age $16.50 / $30.34 with no rating, up to $18.50 with rating 5. The page also ends with "effective 1/1/27", so confirm whether these apply now or from 1 January 2027. Store the **center's quality rating level** and its valid dates as a setting. **Current value: none (the center has no rating yet)**, so the "no quality rating" column applies: infant and toddler $25.66, preschool $19.50, school age $16.50 (basic). A rating that is earned later applies only from its start date and is not backdated; changing the setting must create a new effective-dated record and trigger a notice that ceilings changed.
- **Family share:** tuition on the rate sheet for the child's schedule, minus the state payment, with the co-pay as part of what the family owes. Show the over-ceiling difference separately.
- **Discounts:** the 5% sibling or referral discount and the new-family offer must not change the rate reported to HHS or the state payment. Whether they reduce the family's own balance is a director decision.
- **Possible mistakes on the sheet to confirm:** infants and toddlers show 3 days at $275, the same as 4 days; preschool 3 days at $180 is the same as 4 days. Check whether these are intended.
- **Rate validity:** keep a start and end date (the form shows rates through 19 July 2027) and warn 14 days before.

## Sources

- Iowa Administrative Code 441.170 and 441.170.4 (units, fee rule): https://www.legis.iowa.gov/docs/iac/rule/11-25-2026.441.170.4.pdf
- Iowa HHS CCA family eligibility guide, September 2025 (units, caps, co-pay): https://hhs.iowa.gov/media/17109/download
- Iowa HHS CCA provider rates and co-pay example: https://hhs.iowa.gov/media/15517/download
- Iowa HHS CCA employees' manual: https://hhs.iowa.gov/media/3816
