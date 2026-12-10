# Phase 13 plan: backend for a store app (parents)

Why: the pilot may show families want an app-store app. The web app (Phase 12) stays the main parent app. Phase 13 adds what a native or wrapped app needs on the server, in small approved steps. Nothing here changes how the web app works.

## 13a: token sign-in (built)

- `POST /api/mobile/login` (email, password, device name, optional two-step code) gives an access token (15 minutes, setting `mobile_access_minutes`) and a refresh token (60 days unused, `mobile_refresh_days`).
- `POST /api/mobile/refresh` swaps the refresh token for a new pair. Each refresh token works once. If an old one is shown again, that phone's session is closed (it was copied).
- `POST /api/mobile/logout` signs one phone out. `GET /api/mobile/devices` lists the parent's phones; `DELETE /api/mobile/devices/{id}` signs one out. At most `mobile_max_devices` (5); the oldest is signed out.
- Send `Authorization: Bearer <access token>` to any `/api/parent/*` route and to `/api/auth/password`. No CSRF header is needed with a token. If a token is sent, cookies are ignored.
- **Parents only.** Staff accounts cannot sign in this way, and a token never works on staff routes. The login answer for a staff account is the same as for a wrong password.
- A signed-out phone stops working at once (the server checks the session on every call). A password change or reset signs out all other phones. A deactivated account stops working at once.
- Refresh tokens are stored only as a hash. Sign-ins and token reuse go to the audit log.

## 13a approved 10 Dec.

## 13b: native push (built)

- One provider for both phones: Firebase Cloud Messaging (it delivers to iPhone through Apple). `NATIVE_PUSH_PROVIDER` is `fake` in development, `off` by default in production, or `fcm` with `FCM_PROJECT_ID` and `FCM_SERVICE_ACCOUNT_FILE` (key file stays on the server, never in the repo).
- The app registers a phone token with `POST /api/parent/push/device` `{platform: ios|android, token}` and removes it with `POST /api/parent/push/device/remove`. At most 5 phones per parent. A token belongs to one account at a time.
- Same rules as web push: fixed generic text only, the screen to open travels as data, quiet hours, per-type switches, closure and test always on, test mode and `push_enabled` hold everything, old messages expire, dead tokens are forgotten.
- A phone's token is deleted when that phone is signed out, when the password is changed or reset, when the session is closed for reuse, and when Firebase says it is gone.
- The worker sends web and phone notifications in the same minute step. Counts on the director's screen include both.
- **Not proven against the real service.** Tests use a stand-in for Firebase. The first real check is a test notification to a real iPhone and Android phone with a test family account.

## 13b approved 10 Dec.

## 13c: links, account closing, store forms (built, approved 10 Dec)

**Phase 13 backend work is complete (13a, 13b, 13c approved).** What remains is outside the repo: developer accounts, app name, attorney review, real-phone tests.

- Universal Links and App Links files are published only when `IOS_APP_ID`, `ANDROID_PACKAGE` and `ANDROID_CERT_SHA256` are set; otherwise "not found". Covered links: invite, payment return, notification tab.
- Account closing: `POST /api/parent/account-deletion` (also in the web app: More, Close my account); one open request at a time; the parent can cancel it. The director or admin answers in Family desk. Completing it removes the login, signs out phones, forgets notification devices and unlinks the family entry from the login. Child records, agreements, billing history and the family contact entry are kept on purpose (licensing and tax rules). Declining needs a reason the parent can read.
- `docs/STORE_PRIVACY_DRAFT.md`: data inventory, Apple privacy answers, Google data-safety answers, a plain-language privacy policy and the questions for the attorney. Draft only.

## Rules

Same as every phase: one step at a time, stop for approval, business numbers in settings, test mode on by default, fake data only.
