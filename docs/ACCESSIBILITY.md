# Accessibility pass (Phase 5)

Target: WCAG 2.1 level A and AA for every screen.

## Automated (`frontend/e2e/a11y.spec.ts`, axe-core in Chrome)
Runs on: sign-in, teacher screens, both kiosk screens, and all 19 manager screens. Fixed in this pass:
- Every drop-down and time box now has a name a screen reader can read.
- The pipeline board and compliance matrix can be scrolled with the keyboard.
- Badge colours were darkened to meet contrast; badges also show a word, never colour alone.
- A visible focus outline on everything you can tab to.

## Manual checks (do these once before go-live; automated tools catch about a third of problems)
1. Keyboard only: sign in, open each tab, add a lead, book a tour, publish a schedule. Nothing should be unreachable or trap focus.
2. Zoom the browser to 200%: no text cut off, the tables scroll sideways rather than overlap.
3. Screen reader (VoiceOver on Mac, NVDA on Windows): hear the sign-in form, a table, and a button that changes something.
4. Kiosk tablet: buttons are at least 72 px tall; try it with gloves or wet hands; the PIN pad works without a keyboard.
5. Arabic and Spanish email wording are plain text; screen readers read them in the email app's language.

## Known gaps
- Pop-up edit forms are only scanned in the state the test reaches. They use standard labels, but a screen reader check (step 3) is worth doing.
- Right-to-left layout for the app screens is not built (emails are written right-to-left).
