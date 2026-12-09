# Demo: Phase 8 families, check-in, health

Fake data only. `make dev`, `make seed`. Demo parents are `demoparent01@demo.example` to `demoparent08@demo.example` (password is the seed password).

1. **Families tab** (director). Pick a guardian, link a child, press "Create portal link". Copy the link; opening it asks the parent for a new password (12+ characters). Add an authorized pickup person.
2. **Check-in tab** (director or teacher). The board lists today's children by room. Check one in, then out: choose who picked up. A person not on the list is refused unless a manager overrides with a reason.
3. **Operations tab.** The room table now shows "Children here now" next to children expected.
4. **Health tab** (managers). Open a child, edit allergies, save. Records changed by parents are flagged "needs review". Infants without a primary caregiver are listed; assign one.
5. **Teacher** sees the board and the safety view only; no Families or Health tabs.
6. **Parent** (`demoparent01`): sees only own children, can check in or out (if enabled), view recent days and update health information.
