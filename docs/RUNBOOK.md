# Runbook: running the Rayan Academy Operations Platform

For whoever hosts and looks after the system. Plain steps, nothing clever.

## 1. Parts
| Part | What it is | How it runs |
|---|---|---|
| API | FastAPI app (`app.main:app`) | `uvicorn app.main:app --workers 2` behind the web server |
| Worker | follow-ups, training and staffing alerts, sends queued email | `python -m app.worker` (one copy only) |
| Database | PostgreSQL 16 | managed or on the server |
| Files | certificate uploads (`UPLOAD_DIR`) | a persistent folder that is backed up |
| Web | built frontend (`npm run build` gives `frontend/dist`) | served by nginx, see `deploy/nginx.conf.example` |

Use at least 2 API workers: the schedule solver takes about 30 seconds and should not block others (the load test checks this).

## 2. Settings in the environment (`.env`, never committed)
`ENV=production`, `SECRET_KEY` (random, 32+ characters), `DATABASE_URL` (PostgreSQL), `EMAIL_PROVIDER=postmark`, `POSTMARK_TOKEN`, `SEED_PASSWORD` (not the default), `UPLOAD_DIR`, `SMS_ENABLED=false`, `BACKUP_PASSPHRASE`. In production the app refuses to start if any of the first four are unsafe.

## 3. First deployment
1. Create the database and user. Set `.env`.
2. `alembic upgrade head`.
3. `python -m app.seed` (rooms, ratios, statuses, templates, training types, sample classroom routines, and the first director and office accounts from `FIRST_DIRECTOR_EMAIL` and `FIRST_OFFICE_EMAIL`, each with the temporary `SEED_PASSWORD`). It never loads demo data in production and is safe to run again; the Docker file runs it on every start.
4. Start API and worker. Build and publish the frontend. Open `/healthz`: it should say `{"ok":true}`.
5. Director signs in, changes the temporary password, scans the two-step code.
6. Follow `docs/EMAIL_SETUP.md` before any real email. Test mode stays ON until the director has approved templates and read a test email.
7. Director confirms the settings marked "needs confirmation" (ratios, forecast chances, overtime, retention) against Iowa HHS rules and the accountant. See `docs/ASSUMPTIONS.md`.
8. Set a real `payroll_period_anchor` (a Monday that starts a pay period). Pair the time-clock tablets (Time clock, Tablets) and set staff PINs.

## 4. Backups
- Nightly (cron on the server): `cd /opt/rayan-ops/backend && BACKUP_PASSPHRASE=... python -m app.backup create /var/backups/rayan && python -m app.backup prune /var/backups/rayan`
- Retention is in Settings (`backup_keep_days` 30, `backup_keep_months` 12).
- Copy `/var/backups/rayan` off the server every night (another provider or a drive kept elsewhere). A backup on the same machine does not survive losing the machine.
- Keep the passphrase in two safe places (director and one other). Without it an encrypted backup cannot be opened.
- Check a backup: `python -m app.backup verify /var/backups/rayan/rayan-backup-YYYYMMDD-HHMMSS`.

## 5. Restore (and the drill)
Do the drill every quarter and after any big change: restore to a spare database, never over the live one.
```
createdb rayan_restore
python -m app.backup restore /path/to/rayan-backup-... \
   --target-url postgresql+psycopg://USER:PASS@HOST/rayan_restore --upload-dir /tmp/restored-uploads
```
It checks the files, restores, then compares row counts with the backup and prints the result. Open the app against the restored database (`DATABASE_URL=...`) and look at Leads and Staff.
Real disaster (live database lost): stop API and worker, create an empty database, run the same command with the new database as target, point `DATABASE_URL` at it, start API and worker. Add `--yes-overwrite` only when the target really is the live database. Email sent after the backup time may need to be checked in the message log to avoid sending a duplicate.
The last drill: PostgreSQL 16, encrypted backup, 30 tables, 401 rows, all counts matched (Phase 5 build).

## 6. Upgrades
1. `make backup` (or the cron command) and confirm it verifies.
2. Pull the new code, `pip install -r requirements.txt`, `npm ci && npm run build`.
3. `alembic upgrade head`; restart API and worker; open `/healthz`; sign in and open Dashboard.
4. If it goes wrong: stop, restore the backup (section 5), start the old code.

