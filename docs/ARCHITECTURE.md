# Architecture

```mermaid
flowchart LR
  subgraph Browser
    SPA[React app]
    KIOSK[Time clock tablet]
    ICS[Google Calendar subscribing to the private feed]
  end
  subgraph Server
    NGINX[nginx: static files and HTTPS]
    API[FastAPI API, 2+ workers]
    WORKER[Worker, exactly one]
    DB[(PostgreSQL 16)]
    FILES[(Uploads folder)]
    BK[Nightly backup job]
  end
  SPA --> NGINX
  KIOSK --> NGINX
  ICS --> NGINX
  NGINX -->|/api /calendar /u| API
  API --> DB
  API --> FILES
  WORKER --> DB
  BK --> DB
  BK --> FILES
  WORKER -->|email| PM[Postmark]
  WORKER -.->|text, OFF| TW[Text provider]
  WORKER -.->|two-way sync, OFF| GC[Google Calendar]
  TB[Tour booking form] -->|webhook with secret| API
  TW -.->|STOP, START, HELP replies| API
  BK -->|copy off server| OFF[Offsite storage]
```

## Components
| Part | Responsibility |
|---|---|
| React app (`frontend/`) | All screens. Talks only to `/api`. Signs requests with a CSRF header. No business rules. |
| API (`backend/app/routers`) | Authentication, authorisation by role, validation. Thin: calls `services/`. |
| Services (`backend/app/services`) | All business logic. No HTTP. Testable with a fake clock (`now` parameters). |
| Worker (`backend/app/worker.py`) | Every minute: lead follow-ups, training alerts, classroom tasks (refresh today and the next open day, daily summary email), then (every `forecast_alert_minutes`) staffing alerts, waitlist offers, calendar sync, and sending the email queue. Jobs are isolated; one failure never stops the rest. A PostgreSQL advisory lock prevents a second worker. |
| Database | Single source of truth. Alembic migrations; all times stored in UTC, shown in the `timezone` setting. |
| Providers (`services/providers.py`, `sms.py`, `calendar_sync.py`) | Email, text and calendar behind small interfaces with console/memory fakes. Real providers start only when `ENV=production`. |
| Payments (`services/billing.py`, `payments.py`, `payment_providers.py`) | Invoices and balances; hosted checkout, webhooks, auto-pay run and refunds behind a `PaymentProvider` interface. `fake` for development, tests and demos; `stripe` for Stripe-hosted pages (test keys only unless `STRIPE_ALLOW_LIVE`). Card data never reaches the system. The worker's "auto-pay" step calls it once per tick. |
| Parent portal (`routers/parent.py`, `Portal.tsx`) | Separate parent role and login (no two-step), scoped to each parent's own children: check-in and out, daily updates and photos (with consent), incident reports, messages, health form, agreements to sign, invoices and auto-pay. |
| Documents (`services/contracts.py`) | Agreement wording with director approval, frozen text with SHA-256, built-in e-signature, PDF copies (reportlab). |

## Request flow
Browser -> nginx -> API: session cookie (signed, with issue time) -> role check -> service -> database. State-changing requests also need the CSRF header. Public endpoints are a short allow-list enforced by `tests/test_security.py`: sign-in, tour-booking webhook (secret), text reply webhook (secret), kiosk (device token), unsubscribe link (signed token), calendar feed (private token).

## Roles
admin (sets up, no pay data), director and office assistant (manage; two-step sign-in), teachers, substitutes and cook (their own schedule, requests, training and hours). See `docs/reference/API.md` for who may call each endpoint.

## Deployment shapes
- Single server with `deploy/docker-compose.prod.yml` (database, API, worker, nginx).
- Or managed PostgreSQL plus any container host; keep exactly one worker.
Backups, restore drill and environment variables: `docs/RUNBOOK.md`.


## Phases 7 to 11 in one paragraph
Finance (director and admin only), parent portal and check-in board, incidents, daily care and CACFP meals, safety audits, enrollment agreements with e-sign, and billing and online payments were added without changing the shape above: more routers and services, migrations 0011 to 0017, one more worker step, and one public route group (`/api/webhooks/*`, signature-checked). Billing and finance are for director and admin only; parents use `/api/parent/*`; the cook role is limited to meal records.
