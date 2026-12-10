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

## 13b: native push (not started)

Add a device-token table and APNs and FCM providers behind the existing push provider interface. Same rules as web push: generic text only, quiet hours, per-kind switches, test mode holds everything.

## 13c: links, account deletion request, store forms (not started)

Universal Links and App Links files (invite, payment return, open on the right tab); an in-app "request account deletion" that creates an office task; privacy policy text and data-safety answers for the attorney.

## Rules

Same as every phase: one step at a time, stop for approval, business numbers in settings, test mode on by default, fake data only.