## 7. Everyday care
- Worker alive? Messages stay `queued` if not. Look at Email review and the message log; failures retry with back-off, then show as failed.
- Alerts: urgent staffing emails go to the director and office assistant; the worker checks every 5 minutes (`forecast_alert_minutes`).
- A tablet is lost or replaced: Time clock, Tablets, delete it (its token stops working at once), pair a new one.
- Someone leaves: Staff, make inactive (they cannot sign in; their records stay).
- Password problem: admin sets a new temporary password; the person must change it; all their old sessions end.
- Suspected misuse of an account: reset its password (ends all sessions), check the audit log, tell the director.
- Payroll (every other Friday): Time clock, Hours and pay: fix forgotten punches ("Set hours for a day"), download the payroll CSV, enter or import in Gusto.
- Records: time records and audit entries are never deleted by the app. Keep them as long as the accountant and labor rules say.

## 8. Load and limits
Tested with 25 staff, 100 leads and 3 people using the app while a schedule was being built: slowest screen about 1.5 seconds, solve about 30 seconds (`make loadtest`). More than about 10 people at once on one small server will feel slow; add API workers first.

## 9. Text messages
Built but OFF. See `docs/SMS.md` for what must be true before it is switched on.

## 10. Who to ask
Fill in: hosting provider and login owner, domain registrar, email provider account owner, the person who can restore a backup, the accountant, the Iowa HHS licensing consultant.

## Docker on one server (optional)
`deploy/docker-compose.prod.yml` runs the database, API (2 workers), worker and nginx. Steps: copy `deploy/env.production.example` to `.env` and fill it in, build the frontend (`cd frontend && npm ci && npm run build`), then `docker compose -f deploy/docker-compose.prod.yml --env-file .env up -d --build`. Put HTTPS in front. This file has not been run end to end; try it on a staging copy first and report any problem.

## Upgrading an existing installation to Phase 6
1. Back up first (section 4).
2. `alembic upgrade head` (adds the classroom task tables), then `python -m app.seed` (adds the `daily_task_summary` template and the sample routines; nothing existing is changed).
3. The director opens Room tasks, edits and confirms each room's routine, and approves the `daily_task_summary` template under Rooms and templates.
4. Restart the API and the worker.

## Upgrading an existing installation to Phase 7
1. Back up first (section 4).
2. `alembic upgrade head` (adds `child_billing` and `expenses`), then `python -m app.seed` (adds the two new settings; nothing existing is changed).
3. The director sets the weekly amounts for each enrolled child (Finance, Revenue by child), enters overheads and the director's salary, confirms the employer-cost percentage in Settings, and checks that every clocked person has an hourly rate.
4. Restart the API.


## Upgrading to Phase 8
`make migrate` (adds migration 0012). Review the four new settings in the Settings screen. No parent can sign in until the office creates a portal link.

## Upgrading to Phase 9
`make migrate` (migration 0013), then `make seed` to add the three new email templates and the four sample checklists. Approve the templates in Email review before expecting emails. Review the settings `cacfp_meals` and `cacfp_pattern` with your CACFP sponsor.
Phase 9 add-on (photos, room-wide entries): `make migrate` also applies migration 0014. Database size grows with photos; check backup size after a few weeks.

## Upgrading to Phase 10
`make migrate` (migration 0015), then `make seed` for the sample wording and the "agreement ready" email template. Have an attorney review the wording, approve it as director, and set `center_legal_name` in Settings.

## Upgrading to Phase 11
1. Back up. `make migrate` (migration 0016), then `make seed` for three new email templates (invoice ready, payment received, payment failed). Approve them in Email review.
2. Stay in practice mode (`PAYMENTS_PROVIDER=fake`) until you are ready to test with Stripe.
3. **Stripe test mode:** create a Stripe account, copy the test secret key (`sk_test_...`), create a webhook endpoint at `https://YOUR-HOST/api/webhooks/stripe` for the events `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `payment_intent.succeeded` and `payment_intent.payment_failed`, copy its signing secret, and set `PAYMENTS_PROVIDER=stripe`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` and `PUBLIC_BASE_URL` (https). Restart the API and worker. Pay one invoice with Stripe's test card 4242 4242 4242 4242 and confirm it shows as paid.
4. Turn on `payments_enabled` in Settings (it asks for director confirmation).
5. **Auto-pay run:** the worker's "auto-pay" step runs on every tick and charges only after `autopay_charge_hour`. If a charge looks wrong, turn `payments_enabled` off; the step then does nothing.
6. **Going live** is a separate decision: a live key is refused until `STRIPE_ALLOW_LIVE=true`. Do it only after the director's approval, an attorney's review of the auto-pay wording, and a fee review.

`make migrate` also applies migration 0017 (per-child billing schedule, auto-pay cancel reason).


