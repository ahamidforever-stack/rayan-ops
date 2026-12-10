# Pilot checklist: first families

For the director. Aim: 3 to 5 volunteer families for 2 weeks, with staff using the system alongside the current way of working. Real families only start after the "before the pilot" items are done. Nothing here sends real email or text until you switch test mode off on purpose.

## Before the pilot (once)

Owner: Director unless noted.

1. [ ] Attorney has reviewed the enrollment agreement, the auto-pay wording and the photo-consent wording (`docs/PHOTO_CONSENT_DRAFT.md`). Changes made in the app.
2. [ ] Email templates read and approved in the app (Settings, items marked "Needs your confirmation").
3. [ ] CACFP settings confirmed with the sponsor (meal pattern and meals served).
4. [ ] Stripe set up in **test mode** first. Pay a practice invoice and turn auto-pay on and off. Switch to live only after a real small payment works.
5. [ ] The server is on HTTPS at the real address, backups run, and the restore test in the runbook has been done once (Developer).
6. [ ] Push keys created and entered on the server; the "push_enabled" setting confirmed (Developer, then Director).
7. [ ] Staff accounts created. Every staff member signed in once and set two-step sign-in where required.
8. [ ] Settings reviewed: ratios, hours, quiet hours, closed days for the year, and the pickup and absence windows.
9. [ ] Pickup lists and health information entered for pilot children by the office (not copied from anywhere outside the system).
10. [ ] A short note for pilot families: what the app is for, that the center remains reachable by phone for anything urgent, and who to call.

## Phone testing (one afternoon, before families)

Test on at least one iPhone and one Android phone, on cellular as well as Wi-Fi. Use a test parent account, not a real family.

- [ ] Open the address, sign in, set a password.
- [ ] Install: iPhone, Safari, Share, Add to Home Screen. Android, Chrome, Install app. Open from the icon, not the browser.
- [ ] Turn on notifications. Press "Send a test notification". It arrives within a minute, with generic text only (no child names, no message text).
- [ ] A teacher posts a daily update, a message reply and an announcement. Each arrives as a notification and opens the right tab.
- [ ] Open a photo, send a message, report an absence, ask for a one-time pickup person, upload a PDF and a phone photo of a record.
- [ ] Pay a practice invoice. Come back to the app afterward and see it as paid.
- [ ] Airplane mode: the app shell opens and shows a clear message; nothing private is shown from the cache.
- [ ] Sign out, then check that the back button does not show private pages.

## Day 1 with families

- [ ] Send each pilot parent their invite link. Ask them to sign in, install the app and turn on notifications while you watch, or by video call.
- [ ] Ask each parent to do three things: report tomorrow's absence, read today's update, send one message.
- [ ] Staff keep the current way of working in parallel (paper sign-in, existing messages) for the whole pilot.
- [ ] Switch **test mode off** for pilot families only after you have confirmed the recipient lists and wording. Keep quiet hours on.

## Every day for two weeks (10 minutes)

- [ ] Check-in board matches the paper sign-in at the end of the day. Write down any difference.
- [ ] Daily updates sent for every child present. Unreplied messages older than a day (Family messages screen).
- [ ] Pickup requests answered before pickup time. Records uploaded are reviewed.
- [ ] Look at the audit log once for anything unexpected.
- [ ] Write down every confusion: what the person tried, what they expected, what happened.

## End of week 1 and week 2

Ask each pilot parent (5 minutes each):

1. What did you use most? What did you never use?
2. Was anything confusing or missing compared with the app you used before?
3. Did notifications arrive on time? Too many? Too few?
4. Did you feel your child's information was safe and handled respectfully?

Ask staff: what took longer than the old way, and what was faster?

## Go or no-go after two weeks

Go to all families if all of these are true:

- [ ] No wrong child was ever checked out or shown to the wrong family.
- [ ] No private information in a notification or in a cached page.
- [ ] Money matches: every payment in the system matches Stripe and the bank.
- [ ] Parents can do the three first-day tasks without help.
- [ ] Staff say the daily work is not slower than before.
- [ ] You have written answers for the attorney on anything parents asked about privacy, photos or auto-pay.

If any item fails, fix it and run another week with the same families before widening.

## Decide after the pilot

- Do parents ask for an app-store app? Count how many could not or would not install the Home Screen app. If it is a small number, stay with the installable app. If it is many, start Phase 13 with `docs/PARENT_APP_HANDOVER.md`.
- Add Spanish and Arabic only after native-speaker review.
