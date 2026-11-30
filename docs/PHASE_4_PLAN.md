# Phase 4 plan: forecast, alerts, dashboard, reports, Monday digest

Rules from BUILD_PROMPT.md section 4 ("Forecast and alerts") plus the director's request for a dashboard and a reports section.

## Checklist

1. Settings (no business numbers in code): horizon, lead weights (expected and optimistic), seasonal factors, default lead hours, program ages, hiring lead days, overstaffing threshold and weeks, alert scenario.
2. `services/forecast.py`: builds 12 weeks of demand per 30-minute block and room group for three scenarios (confirmed only, expected, optimistic). Reuses the Phase 3 placement, ratio and room-combination rules.
3. Supply: teachers available per block (availability pattern minus time off) and weekly hours capped at the weekly maximum.
4. Shortfall episodes, `urgent` when they start within the hiring lead time (21 days), plus plain-text hiring recommendation.
5. Overstaffing: scheduled teacher hours more than 15% above need for 2 or more weeks. Only three suggestions: shorter shifts, move a teacher to another room for part of the week, unpaid time off. Cost of excess hours shown.
6. Minimum safe staffing (2 adults all day) as its own line.
7. Urgent alert email to director and office assistant (once per episode week, bypasses weekend quiet hours per setting). Worker checks every 5 minutes.
8. Dashboard endpoint and screen: occupancy by room, children per teacher vs ratio, hours needed vs scheduled vs available, labor hours and cost per child, funnel, source, response time, alerts, compliance, approvals, time clock today.
9. Reports hub (`/api/reports`): leads, enrollment and occupancy, staffing forecast, labor hours and cost, time clock hours, training compliance. On screen and as CSV.
10. Monday digest (full): leads part plus staffing alerts, forecast, schedules, training, approvals.
11. Tests (fake clock, fake email), docs (`DEMO_PHASE_4.md`, `ASSUMPTIONS.md`, README), Playwright smoke test, commit, push, stop for approval.

## Acceptance (from BUILD_PROMPT.md)

- Adding a weighted lead on a given start date changes the expected scenario for that room and week.
- An urgent shortfall emails the director immediately.
- Overstaffing suggests only the three allowed actions.
