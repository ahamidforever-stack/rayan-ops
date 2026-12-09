# Rayan Academy Operations Platform: Director's Go-Live Pack
Final handover, 1 December 2026

## 1. Where things stand, in plain words

The software you asked for is built, tested and handed to the developer.

- **About 88% of the planned system is built.** About 73% is fully proven; another 11% works but has only been tried with pretend email, calendar and payroll services, not the real ones.
- **About 12% is left for the developer**: connecting the real services (email, calendar, payroll file, booking form), putting it on a real server, a few smaller screens that are not built yet, and testing on real phones.
- **That 12% is not a missing feature list from your original request.** Every rule you gave us (ratios, statuses, follow-up emails, scheduling, forecast, training alerts, time clock, classroom routines) is built and tested.
- Nobody outside the team has used it yet. The first weeks should run in test mode, with real use starting only after your own check.

## 2. What you have

Dashboard, Operations, Room tasks, Forecast, Leads, Tasks, Waitlist, Rate sheets, Reports, Children, Schedule, Scheduling setup, Time clock, Email review, Staff, Training, Requests, Settings, Rooms and templates, plus My day and My schedule for teachers. Each screen is explained in `USER_GUIDE_DIRECTOR.pdf`.

## 3. What the developer will do (estimate: 6 to 10 working days before go-live)

Put it on a server with a web address and security certificate; connect the real email service and prove the emails arrive; set up daily backups and test restoring one; try one real payroll import; connect the website booking form; test the teacher screens on real phones; make the dashboard faster when several people use it at once. In the first month: a screen showing every email sent and whether it arrived, an on-screen editor for email wording, calendar connection, monitoring. The full list with estimates is in `STATUS_AND_REMAINING_WORK.md`.

## 4. What you need to provide to the developer
| Item | Why |
|---|---|
| A hosting account and the web address to use (for example ops.yourdomain.org) | Where the system will live |
| Access to the DNS settings of rayanacademy.net, or the person who manages them | So emails from admission@ and support@ are trusted and not marked as spam |
| A Postmark account (or tell the developer to create one) | Sending the real emails |
| The name of the WordPress appointment plugin and an administrator login for it | So tour bookings flow in |
| A Gusto trial or sample payroll period | To test the hours file |
| The names and email addresses of the first director and office accounts | Created at first start; each must change the temporary password |

## 5. What only you can do (in the live system, in this order)

Approvals and confirmations you have given in conversation do not carry into the live system. They must be done again in the app once it is running, because the app records who approved what and when.

| # | Task | Where | Notes |
|---|---|---|---|
| 1 | Sign in, choose your password, set up the authenticator code | Sign-in | Keep the temporary password private until changed |
| 2 | Go through the 44 settings marked "needs confirmation", confirm or change each | Settings | The rules about ratios, forecast chances, overtime and retention should be checked against Iowa HHS requirements and your accountant |
| 3 | Read and approve the email wording: 28 emails, 54 versions (family emails in English, Spanish and Arabic; staff emails in English; plus the new daily task summary) | Rooms and templates | Have a native Spanish and Arabic reader check those versions first. No email can be sent until its wording is approved |
| 4 | Read each room's sample routine, change to real life, then Confirm | Room tasks, Edit routines | Infant and preschool lists are proposals written by us |
| 5 | Enter staff (hours, availability, pay), enrolled children and their weekly schedules, training dates and certificates, the current rate sheet | Staff, Children, Training, Rate sheets | Type it in by hand; there is no import |
| 6 | Pair the clock-in tablet and give each person a PIN | Time clock | |
| 7 | Build and publish the first schedule | Schedule | Teachers then see My day |
| 8 | **Test mode stays ON** for at least a week: create test families, watch the emails reach the internal test list, check one day's task summary | Leads, Email review | Nothing reaches real families in test mode |
| 9 | When you are satisfied, turn test mode off | Settings | Routine emails start; spot offers and emails that quote rates still wait for your release |

The payroll in the system starts fresh on the Monday after the 30 November 2026 payday.

## 6. Decisions still open
| Decision | Today's setting |
|---|---|
| Automatic spot offers for the waitlist | Off (when on, the offer still waits for your release) |
| Flag Child Care Assistance families after 7 days waiting | On, changeable |
| Text messages to families | Built but OFF; needs a legal review of the consent wording before use |
| Who keeps the backup passphrase (needed to restore) | Not decided: keep it in two places away from the server |
| Whether floaters and substitutes should also receive room tasks | No (room teachers only, as you decided) |

## 7. Safeguards built in
- Test mode is on until you turn it off.
- No email is sent from wording you have not approved. Changing the wording cancels the approval.
- Spot offers and anything quoting rates wait for your release.
- Quiet hours: nothing at night or on weekends (urgent staffing alerts may go out).
- Every change is recorded with who, when, before and after.
- Pay rates are seen only by director, office assistant and admin; teachers see only their own schedule, tasks and training.
- Nightly encrypted backups, once the developer sets them up.

## 8. What to expect at first
- Starting settings are guesses until you confirm them. Check the first schedule and the first forecast by eye.
- Classroom tasks follow the schedule: if a week is not published, no tasks appear. The task summary email arrives about 6:30 pm.
- Some small things are not built yet (see section 3). The developer's list is ordered by importance.

## 9. Your documents
| Document | For |
|---|---|
| `USER_GUIDE_DIRECTOR.pdf` | Every screen explained, with the go-live checklist |
| `Email_Templates_for_Director.pdf` | All 35 family emails and 15 staff alerts, with full wording, to read before approving |
| `DIRECTOR_GO_LIVE_PACK.pdf` | This summary |
| `docs/DEMO_PHASE_*.md` | Short walk-throughs of each phase |

## 10. Added since this pack was written (Phases 7 to 11)
- **Do:** approve the new email wording (agreement ready, daily update, incident shared, invoice ready, payment received, payment failed); set `center_legal_name` (now "Rayan Academy"); confirm the CACFP meal settings with your sponsor; choose weekly or monthly billing for each child; have an attorney review the enrollment agreement and auto-pay wording.
- **Stripe:** online payments stay off until the developer connects Stripe's test mode and you turn on `payments_enabled`. Live payments are a separate decision.
- **Walk-throughs:** `docs/DEMO_PHASE_7.md` to `DEMO_PHASE_11.md`.
