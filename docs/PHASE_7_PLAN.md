# Phase 7: finance (revenue, expenses, payroll, net income)

Requested by the president on 2026-12-05. Answers to the four design questions: amounts entered per child; payroll estimated from the time clock; director and admin only; the "new income" card is net income.

## What it does
- **Revenue by child.** Each enrolled child has a weekly billing record: how they pay (Child Care Assistance or private tuition), the state CCA amount, and the parent amount (the co-pay for a CCA child, the whole tuition for a private family). Revenue per child per week = state + parent. A rate change is a new record with a start date, so past weeks keep their old amounts.
- **Expenses and overheads.** Rent, utilities, food, supplies, insurance and so on, entered once (one-off, weekly, monthly or yearly). Categories come from a setting.
- **Payroll.** Worked out from the time clock: clocked hours times each person's hourly rate, overtime at the overtime multiplier after 40 hours a week, plus an employer-cost percentage (setting). People who do not clock in (the director) are entered as an overhead category "Salaries not on the time clock".
- **Dashboard cards** for director and admin: total revenue (state CCA, co-pays, private tuition), total expenses (payroll and overheads), net income (revenue minus expenses) and the current weekly run rate. A period picker: this week, last week, this month, last month, last 6 months, this year, or custom dates.
- **Finance screen:** the same cards, a week-by-week (or month-by-month for long periods) table that adds up to the cards, payroll by person, revenue by child with a form to set amounts, and the expenses list.

## Rules
- Only the director and admin can see or change anything in finance. The office assistant, teachers and every other role get "not allowed". Every change is in the audit log. Records are voided, never deleted.
- Money is stored in whole cents. Numbers (employer cost percentage, categories) live in settings.
- Figures run only up to today. Days still to come are never counted, so a "this month" total is month to date.

## Tests
Billing and expense maths (partial weeks, rate changes, children leaving, 31st-of-month and leap-day repeats), overtime and employer cost, missing rates, period presets, totals that add up, permissions for every role, audit entries, Playwright smoke and accessibility scans.

## Not in scope
Invoices and receipts, recording which payments actually arrived (the figures are expected revenue, not cash received), taxes, bank or accounting connections, budgets and forecasts of money, per-room profit.

Stop for approval at the end of the phase.
