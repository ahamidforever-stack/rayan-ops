# Phase 4 demo: dashboard, forecast, alerts, reports, Monday digest

Start: `make migrate && make seed && make dev`. Sign in as `director@demo.example` (two-step code on first sign-in). Test mode is ON, so no email leaves the system.

1. **Dashboard** (opens first for the director, office assistant and admin): children enrolled against capacity, open places and waitlist by room, children per teacher at each room's busiest time against the limit, teacher hours needed vs scheduled vs available for 12 weeks, labor hours and cost per child, the enquiry funnel, enquiries by source, response time, training status, items waiting for approval, and the time clock today.
2. **Forecast tab:** twelve weeks, three scenarios. Open *Leads*, give a lead in status "pending paperwork" a start date three weeks away and a program, then reopen *Forecast*. The expected scenario for that room and week goes up; confirmed-only does not.
3. **Shortage alert:** under *Staff*, mark all teachers inactive (or give a lot of leads infant places). The forecast shows a red alert with hiring text. If the shortage starts within 21 days it is urgent: an email to the director and office assistant is queued at once (see *Email review*), once per affected week. Run it by hand: `POST /api/forecast/run-alerts`. The worker checks every 5 minutes.
4. **Overstaffing:** build and save schedules for two or more weeks with more teachers than needed. The forecast shows the extra hours, their cost and the only three suggestions: shorter shifts, move a teacher to another room for part of the week, unpaid time off.
5. **Reports tab:** six reports (leads and funnel, enrollment and occupancy, staffing forecast, labor hours and cost, time clock hours, training compliance). Pick dates, *Show report*, *Download spreadsheet (CSV)* or *Print*.
6. **Monday digest:** `python -c "from app.db import SessionLocal; from app.services import followups; from app.models import utcnow; print(followups.build_digest(SessionLocal(), utcnow()))"` prints the full text: leads, staffing, schedules, training and approvals.

Tests: `make test` (backend/tests/test_forecast.py) and the Playwright smoke test "director sees the dashboard, forecast and reports".
