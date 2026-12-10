# Parent mobile app: developer handover

Audience: a mobile developer (or agency) asked to build a store app (iOS and Android) for families. Read this first, then the documents listed at the end. All data in the repo is fake.

## 1. What exists today

A production-ready **installable web app (PWA)** for parents, built with React 18 and strict TypeScript (`frontend/src/Portal.tsx` and neighbours), served by the same FastAPI backend as the staff app. It already does everything below. A store app should match this behaviour first and add native feel second.

| Area | What the parent can do |
|---|---|
| Home | List of their children, today's status, unread badge, one page per child |
| Check in/out | If the director turns it on (`parent_checkin_enabled`) |
| Daily updates | Read each day's entries, summary and photos (only if photo consent is on) |
| Announcements | Center-wide or room news, with photos |
| Messages | One conversation per child with teachers. The director and admin can read them |
| Incidents | Read and acknowledge incident reports |
| Absence | One-tap report for today or up to 30 days ahead |
| One-time pickup | Ask for someone not on the pickup list; the director or admin answers |
| Paperwork | Sign agreements (typed-name e-sign, PDF), health information, upload records (PDF or photo) |
| Payments | Invoices, pay by card or bank on Stripe's hosted page, auto-pay on and off |
| Calendar | Closed days, center events, the family's own absences and pickups |
| Settings | Notifications by type, daily report email switch, photo consent per child |

## 2. First decide: is a store app needed?

The pilot decides this (`docs/PILOT_CHECKLIST.md`). The PWA works on iPhone (Home Screen install, push needs iOS 16.4 or later) and Android. A store app is worth it only if many families cannot or will not install the Home Screen app, or want store presence. The director's decision on 9 Dec 2026 was "not sure, decide after the pilot". The parent app is **English only** for now.

## 3. Recommended approach

1. **Wrap the existing web app** with Capacitor (or similar) for a first store release: same React code, native shell, native push, secure storage, store listing. Lowest cost and risk, one codebase to keep correct.
2. A full native rewrite (React Native, Flutter or Swift/Kotlin) only if the pilot shows a clear need. The API is the same either way.

Apple may reject an app that is only a website (guideline 4.2 minimum functionality). A wrapped app should use real native features: push notifications, camera for record upload, Face ID unlock, and Universal Links.

## 4. What the backend needs before a native app works

These are **not built yet**. They are the work for the backend side of Phase 13.

1. **Token sign-in for native clients. BUILT in Phase 13a** (see `docs/PHASE_13_PLAN.md` and section 5 below). For reference, web sign-in sets two cookies: `session` (HttpOnly, signed, 12 hours) and `csrf_token`; every unsafe request must send header `X-CSRF-Token` equal to the cookie. A wrapped app in a web view can keep using cookies. A true native client should get a bearer token flow (short access token plus refresh token stored in Keychain/Keystore) so it does not depend on cookies. Needs: new endpoints, revocation on sign-out and password change, and a tested rule that bearer calls skip CSRF but nothing else.
2. **Native push. BUILT in Phase 13b** through Firebase Cloud Messaging (covers iPhone and Android): register with `POST /api/parent/push/device`, remove with `.../device/remove`, same rules as below. Not yet proven against the real Firebase service. For reference, web push is with VAPID (`services/push.py`, tables `push_subscriptions`, `push_prefs`, `push_messages`). Add a device-token table and an APNs/FCM provider behind the existing provider interface. Keep the existing rules: generic text only, quiet hours, per-kind preferences, closure and test always on, expire old messages, test mode holds everything.
3. **Universal Links and App Links. BUILT in Phase 13c** (files published once the app identifiers are set in `.env`; see the runbook). Needed for the invite link (`/?invite=<token>`), the return from Stripe (`/?pay=done&session_id=...`) and opening a notification on the right tab (`?tab=`).
4. **Account deletion in the app. BUILT in Phase 13c** (`GET/POST /api/parent/account-deletion`, `POST .../cancel`; the center completes it). Apple requires it. Needs a director-approved process because child records have legal retention; at minimum "request deletion" that creates a task for the office.
5. **Privacy policy and data safety forms. DRAFTED** in `docs/STORE_PRIVACY_DRAFT.md`; the attorney must review. Children's data and photos. Do not add analytics or ad SDKs.
6. **Two-step sign-in for parents** is not required today (`Role.MFA_REQUIRED` covers staff). Consider optional passkeys or device biometrics rather than codes.

