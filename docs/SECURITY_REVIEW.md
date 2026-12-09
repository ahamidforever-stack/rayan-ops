# Security review (Phase 5)

Scope: the whole app as of Phase 5. Method: read the code paths that handle sign-in, sessions, roles, uploads, public links and outgoing messages; automated tests that keep the main rules true; dependency audits (`pip-audit` clean; `npm audit` below).

## What is checked automatically (`backend/tests/test_security.py`)
- Every route refuses a request with no login, except a short public list (health check, sign-in, calendar feed link, tour-booking webhook, unsubscribe link, kiosk). A new open route fails the test until someone adds it deliberately.
- A teacher and a cook are refused on every manager route, with every method.
- Security headers are on every response; API responses are not cached.
- Changing a password signs out every other device; a session older than a reset is refused.
- Production refuses to start with a default or short `SECRET_KEY`, the default seed password, SQLite, or an unknown email provider.
- API documentation pages are off in production.

## Findings and what was done
| # | Finding | Severity | Status |
|---|---|---|---|
| 1 | A stolen session cookie stayed valid for 12 hours even after a password change | Medium | Fixed: sessions carry an issue time; a password change or admin reset invalidates older ones (migration 0007) |
| 2 | No browser security headers | Medium | Fixed: CSP, frame denial, nosniff, referrer policy, no-store on personal data, HSTS in production |
| 3 | App could start in production with the development secret key | High | Fixed: start-up refuses (see above) |
| 4 | Interactive API docs would be public in production | Low | Fixed: off in production |
| 5 | Login attempt limit is kept in memory: it resets when the app restarts and is per process | Low | Accepted; add the nginx `limit_req` rule in `deploy/nginx.conf.example`. Passwords are hashed with Argon2, managers need a second step |
| 6 | `npm audit`: vite and esbuild advisories | Low here | Accepted: they affect only the development server (`npm run dev`), which is never exposed; production serves the built static files |
| 7 | Backups contain children's and staff records | Medium | Mitigated: optional encryption (`BACKUP_PASSPHRASE`), checksums, restore test; keep copies off the server |
| 8 | Calendar feed links are secret URLs (anyone with the link can read that person's feed) | Low | Accepted by design; each person can regenerate or remove theirs; tours show the parent's name only |

## Already in place from earlier phases (re-checked)
- Passwords: Argon2, 12-character minimum, forced change of temporary passwords.
- Two-step sign-in (authenticator app) required for admin, director and office assistant.
- CSRF double-submit token on every browser write; cookies are HTTP-only, SameSite=Lax, Secure in production.
- Roles enforced on the server for every route; pay data limited to managers; staff see their own hours without pay.
- Time clock: tablets need a device token (and optional allowed IP list); PINs are Argon2 hashed with lockout; badges stored as hashes; time records are never deleted, only voided, with an audit entry.
- Uploads: PDF/PNG/JPEG only (checked by file content, not name), size limit from settings, stored under random names outside the web root.
- Audit log for sign-ins, changes, exports and corrections.
- SQL: all queries go through the ORM (no string-built SQL).
- Messages: test mode on by default; templates need the director's approval; unsubscribe links on family email; no health details are ever stored or sent.

## Still to do before real use (owner: whoever deploys)
1. Set `ENV=production`, a random `SECRET_KEY` (at least 32 characters), PostgreSQL, HTTPS (see `deploy/nginx.conf.example`).
2. Run behind the web server rate limit for `/api/auth/login`.
3. Turn on encrypted off-site backups and do one restore drill (RUNBOOK).
4. Ask an outside person to try the sign-in and the role rules once before go-live (the checks above are not a substitute for a human review).

## Phase 8: parent portal
- Three auth dependencies: `any_user` (me, status, password), `current_user` (staff only, refuses parents), `parent_user` (parents only). `tests/test_phase8.py` calls every route as a parent.
- Invite links are signed, expire, and are invalidated by the password change.
- Health values never reach logs, emails or audit values; unknown fields are rejected on parent updates.
- Parent check-out is limited to guardians marked can-pickup.

## Phase 9
- Incident text, care notes and messages are kept out of audit values, logs and emails (tests assert a marker string never appears).
- Parents see an incident only after it is shared, and only for their own child; acknowledging someone else's child answers not found.
- The cook role is limited to meal records (checked by the staff-route sweep).
- Parent message volume is limited by a setting.
- Photos: type and size checked, decoded and re-encoded (location and camera data removed, oversized images refused), served only to signed-in staff or the child's own parents after the day is sent, with no-store caching. Consent is checked on every upload. Tests cover location removal, wrong-family access and withdrawn consent.

## Phase 10: e-sign
- Text frozen and SHA-256 fingerprinted when sent; signing re-checks it. Signing needs the password again with throttling. Only named signers can see or sign. Center signing limited to director and admin. Audit entries carry ids and actions only. PDFs are served with no-store caching. Tests cover tampering, expiry, wrong family, non-signers and role limits.

## Phase 11: payments
- Card and bank details never touch this system (Stripe-hosted pages). We store Stripe ids, brand, last four, expiry.
- Webhook: public but signature-verified; 404 unless Stripe is on; events recorded once by id; unknown checkout sessions ignored (we never trust metadata); payment recorded once per Stripe payment id (unique).
- Auto-pay: consent text hashed and stored with time and network address; idempotency key per invoice and day plus a unique (invoice, day) row as a lock; retry limit; parent can turn off any time.
- Live Stripe keys refused unless `STRIPE_ALLOW_LIVE`; production checks fail on a missing key or webhook secret, a non-https return address, or a live key without the flag; the fake provider is refused whenever it is used in production.
- The practice payment endpoint exists only for the fake provider outside production and only for the signed-in parent's own sessions.
- Money screens are director and admin only (route sweep tests). Parents see only their own invoices; another family's invoice answers "not found".
- Audit entries carry ids, actions and counts, never card data, amounts of other families, or Stripe ids (tests check).
