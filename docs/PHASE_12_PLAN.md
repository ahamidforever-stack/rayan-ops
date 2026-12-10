# Phase 12 plan: parent mobile app (installable app, Brightwheel-style)

Status: **12a approved; 12d approved; 12e approved. Phase 12 is complete.** Nothing is built yet.

Roadmap: Phases 0 to 11 and the time clock are done. **Phase 12 (this)** makes the parent side feel like the app parents already use. Phase 13 (optional) puts the same app in the Apple and Google stores.

## Why
Parents are used to Brightwheel: they open an app on the phone, see their child's day, get a notification, message the room and pay. A web page they must remember to visit will feel like a step backwards. So the parent side becomes a phone-first app with notifications. It is the same system, the same login rules and the same data as the web portal. No second system.

## Approach in two steps
1. **Phase 12: installable app (PWA).** Parents add it to the home screen from the browser (or from a link or QR code). It opens full screen with the Rayan icon, remembers the login, and sends push notifications. Works on iPhone (iOS 16.4 or newer, after "Add to Home Screen") and Android. One codebase, no store review, fixes reach everyone at once.
2. **Phase 13 (only if wanted): store apps.** The same app wrapped for the App Store and Google Play so it can be found by searching. Needs an Apple developer account (yearly fee), a Google Play account (one-time fee), store review, a privacy policy page and screenshots. Decide after the pilot.

## What parents get (Phase 12)
1. **Today.** Is my child checked in; who dropped off and picked up and when; meals, naps and diapers from daily care; the day's activity note.
2. **Photos and daily report.** A teacher posts a short note and photos for a child or a room. Parents see only their own child's items. Photos appear only for children with photo consent on file.
3. **Messages.** Parent writes to the center or the child's room; replies from the office or the room's teachers. Teachers never see other families' conversations. Messages are not instant chat: they arrive as a notification and a thread.
4. **Announcements.** Closures, events, reminders, to everyone or one room.
5. **Absence report.** One tap "my child is out today" with a reason. Goes to the room and the office.
6. **Pickup people.** See the authorized pickup list; add a one-time pickup person (needs the director or admin to confirm before it counts).
7. **Invoices and payments.** Already built in Phase 11, moved into the app layout with big buttons.
8. **Forms and documents.** Sign the agreement and consents, upload immunization records.
9. **Calendar.** Closures, tours, events.
10. **Notifications (push).** Check-in and check-out, new message, new photo or report, invoice ready, payment failed, closure. Each parent chooses which ones to get. Quiet hours come from settings and nothing is sent at night except urgent closures.

## Staff side (needed to feed the app)
- Teacher screen on a tablet or phone: post a note or photos for a child or room, one tap to mark a note as seen by parents.
- Office screen: send an announcement, answer messages, confirm one-time pickup people.
- Photo consent flag per child, shown before a teacher can attach a photo.

## Who sees what
Parents see only their own children and their own family's invoices (family part only). Teachers see only their room. Office sees all. Director and admin see and supervise all messages. Every read of a child's photo or message by staff is not logged, but every post, delete and pickup confirmation is.

## Rules
- Numbers (quiet hours, notification defaults, photo size limit, message length, how long photos are kept) live in settings, never in code.
- Notification text carries **no child name, no amounts, no details**: "New update from Rayan Academy". Details are shown only after the parent opens the app and is signed in.
- Photos are stored privately and served only through signed, short-lived links to signed-in parents of that child. No public image links. Metadata such as GPS is stripped on upload.
- Push needs the parent's permission on the phone. Nobody is forced to turn it on; email stays as the fallback.
- Login: email link or code, then the phone remembers the device. Staff accounts keep their current rules, including the authenticator code for office users.
- **Test mode stays ON by default.** In development and CI, push, email and text are held or faked. No real child, parent or staff data in the repo; seed data is fake.
- Messages and photos are never deleted by parents' requests inside the app; the center decides retention (setting) and deletion is audited.