## Parent app on the phone (Phase 12a)
The parent screen is an installable web app. Serve it over HTTPS (phones refuse to install it otherwise) and use the nginx rules in `deploy/nginx.conf.example` so `sw.js` and `manifest.webmanifest` are never cached for long. Parents open the site on their phone, then on iPhone choose Share, Add to Home Screen; on Android choose Install app. The service worker keeps only the app page and its build files. It never stores anything from `/api`, so no child data stays on the phone through it. Not yet tried on real phones: do that on a staging copy first.

## App notifications (Phase 12d)
Off until you turn them on. Steps for a staging copy first: (1) `python -m app.services.push_keys` and put the two lines in `.env`, with `PUSH_PROVIDER=webpush` and `VAPID_SUBJECT=mailto:` your office address; keep the private key secret. (2) Run the app over HTTPS. (3) In Settings turn on `push_enabled`; notifications stay held while `test_mode` is on, so turn that off only when you are ready for real alerts. (4) A parent opens the app, More, Turn on notifications, then Send me a test. On iPhone the app must be added to the Home Screen first. The worker sends queued alerts every minute (the "app notifications" step); `PUSH_PROVIDER=off` sends nothing, and is what production uses if the variable is not set. The practice provider `fake` is refused at start-up in production. Alerts never contain names, amounts or message words.

## Family desk (Phase 12e)

- Families can report an absence (any hour, up to `absence_max_days_ahead` days), ask for a one-time pickup person, upload records (PDF or photo), and see a calendar.
- One-time pickup requests are answered by the director or admin only. Approval adds the person to the pickup list for that day only; on other days they do not appear and cannot check the child out.
- Records land in "Family desk" for the office to review. Accepting a record does not change the child's health record; update it by hand. Files are kept in the database, shown to managers only, and downloaded as attachments. Size limit: setting `family_document_max_mb`.
- Events for the calendar are added in "Family desk". Closed days come from the existing closed-days list.


## Store app notifications (Phase 13b)

Only needed if a store app is built. Off until you turn them on, and nothing is sent while `test_mode` is on.

1. The store app developer creates a Firebase project and adds the iPhone and Android apps. Firebase sends to iPhones through Apple, so one service covers both. Apple's push key is uploaded in the Firebase console, not on this server.
2. In Firebase, Project settings, Service accounts, create a private key (a JSON file). Put it on the server **outside the repository**, readable only by the app user. Never email it or commit it.
3. In `.env`: `NATIVE_PUSH_PROVIDER=fcm`, `FCM_PROJECT_ID=<project id>`, `FCM_SERVICE_ACCOUNT_FILE=/path/to/file.json`. Restart. In production the practice provider is refused at start-up, and `off` (the default) sends nothing.
4. `push_enabled` (Settings) controls web and phone notifications together, and the same per-type switches, quiet hours and generic wording apply.
5. The app registers its phone token with `POST /api/parent/push/device` after sign-in and removes it with `POST /api/parent/push/device/remove` on sign-out. The server also forgets a phone's token when that phone is signed out, when its password is changed elsewhere, and when Firebase says the token is dead.
6. Test on a real phone with a test family account first: parent signs in on the app, "Send me a test" (More tab) arrives within a minute.


## Store app links and account closing (Phase 13c)

- **App links.** Set `IOS_APP_ID` (team id, a dot, then the bundle id), `ANDROID_PACKAGE` and `ANDROID_CERT_SHA256` (the signing certificate fingerprints, comma separated) in `.env` and restart. The server then publishes `/.well-known/apple-app-site-association` and `/.well-known/assetlinks.json` over HTTPS with no redirect, as phones require. Until set, both answer "not found". nginx must send `/.well-known` to the app (the example config does). Check with `curl -i https://your-site/.well-known/assetlinks.json`. Links covered: invitation (`/?invite=`), return from payment (`/?pay=`), notification tab (`/?tab=`). The web app keeps working for anyone without the store app.
- **Closing a parent account.** A parent asks in the app (More, Close my account). The director or admin sees it in Family desk and either closes it or declines with a reason. Closing removes the login, signs out every phone, and forgets notification devices. It does **not** delete the child's records, signed agreements, billing history or the family contact entry. Anything beyond that is decided with the attorney. The audit log records who closed it and when.

## Staff phone notifications (Phase 14d)
Teachers and substitutes can get short alerts on their phones, using the same push keys as the family app (`python -m app.services.push_keys`). Turn on the setting `staff_push_enabled` (Settings, Operations; the director confirms it). While `test_mode` is on, alerts are only recorded as "held". Each person turns it on from their phone (More, Notifications). Wording is fixed and generic. If nothing arrives: check HTTPS, the keys, test mode, quiet hours, and on iPhone that the app was added to the Home Screen.
