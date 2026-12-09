# Phase 11 demo: invoices, payments and auto-pay (practice mode)

Run `make dev`. Sign in as the demo director (`director@demo.example`, two-step code) and demo parent (`demoparent01@demo.example`). Demo data already has this week's invoices issued, and online payments switched on in practice mode.

1. **Director: Billing tab.** See the totals and the invoice list. Open an invoice: the family line and the state line are separate.
2. **Make next week's invoices.** Pick next Monday, press "Make draft invoices", read the skipped list, then "Issue all drafts".
3. **Record a check.** Open an invoice, enter an amount and a check number, press "Record payment". The status changes to partly paid or paid. Add a "State" payment to see the state balance fall without touching the family's.
4. **Parent: pay.** In the portal, "Invoices and payments" lists the invoices. Open Details (the state part is explained but not charged). Press "Pay $..." and then "Pretend to pay" on the practice page. You return to the portal and the invoice is paid.
5. **Parent: auto-pay.** "Set up auto-pay", read the permission, tick the box, continue, "Pretend to pay". It shows the saved practice card. "Turn off auto-pay" turns it off.
6. **Refund.** As director open the paid invoice and press Refund on the online payment.
7. **Worker.** With auto-pay on and an invoice past its notice days, the worker's "auto-pay" step charges it once a day (see `docs/RUNBOOK.md`).
