# Phase 11 plan: invoices, payments received, Stripe pages and auto-pay

Roadmap: Phases 8 to 10 done, **Phase 11 (this)** is the last phase of the Odoo rebuild.

## What it does
1. **Invoices.** One invoice per child per period. **Weekly (Monday to Sunday) and monthly both work side by side:** each child is billed on the center's usual schedule (setting `invoice_frequency`) or on the one you pick for that child on the Billing screen. Make weekly invoices and monthly invoices as two separate runs. Amounts come from the tuition on file in Finance and are prorated by the days the child is scheduled and enrolled. Each invoice has a **family** part and a **state** part (Child Care Assistance). The family is only asked to pay the family part. Making invoices twice for a period does nothing the second time.
2. **Draft, then issue.** Invoices start as drafts. The director or admin can add or remove lines (fees, credits) and then issue. Issuing gives the number (INV-year-id) and sends a short email with no amounts ("a new invoice is ready").
3. **Payments received.** Record checks, cash, "other" and **state payments** (a state payment lowers the state balance, not the family's). Mistakes are voided with a reason, never deleted. Overpayments are refused at the desk.
4. **Pay online.** In the portal a parent presses "Pay $X". The card or bank details are typed on **Stripe's hosted page**, never in this system. When Stripe confirms, the payment appears and a receipt email goes out.
5. **Auto-pay.** A parent reads the permission text, ticks the box, and saves a card or bank on Stripe's page. After that each invoice is charged on its due date, after the notice days, once a day, up to the retry limit. A failure sends an email asking them to pay or update the method. The parent can turn it off at any time. **The director or admin can also turn off any family's auto-pay** from the Billing screen (with a reason); nothing is charged after that, and the parent sees that the center turned it off.
6. **Refunds.** Director or admin can refund an online payment (part or all). The refund is a separate line; the original is kept.
7. **Control.** Totals owed, past due, expected from the state and collected in 30 days. A "payments to check" list shows money that arrived for an invoice that was already paid, closed or cancelled.

## Who sees what
Billing is for **director and admin only**, like Finance. Parents see only their own open invoices, only the family part, and their own auto-pay. Teachers, cook and office assistant get "not allowed".

## Rules
- Money is whole cents; nothing is deleted, only voided.
- Everything that moves money is safe to repeat: a payment is recorded once per Stripe payment id, an auto-pay charge once per invoice and day (also sent to Stripe with an idempotency key), every Stripe event once per event id.
- We trust only checkout sessions we started; a forged "payment" event for an unknown session is ignored.
- The Stripe webhook is public but must carry a valid signature, and answers "not found" unless Stripe is switched on.
- Only Stripe **test** keys are accepted unless `STRIPE_ALLOW_LIVE` is deliberately set; the production checks flag a live key without it, and flag the fake provider.
- We keep Stripe ids plus the card brand, last four digits and expiry. No card or bank numbers, ever. The audit trail has ids, actions and counts only.
- Online payments are off until the director turns on `payments_enabled`.
- Numbers in settings: `payments_enabled`, `invoice_frequency`, `invoice_due_offset_days`, `autopay_charge_hour`, `autopay_notice_days`, `autopay_max_attempts`.

## Practice mode
By default (`PAYMENTS_PROVIDER=fake`) the system uses a practice provider and a practice payment page, so the whole flow can be tried and tested with no Stripe account and no network. It is refused in production.

## Not in this phase
Live-mode payments (needs the director's go-ahead, a legal and fee review, and ACH rules), card-fee pass-through, late fees, payment plans, partial auto-pay amounts, automatic state-payment import, sending the invoice as a PDF, sibling discounts, tax receipts, and accounting export.
