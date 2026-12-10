# Phase 14 plan: teacher phone app (proposal, awaiting approval)

Decisions (10 Dec 2026): build as a **phone-first installable web app (PWA)**, the same way as the parent app; first release covers check-in and roster, daily care and photos, incidents and messages, and my day, schedule and tasks. **No phone time clock**: clock-in stays on the kiosk tablet.

## What teachers have today
All of these exist in the staff web app but as a desktop-style row of buttons: Check-in, Daily care, Incidents, Announcements, Safety checks, Meals, My day, My schedule, My training and requests. Phase 14 gives them a phone layout and fills gaps; it does not rebuild the rules.

## Sub-phases (one at a time, stop for approval after each)

**14a. Phone shell and room roster.** On phones, floor staff (teacher, substitute, cook sees Meals only) get bottom tabs: Today, Care, Messages, My day, More. "Today" is the roster for the teacher's room: each child, in or out, big tap targets for check-in and check-out, allergy and special-instruction badges, who may pick up, ratio status for the room. Desktop layout unchanged. Install help and a "lock after idle" timer (setting `staff_idle_lock_minutes`).

**14b. Quick care and photos.** Tap-grid entries (meal, nap start/end, diaper or toilet, mood, short note) for one child or the whole room at once; camera or gallery photos with the consent check before anything is attached (same rules as Phase 9 and 12c); last entries shown so nothing is entered twice.

**14c. Incidents and messages.** A short incident form on the phone (child, what happened, first aid, photo of the area optional) that follows the existing incident rules and parent acknowledgement. A "needs a reply" inbox for family messages (new endpoint listing threads waiting on staff, showing waiting time), with reply. Teachers still never see invoices or other families' data.

**14d. My day and staff notifications.** Shifts, room tasks, requests, time off and training in the phone layout. Staff push notifications with generic text only (new shift published, swap decision, a family message waiting, call-out request), quiet hours and per-kind choices, off until the director enables them and held while `test_mode` is on.

## Rules that stay
- Sign-in stays cookie plus two-step code for staff; no new roles; the same route permissions. Tests must prove a teacher session cannot reach finance, billing, other rooms' private data it is not allowed to see, or the Family messages oversight screen.
- Business numbers go in the settings table. Notifications never include names, health details or message words.
- No time clock, location, analytics or ad tools on phones. Nothing private cached on the device.
- Fake data only in dev and tests. Playwright phone-size smoke tests and accessibility scans for each new screen; backend tests for each new endpoint.

## Honest limits
Not tested on real phones. A native store app for staff is a later decision after the pilot; the Phase 13 sign-in and push work was built for parents and would need a staff version.

## Questions for the director
1. Do teachers use their own phones or center-owned devices? (affects the idle lock and policy wording)
2. May substitutes use the app? (planned yes, same screens)
3. Which room does a teacher see by default: the room on today's published shift (planned) or all rooms?
