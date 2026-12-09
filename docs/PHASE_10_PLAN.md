# Phase 10 plan: enrollment agreements with built-in e-sign

Roadmap: Phases 8 and 9 done, **Phase 10 (this)**, Phase 11 invoices, payments, Stripe and auto-pay.

## What it does
1. **Wording.** The office writes or edits agreement wording with fill-in fields (child, parents, start date, schedule, weekly tuition, payer, center name). A sample is included. **The director must approve wording before it can be used**, and changing the words removes the approval.
2. **Draft.** Pick a child, the approved wording, a start date and the parents who must sign. The text is filled in from the child's record and tuition (Finance). The office reads it, may adjust a draft, then sends it.
3. **Send.** The text is frozen and fingerprinted (SHA-256). The parents get a short email (no terms in it) and see the agreement in the portal under "Agreements". It expires after `contract_expiry_days` (14); the office can send a reminder, which restarts the clock.
4. **Family signs.** In the portal each parent reads it, agrees to use electronic records and signatures, ticks "I agree", types their full name and re-enters their password. Time, network address and browser are recorded. A parent may decline with a reason.
5. **Center signs.** Once every parent has signed, the director or admin signs for the center (name and password). The agreement is then complete.
6. **Copies.** A PDF with the text, all signatures, times and the fingerprint is available to the family and the office. The office can run a check that the stored text still matches its fingerprint.
7. **Control.** The office sees children with no agreement, agreements waiting for the center, and expired ones. Any agreement can be cancelled with a reason; records are never deleted.

## Rules
- Only the named signers see an agreement, and only after it is sent. Another family's or a non-signer's request answers "not found".
- Signing needs the password again; repeated wrong passwords are blocked for 15 minutes.
- Sent text cannot change. If it is tampered with in the database the signature is refused and the check shows a mismatch.
- Names, amounts and agreement text are not written to the audit trail (ids and actions only).
- Numbers in settings: `contract_expiry_days`, `center_legal_name`.

## Not in this phase
Drawn or uploaded signatures, witness or notary signing, uploading outside documents, automatic renewals, Arabic PDF copies (Arabic agreements work on screen; the PDF needs an Arabic font), signing by someone who is not a portal user, tuition changes (a new agreement or amendment is a new document), Stripe billing (Phase 11).
