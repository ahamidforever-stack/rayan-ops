# Demo: Phase 7 finance

Everything here is fake data. Start with `make dev` and `make seed` (the demo seed adds amounts for the demo children and some overheads). Sign in as `director@demo.example` (two-step sign-in).

1. **Dashboard.** Under the first tiles you see Total revenue, Total expenses, Net income and a weekly run rate. Change **Period** to "Last 6 months" or "Custom dates".
2. **Finance tab.** The same cards, then a table by week (by month for long periods) whose rows add up to the cards.
3. **Revenue by child.** Press "Set amounts" next to a child, choose CCA or private, enter the state amount and the co-pay (or the tuition) and a start date. Save. Change the amounts again with a later start date and note that earlier weeks keep the old amounts.
4. **Expenses and overheads.** Add "Rent", category "Rent or mortgage", every month. Edit it, remove it.
5. **Payroll.** Shows hours and wages per person from the time clock. A person without an hourly rate is flagged. Add the director's salary as an expense in "Salaries not on the time clock".
6. Sign in as the office assistant or a teacher: there is no Finance tab and no money on the dashboard; the finance API answers "not allowed".