## Technical outline
- Web manifest, icons, service worker for offline shell and push, install prompt.
- Push through the standard Web Push protocol with keys kept in environment variables; a fake sender for tests.
- New tables for messages, announcements, daily notes, photos, push subscriptions, notification preferences, absence reports, pickup requests (Alembic 0018 and later).
- Photo storage behind a small storage interface (local disk in dev and CI, object storage in production).
- Phone-first layout of the parent portal: bottom navigation (Today, Messages, Pay, Calendar, More), large touch targets, accessibility scans kept.
- Playwright tests at phone size; backend tests for permissions (a parent can never read another family's photo or message).

## Decisions from the director (9 Dec 2026)
1. **Photos.** A teacher picks the child first, then shares the photo with that child's parents only. Group or community photos go out as announcements (to everyone or one room) so any parent can see them. A group photo is only allowed if every child in it has photo consent on file; the teacher confirms this when posting.
2. **Messages.** Teachers answer parents directly (for their own room's families). Director and admin can see and supervise all messages.
3. **Absence reports.** Allowed at any hour.
4. **Store apps.** Not decided. Default: decide after the pilot (Phase 13 stays optional).
5. **Language.** English only for the parent app. No Spanish or Arabic work in this phase.

## Still open
- **Photo-consent wording.** Not chosen yet. A draft will be written for the director and the center's attorney to review before parents see it. It should cover: photos shared only with that child's own family in the app; group photos shared in announcements only with consent on file; no public posting or social media; parents can withdraw consent at any time; how long photos are kept.

## Progress
- **12a done (9 Dec 2026):** installable app (manifest, icons, home-screen install help), a service worker that keeps only the app shell and never stores children's data, messages or invoices, and a phone-first parent screen with a bottom menu (Today, Pay, More). Existing parent features (check-in and out, daily updates with photos and per-child photo consent, messages, incident reports, agreements, health form, invoices and auto-pay) were already built in earlier phases and now sit inside this layout. Browser tests: 30 pass, including 2 new phone tests. Not yet tried on a real iPhone or Android phone.
- **12b done (9 Dec 2026): announcements and photos.** Staff (teachers, substitutes, office, director, admin) open **Announcements**, write a title and message, send to every family or one room, and may add up to 6 photos (setting `announcement_photos_max`). For photos the teacher must tick which children are shown (children checked in today), and every one of them must have photo consent or nothing is sent; the error names the children without consent. If a family later withdraws consent, the photos disappear for all families at once (the post stays) and staff see a notice. Photos are re-encoded to remove location data and are served only to signed-in staff or to families who may see that announcement; no public links. Families see **News from the center** at the top of Today for 30 days (setting `announcement_visible_days`); room posts reach only families whose child is in that room. The author or the office can take a post down. Photos of one child for that family only stay in Daily care (already built). Every post and take-down is audited (ids and counts only). New migration 0018. Tests: 9 new backend tests, 1 new browser test.
- **12c done (9 Dec 2026): messages and supervision.** Family and teacher messages already existed (one thread per child, teachers reply, one email an hour with no message text). New: a **Messages** tab in the phone app with a count of unread replies, written to each child's teachers; a **Family messages** screen for the **director and admin only** that lists every conversation, shows how long a family message has waited, and flags it **late** after `message_reply_target_hours` (24 by default). The screen is read only, never marks a message as read for the teachers, and each time a conversation is opened the audit trail records who looked and never the words. The office, teachers and cook cannot open it. Families can only reach their own child's thread. Teachers: any teacher or substitute can answer any family's message (the center is small and rooms are not assigned to teachers in this system); say if you want it limited to a room's own teachers. Tests: 3 new backend tests, 1 new browser test.
- **12d done (9 Dec 2026): app notifications.** Parents turn notifications on from **More** in the app and choose what they get: check-in and check-out, new messages, daily updates and photos, news from the center, invoices and payments, and urgent closures (closures cannot be turned off). The alert text is always generic ("You have a new message."): no child name, no amounts, no message words. Tapping it opens the right tab. Alerts are queued with the event and sent by the background worker, so they arrive within about a minute and a slow phone service never slows a check-in. **Off by default:** nothing is queued until the director turns on the setting `push_enabled`, nothing real is sent while `test_mode` is on (they are recorded as "held"), and quiet hours hold everything except urgent closure notices. The office, director and admin can mark an announcement **urgent** (teachers cannot). A phone that has gone away is forgotten automatically; an alert that cannot be sent is dropped after 24 hours (setting). Three provider modes: `fake` (development, tests and CI: records only), `webpush` (real, needs a key pair made with `python -m app.services.push_keys`), `off`. If left unset the mode is `fake` in development and `off` in production; `fake` set by hand in production is refused. New migration 0019 and library `pywebpush`. Tests: 17 new backend tests and 2 new browser tests. **Not yet tried on a real phone:** real delivery needs HTTPS, the keys, test mode off, and an iPhone must have the app added to the Home Screen first.
- 12e: built and tested (absence report, one-time pickup people, records upload, calendar), waiting for approval.

## Not in this phase
Store listing, live video, real-time chat, in-app billing for anything but invoices, learning-story portfolios, and automatic translation of messages.

## Proposed order inside the phase
12a app shell, install and phone layout; 12b Today, daily notes and photos; 12c messages and announcements; 12d notifications; 12e absence, pickup people, forms, calendar. I would stop for your approval after each part.


## 12f: layout polish (after reviewing Brightwheel screens). APPROVED 10 Dec

Home is a list of children (avatar, status, unread badge) with a page per child; Messages is one inbox; Payments has a balance summary; Paperwork gathers agreements, health information and records; More has the calendar, settings (daily report email switch), notifications and install help; a check-in bar appears when parent check-in is on. Skipped on purpose: parent directory (privacy), message translation (English only for now), required autopay (needs attorney review).
