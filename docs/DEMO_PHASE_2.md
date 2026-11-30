# Trying Phase 2

1. `make migrate && make seed && make dev`. Sign in as `director@demo.example`.
2. Home > Message templates: approve the new staff templates (training expiring, overdue, request submitted, request decided). Nothing sends until you do; test mode stays on.
3. Training tab: see the compliance matrix. Everyone starts red (missing) because no records exist. Open the list of types underneath and adjust who needs what.
4. Staff tab: add a staff member (name, email, job, start date, pay). Note the temporary password. Sign in as them in a private window: they must choose a new password first.
5. Open a person: add a record (for example CPR completed today), attach a PDF, see the status turn green. Add one that expires in 20 days to see "expiring".
6. Training tab > Check alerts now: the 30-day alert is queued to that person and the director only; see it in the message log.
7. Sign in as `teacher@demo.example`: no Staff or pay screens; "My training and requests" shows their own status. Send a time-off request.
8. Back as the director or office assistant: Requests tab > Approve. The teacher gets an email.
9. Training tab > Download for a licensing visit (CSV).

`make test` runs every rule against a fake clock; `make e2e` runs the browser smoke tests.
