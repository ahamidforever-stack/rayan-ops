# Build prompt addendum: requirements added after the original `BUILD_PROMPT.md`

`BUILD_PROMPT.md` covers phases 0 to 5. Everything below was requested by the president (Hady) later, in the order shown, and is part of the specification. Where this file and `BUILD_PROMPT.md` disagree, this file wins. Same working rules as the original (section 6): plan first, tests first, every business number is a setting, test mode on, fake data only, stop for approval after each phase.

## A. Decisions confirmed during Phases 1 to 5

- Lead teacher rule: **daily** (one lead teacher in each occupied room per day; `all_blocks` stays as an option).
- Toddler transition group: **14 to 23 months**, inside the toddler room's 24 places. Children move up on the first of the month after reaching the age.
- Mixed-age room combining at opening and closing is **allowed**; the youngest child present sets the ratio.
- **Email rollout is gradual.** Routine emails send automatically after the director approves each template once. Waitlist spot offers and any email quoting rates are **held** for the director to read and release one by one.
- Calendar: a **one-way calendar feed** is approved. Two-way Google sync is built but off.
- Texting stays built but **off**.
- Spanish and Arabic template wording was reviewed by Hady on 2026-11-30 (unchanged); the director still approves each template in the app.

## B. Time clock (added after Phase 3)

Staff clock in and out for payroll.
- Everyone clocks in **except the director** (salaried). A **break is clocking out and in again**; no automatic break deduction.
- Front-desk **tablet kiosk**: tap name plus PIN, or scan a QR badge. Device code shown once, optional IP allow-list.
- Payroll is **bi-weekly**, Monday to Sunday periods, paid **every other Friday** through **Gusto**. The app starts fresh on **Monday 30 November 2026** (the day after the 27 November payday).
- **Overtime** is 1.5 times after 40 hours in a Monday to Sunday week. Hours are exact (no rounding) unless a setting says otherwise.
- Corrections by director or office assistant only, reason required, nothing deleted, always audited. The director can set a day's total hours for a person.
- Output: a payroll file with employee, period, regular hours, overtime hours, rate and gross pay, matched to Gusto's import template once it is available.
- Not built, pending decision: clocking in from a personal device.

## C. Phase 6: classroom routines and daily tasks

Requested text (from the president, quoting the director): add a classroom schedule function. For example, in the toddler room tasks include diapers changed at 9 am (morning), 11 am (lunch), 1 pm (after nap), lunch clean-up, nap-time preparation, nap-time clean-up and snack clean-up. These tasks are assigned to all staff, **rotating**, based on who is scheduled to work in the room at that time. Staff A has one set of diapers, Staff B another, Staff C the other. The system assigns the schedule and tasks, shows them on each teacher's account, and the teacher **ticks each task** so the director has the information.

Confirmed decisions: rotate fairly; record who and when; the director sees missed tasks live; optional note when ticking; daily summary email (held until the template is approved, sent at 6:30 pm); all three rooms; the same routine every weekday; only the room's own teachers (lead and assistant by default, not floaters or substitutes); overdue after 30 minutes; toddler has three diaper sets; infant and preschool routines are **samples** for the director to edit (written as a plausible daycare day), the toddler list follows the director's example.

## D. Phase 7: finance

Requested text (from the president): add a section for weekly revenue from each child, either CCA tuition plus the co-pay, then count the total tuition fee of paying customers who do not have CCA; a section for expenses, overheads and payroll; and cards on the dashboard showing total revenue weekly, monthly or per six months or any period, total expenses including payroll, and a card for new income.

Confirmed decisions: amounts are **entered per child** (state CCA amount and co-pay, or private tuition) with start dates; payroll is **estimated from the time clock** (hours x hourly rate, overtime, plus an employer-cost percentage setting); visible to **director and admin only**; the "new income" card means **net income** (revenue minus all expenses including payroll). Figures run up to today only; revenue is expected, not cash received.

## E. Documents requested along the way

Director guide with every email template (type and category), email templates document, director questions, go-live pack, final QA with completion percentages, developer handover, and the business scope and process guide (`docs/BUSINESS_SCOPE_AND_PROCESS.md`). All are in `docs/`.

## F. Phases 8 to 11: families, daily care, contracts and billing

Requested text (from the president): rebuild the uncovered areas of the developer's Odoo menu: check-in and pickup board with actual attendance; incident and safety reports; daily care reports and CACFP; enrollment contracts and e-sign; tuition and subsidy invoices with payments received; health records; infant care and primary caregivers; quality assurance and safety audits. Also: create invoices for parents, integrate Stripe, and offer auto-pay. Parents get a **portal with login** so they can check children in and out and receive daily updates from teachers.

Confirmed decisions: four phases, stopping for approval after each. Phase 8: parent accounts and portal, check-in and pickup board, health records, primary caregivers. Phase 9: incidents, daily care reports and CACFP, parent updates and messages, audits. Phase 10: contracts with built-in e-sign. Phase 11: invoices, payments, Stripe (hosted pages, test mode only until the director approves live mode) and auto-pay. Details: `docs/PHASE_8_PLAN.md`.

## G. Phase 9 details

Confirmed with the president: parents get daily updates and two-way messages in the portal; incident reports are shared with a parent only when staff choose, and the parent confirms reading; meal records follow a configurable CACFP pattern; audits are reusable checklists with corrective actions. See `docs/PHASE_9_PLAN.md`.

## H. Phase 10 details

Confirmed with the president: built-in signing (typed name, no outside service); the director approves wording; families sign in the portal; the center signs last. See `docs/PHASE_10_PLAN.md`.

## I. Phase 11 details

Confirmed with the president: Stripe-hosted pages in test mode, an auto-pay option, invoices for parents, payments received recorded by the office. Billing is director and admin only. See `docs/PHASE_11_PLAN.md`.
