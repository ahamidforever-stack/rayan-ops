# Demo: Phase 10 agreements and e-sign

Fake data only. `make dev`, `make seed`. Director `director@demo.example` (two-step sign-in); parent `demoparent01@demo.example` (a sample agreement is already sent to this parent).

1. **Wording.** Director: Agreements tab, "Wording". Open the sample, read it, press **Approve** (director or admin only). Edit a word and save: approval is removed.
2. **New agreement.** "New agreement": choose a child with tuition on file, the approved wording, a start date, and the parents (only parents with a portal login can be chosen). "Make draft", read the filled-in text, press "Send to family".
3. **Family signs.** Sign in as the parent. Agreements for the child, Open, read it. Tick both boxes, type the full name, enter the password, "Sign agreement". Try it with a box unticked or a wrong password: it refuses.
4. **Center signs.** Director: Agreements, the agreement shows "Needs the center's signature". Open it, "Sign for the center", type your name and password.
5. **Copy.** "Download PDF" (office) or "Download your copy" (parent). The last page lists each signature, time and the text fingerprint.
6. **Other cases.** Send a reminder, cancel with a reason, or let one expire (set `contract_expiry_days` low).