## 5. API summary

Base: same host as the web app, paths under `/api/parent` plus `/api/auth`. Errors are JSON `{"detail": "<message safe to show>"}` with 401, 403, 404, 422 or 429. Full list with schemas: `docs/reference/API.md` and `docs/reference/openapi.json` (generated from code; do not edit by hand).

### Sign-in and account
- **Store app: `POST /api/mobile/login`** `{email, password, device_name, totp_code?}` returns `{access_token, refresh_token, expires_in, user}`. Send `Authorization: Bearer <access_token>`; no CSRF header. When it expires (or on 401), `POST /api/mobile/refresh` `{refresh_token}`; every refresh token works once, so always store the newest. `POST /api/mobile/logout` `{refresh_token}`; `GET /api/mobile/devices`; `DELETE /api/mobile/devices/{id}`. Parents only. Keep both tokens in Keychain or Keystore. If a refresh answer is 401, show the sign-in screen.
- Web (cookies):
- `POST /api/auth/login` body `{email, password}` sets cookies. 429 after repeated failures (15-minute lock).
- `GET /api/auth/me`, `POST /api/auth/logout`, `POST /api/auth/password`.
- New parent: the office makes an invite link (`/?invite=<token>`, valid `portal_invite_days`); the parent sets a password. A new account may be forced to change password first (403 `password_change_required`).

### Screens and endpoints
| Screen | Endpoints |
|---|---|
| Home | `GET /api/parent/me` (guardian, children with `today` status, unread count, `checkin_enabled`), `GET /children/{id}/attendance` |
| Check in/out | `POST /children/{id}/check-in`, `POST /children/{id}/check-out` |
| Updates | `GET /children/{id}/updates?days=`, `GET /children/{id}/photos/{photo_id}`, `PUT /children/{id}/photo-consent` |
| Announcements | `GET /announcements`, `GET /announcements/photos/{photo_id}` |
| Messages | `GET` and `POST /children/{id}/messages` |
| Incidents | `GET /children/{id}/incidents`, `POST /children/{id}/incidents/{iid}/acknowledge` |
| Absence | `GET` and `POST /children/{id}/absences`, `POST /children/{id}/absences/{rid}/cancel` |
| Pickup | `GET /children/{id}/pickups`, `GET` and `POST /children/{id}/pickup-requests`, `.../{rid}/cancel` |
| Paperwork | `GET /children/{id}/contracts`, `.../{cid}`, `.../{cid}/sign`, `.../{cid}/decline`, `.../{cid}/pdf`; `GET` and `PUT /children/{id}/health`; `GET` and `POST /children/{id}/documents` (multipart: `kind`, `file`) |
| Payments | `GET /invoices`, `GET /invoices/{id}`, `POST /invoices/{id}/pay` (returns a Stripe-hosted URL), `POST /checkout/{session_id}/sync`, `GET /autopay`, `POST /autopay/setup`, `POST /autopay/off` |
| Calendar | `GET /calendar?days=` |
| Settings | `GET` and `PUT /preferences` (daily report email), `GET /push`, `POST /push/subscribe`, `POST /push/unsubscribe`, `PUT /push/preferences`, `POST /push/test` |

A parent can only reach their own children and invoices (checked on every route; `tests/test_security.py` and `tests/test_phase8.py` prove it). Never loosen this.

## 6. Rules the app must keep

- **No payment details in the app.** Card and bank entry happens only on Stripe's hosted page (open in the system browser or an in-app browser tab, then return by link). Apple allows real-world service payments outside in-app purchase, but confirm with the current App Store guidelines when you submit.
- **Generic notifications.** Never put a child's name, message text or health details in a notification (the server sends fixed wording; the client must not add to it).
- **Photos:** show only what the API returns; never save to the camera roll automatically; no sharing buttons that bypass the app.
- **No caching of private data on the device** beyond the signed-in session. Lock on background if the family enables biometrics. Clear everything on sign-out.
- **No analytics, ad, or tracking SDKs.** Crash reporting only if it excludes personal data and is disclosed.
- **English only** until native Spanish and Arabic review is done. Keep all text in a strings file so translation is possible later.
- **Test mode:** the server holds outgoing email, text and push for real people while `test_mode` is on. Do not work around it.
- Accessibility: large touch targets (44 pt), dynamic type, VoiceOver and TalkBack labels, contrast AA. The web app already passes automated WCAG 2.1 AA scans; keep that bar.

