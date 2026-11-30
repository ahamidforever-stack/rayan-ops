# Phase 3 demo (fake data only)

1. `make migrate && make seed`, then `make dev`. Sign in as `director@demo.example` (set up the two-step code the first time).
2. **Children:** open Children. 24 made-up children. Check "Room moves coming up" and the headcount line.
3. **Schedule:** type next Monday, press Create week, then Build schedule (about 20 seconds). The problems list should say there are no problems. Hours per person stay at or under 40.
4. **Edit by hand:** Add a shift for a teacher with no room. A warning appears at once. Remove it.
5. **Find a gap:** under Staff, approve time off covering one day for all teachers, rebuild: the list names the exact day, time, room and number of teachers missing, and who could cover.
6. **Publish:** press Approve and publish. In test mode no real email goes out; the schedule emails (with the calendar file attached) are recorded as test messages.
7. **Teacher side:** sign in as `teacher@demo.example`. My schedule shows shifts, Confirm, and "Ask a colleague to take it".
8. **Swap:** a colleague accepts under My schedule; the director approves. The shift moves.
9. **Call-out:** as director, on a published week press Call out on a shift: people ranked by fewest hours.
10. **Cost and sign-in:** Labor cost shows the week total. The day links under the grid open the printable sign-in PDF.

Demo logins all use the seed password.

## Added after review
11. **Scheduling setup:** change a shift pattern (for example a 6-hour "short day"), save, and Build schedule again.
12. **Combining rooms:** add Infant + Toddler 06:30 to 08:00 on weekdays. The needs for those blocks become one group at the youngest ratio.
13. **Email review:** make a waitlist offer or a post-tour follow-up that quotes rates; it appears under Email review until the director releases it.
14. **My calendar link:** create the link and add it to Google Calendar (Other calendars, From URL).
