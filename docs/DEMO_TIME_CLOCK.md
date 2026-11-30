# Time clock demo (fake data only)

1. `make migrate && make seed && make dev`. Open `http://localhost:5173/kiosk` on the "tablet". Tablet code: `demo-kiosk-token` (it is saved in the browser the first time).
2. Tap **Demo Lead Two**, type PIN `123456`, press **Clock in**. Wait 20 seconds, then clock out the same way. Clock in again to see a break (two stretches in one day).
3. Sign in as `director@demo.example`. Open **Time clock**: the Today board shows who is in, late, or not in yet once a week is published. The director is not on the kiosk (salaried).
4. **Hours and pay:** pick a pay period, see regular and overtime hours and pay, press **Download payroll CSV**.
5. **Correct a record:** as director or office, press Add a missed entry or Correct. A reason is required; the change is logged. Try overlapping times to see it refused.
6. **PINs and badges:** create a new PIN or a QR badge for a person; both are shown once.
7. Sign in as `teacher@demo.example`: My schedule shows My hours this week and no pay.