## 7. Business rules worth knowing (all values live in Settings, never in code)

- Absence report: any hour, up to `absence_max_days_ahead` days ahead; refused if the child is already checked in or the day is closed.
- One-time pickup: up to `pickup_request_max_days_ahead` days ahead; only the director or admin approve; an approved person is valid on that one day only; the family is notified of the answer.
- Documents: PDF or image, up to `family_document_max_mb`; photos are re-encoded (location data removed); staff accept or send back; accepting does not change the health record.
- Messages: a family can send up to `parent_message_max_per_day`; the center aims to answer within `message_reply_target_hours`.
- Photos appear only for children with `photo_consent` on; if consent is turned off later, existing photos are hidden.
- Quiet hours apply to notifications; urgent announcements (director and admin only) may bypass them if the setting allows.

## 8. Running it locally

```
make dev        # backend, worker and frontend with fake data
make seed       # demo center (fake)
make test       # backend tests
cd frontend && npx playwright test   # browser tests (needs Chrome)
```
Demo parent: `demoparent01@demo.example` (password from the seed settings in `.env.example`). Demo staff: `teacher@demo.example`, `director@demo.example` (two-step). Online payments run in practice mode with a fake checkout page; push runs with a fake provider that records messages. Never use real children, parents or staff data in a dev or test environment.

## 9. Definition of done for a store app

1. Every row in section 1 works against the real API, English only.
2. A new family can go from invite link to first daily update without help (use the pilot tasks).
3. Push for each kind in `services/push.py` (`KINDS`) arrives, opens the right screen, and honors quiet hours and per-kind switches.
4. Security: parent isolation tests pass; bearer tokens are revocable; nothing private in logs, caches or notifications; no third-party SDKs that collect data.
5. Accessibility checks on both platforms pass; VoiceOver and TalkBack walkthroughs recorded.
6. Backend additions from section 4 are covered by tests and `make docs` is regenerated.
7. Store listing, privacy policy and data-safety forms approved by the director and attorney.

## 10. Open questions for the director before work starts

1. Wrap the web app (recommended) or full native rewrite? Budget and timeline?
2. Who owns the Apple and Google developer accounts (the center, under its legal name)?
3. App name and icon (current icon is a plain placeholder: teal square with "R").
4. Account deletion policy for families who leave.
5. Do families want biometric unlock?
6. Which launch phone versions to support (suggest iOS 16.4+ and Android 10+)?

## 11. Documents in this package

| File | Use |
|---|---|
| `docs/PARENT_APP_HANDOVER.md` | This file |
| `docs/PHASE_12_PLAN.md` | What was built for parents and why, with the director's decisions |
| `docs/PILOT_CHECKLIST.md` | How the pilot will decide whether a store app is needed |
| `docs/PHOTO_CONSENT_DRAFT.md` | Draft photo consent wording (attorney review pending) |
| `docs/PHASE_13_PLAN.md`, `docs/STORE_PRIVACY_DRAFT.md` | Backend work for the store app and the draft store privacy answers |
| `docs/reference/API.md`, `openapi.json` | Every endpoint and schema |
| `docs/reference/DATA_MODEL.md` | Every table and column |
| `docs/reference/SETTINGS.md` | Every business setting |
| `docs/ARCHITECTURE.md`, `docs/SECURITY_REVIEW.md`, `docs/ACCESSIBILITY.md` | How it fits together, security posture, accessibility bar |
| `docs/HANDOVER.md`, `docs/RUNBOOK.md` | General developer and operations handover |
| `docs/BUSINESS_SCOPE_AND_PROCESS.md` | The business behind the features |
| `frontend/src/Portal.tsx`, `FamilyTools.tsx`, `Notifications.tsx`, `Install.tsx` | The parent web app's source: the behaviour to match |
| `frontend/e2e/phase12*.spec.ts` | Browser tests that describe the parent flows step by step |
