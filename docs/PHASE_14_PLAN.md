# Phase 14 plan: teacher phone app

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

## 14a built (10 Dec 2026), awaiting approval
- Teachers and substitutes on a phone-width screen (700 px or less) now get the phone app: bottom tabs **Today, Care, My day, More**. Today shows the room(s) on their published shift today (or every room if they have none, with a tick box to show every room), each child as a card with status, allergy/medication/diet badges, big **Check in**, **Absent**, **Check out** buttons (check out still asks who is picking up, from the allowed list only), and the room's live status (children here, teachers clocked in of needed; "short" is shown in red). Care, My day, Incidents, Announcements, Safety checks, Meals, My training and requests and Add to Home Screen reuse the existing screens inside the phone layout. "Open the full site" switches to the desktop layout for the session. Office, director, admin and cook keep the existing layout.
- New: `GET /api/staff-app/today` (floor roles only): my shifts today, my rooms, room counts, `idle_lock_minutes`. No names in the answer. New setting `staff_idle_lock_minutes` (default 10, 0 turns off, director confirms): the app signs the person out after that long without use, including time in the background.
- Tests: 5 backend (`tests/test_phase14a.py`), 3 phone-size browser tests (`e2e/phase14a.spec.ts`: tabs and accessibility scan, no manager screens, office unchanged, idle sign-out).
- Not done yet by design: messages inbox and incident quick form (14c), quick tap care entries and camera photos (14b), staff notifications (14d). Not tried on a real phone.

## 14a approved 10 Dec.

## 14b built (10 Dec 2026), awaiting approval
- **Care tab on the phone** (`frontend/src/StaffCare.tsx`, no backend change): children checked in today, only the room(s) on the teacher's shift unless "Show every room" is ticked. Tick one child, several, or **Select everyone**, pick what happened (Nap, Diaper, Potty, Bottle, Meal, Mood, Activity, Note) and tap a ready answer (for example Nap 60 min, Diaper Wet, Meal Ate most, Bottle 4 oz); Activity and Note take a short typed line. Buttons stay off until a child is ticked and while a save is in progress, so a double tap cannot add twice. An **Undo** appears after each add and removes exactly what was just added. Children not checked in, or whose day was already sent, are skipped and named.
- **One child's day:** the list of that child's entries (Remove until the day is sent), photos, the short message to the family and **Send day to family**.
- **Photos:** only for children whose family agreed to photos (shown plainly when not); one child per photo; the file picker offers the camera or the photo library on a phone. The server still re-encodes photos, removes location data and refuses a child without consent.
- Uses the existing, already tested care endpoints (`/api/care/day`, `/bulk`, `/children/{id}/entries`, `/photos`, `/publish`). New browser test `e2e/phase14b.spec.ts` (taps, disabled until ticked, undo, child page, accessibility scans).
- Not tested on a real phone camera. Messages stay on the desktop Daily care screen until 14c.

## 14b approved 10 Dec.

## 14c built (10 Dec 2026), awaiting approval
- **Messages tab** (new fifth tab, with a count of families waiting): families whose last message has no reply yet, longest wait first, with New and Late badges (late uses `message_reply_target_hours`). Open one to read the thread and reply; or choose any child under "Write to a family". New endpoint `GET /api/care/messages/waiting` (teachers and substitutes only; no message text; reading the list marks nothing read). Directors and admin still supervise everything on the Family messages screen. Any teacher can answer any family, as before.
- **Incidents on the phone** (More, Incidents; `StaffIncidents.tsx`): a short report form (child, type, how serious, where, what happened, what you did, medical attention) using the same rules and the same endpoints as the desktop screen, then cards for the last 14 days with the "Parent not told yet" warning and big buttons to record how the parent was told (in person, phone, in the app, email) and to share it in the app.
- Tests: 3 backend (`tests/test_phase14c.py`, and the security sweep lists the new route), 2 phone browser tests (`e2e/phase14c.spec.ts`, with accessibility scans on the new screens).
- Not done: staff notifications when a family message arrives (14d). Not tried on a real phone.

## 14c approved 10 Dec.

## 14d built and approved (10 Dec 2026)
- **My day on the phone:** the My day tab shows today's room tasks and the week's schedule (shifts, swaps, hours) with larger buttons and tables that scroll inside their box instead of widening the page. The same rules as before.
- **Staff notifications** (More, Notifications): same web-push method as the parent app, separate on/off setting **`staff_push_enabled`** (off by default, director confirms; nothing real is sent while `test_mode` is on, then it is recorded as "held"). Four types a teacher can switch off: **schedule published or changed** ("Your schedule has been updated."), **shift swap updates** ("A shift swap needs your attention."), **family message waiting** ("A family message is waiting for a reply.", sent only to staff with a published shift today), **cover or call-out change** ("A shift change needs your attention."). Text is fixed and generic: no names, rooms, times or message words. Quiet hours apply. A notification opens the right tab (Messages or My day).
- **Where it fires:** publishing a schedule; a swap requested, accepted (managers), decided, or declined; a call-out that names a replacement; a family message arriving. Not built: urgent closure notices to staff (announcements still go to families only), reminders before a shift starts.
- New endpoints under `/api/staff-app/push` (state, subscribe, unsubscribe, preferences, test), teachers and substitutes only. Parent and staff notification choices are separate lists and cannot set each other's.
- Tests: 6 backend (`tests/test_phase14d.py`, plus the security sweep lists the new routes), 3 phone browser tests (`e2e/phase14d.spec.ts`).
- Not tried on a real phone or with real push keys. Real delivery needs HTTPS, the same push keys as the parent app, `staff_push_enabled` on, test mode off, and an iPhone must have the app on the Home Screen. Native (Firebase) push for staff is not built.

## Phase 14 summary (complete, approved 10 Dec 2026)
14a to 14d together give teachers and substitutes a phone app (web app) with Today, Care, Messages, My day and More. What remains outside the code: the director's decisions on own phones vs center devices, substitutes, and default room; staff pilot on real phones; native store app only if the pilot shows a need.
