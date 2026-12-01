"""Sample daily routines for the three rooms, written as a starting point.

The director has not fixed the real daily routines yet, so every task starts with
confirmed=False ("sample"). The director edits times, names and the number of parts on the
Room tasks screen and presses Confirm when a routine is right. The toddler tasks come from the
director's own list (diapers at 9, 11 and 1, lunch clean-up, nap preparation, nap clean-up,
snack clean-up); times for the others are proposals.
"""

import datetime as dt

# name, "HH:MM", parts, part label
ROUTINES: dict[str, list[tuple[str, str, int, str | None]]] = {
    "Infant": [
        ("Opening: safety check and sanitize surfaces", "06:30", 1, None),
        ("Diaper changes (morning)", "08:00", 4, "group"),
        ("Bottle and breakfast clean-up", "08:30", 1, None),
        ("Tummy time and sensory activity setup", "09:30", 1, None),
        ("Diaper changes (mid-morning)", "10:30", 4, "group"),
        ("Lunch and bottle clean-up", "11:15", 1, None),
        ("Nap preparation: cribs checked, safe sleep setup", "11:45", 1, None),
        ("Diaper changes (after nap)", "13:00", 4, "group"),
        ("Nap clean-up: crib sheets and room reset", "14:30", 1, None),
        ("Afternoon snack and bottle clean-up", "15:00", 1, None),
        ("Diaper changes (afternoon)", "15:30", 4, "group"),
        ("Sanitize toys and mouthed items", "16:30", 1, None),
        ("Closing: room reset, laundry and restock", "17:30", 1, None),
    ],
    "Toddler": [
        ("Opening: safety check and sanitize surfaces", "06:30", 1, None),
        ("Diaper changes (morning)", "09:00", 3, "set"),
        ("Morning snack clean-up", "09:45", 1, None),
        ("Diaper changes (before lunch)", "11:00", 3, "set"),
        ("Lunch clean-up", "11:45", 1, None),
        ("Nap-time preparation", "12:15", 1, None),
        ("Diaper changes (after nap)", "13:00", 3, "set"),
        ("Nap-time clean-up", "14:45", 1, None),
        ("Snack clean-up", "15:30", 1, None),
        ("Closing: room reset and restock", "17:30", 1, None),
    ],
    "Preschool": [
        ("Opening: safety check and sanitize surfaces", "06:30", 1, None),
        ("Set up morning circle and activity centers", "09:00", 1, None),
        ("Morning snack clean-up", "09:45", 1, None),
        ("Outdoor play: head count and gear check", "10:30", 2, "group"),
        ("Bathroom check and handwashing before lunch", "11:00", 2, "group"),
        ("Lunch clean-up (tables and floor)", "11:45", 2, "part"),
        ("Nap-time preparation: cots set out", "12:15", 2, "part"),
        ("Nap-time clean-up: cots stored and sanitized", "14:30", 2, "part"),
        ("Afternoon bathroom check", "15:00", 1, None),
        ("Afternoon snack clean-up", "15:30", 1, None),
        ("Sanitize toys and materials", "16:30", 1, None),
        ("Closing: room reset and restock", "17:30", 1, None),
    ],
}


def hm(text: str) -> dt.time:
    h, m = text.split(":")
    return dt.time(int(h), int(m))


def seed_routines(db) -> int:
    """Add the sample routine to each room that has no tasks yet. Safe to run again."""
    from .models import Room, RoutineTask

    added = 0
    for room_name, tasks in ROUTINES.items():
        room = db.query(Room).filter_by(name=room_name).first()
        if room is None or db.query(RoutineTask).filter_by(room_id=room.id).first():
            continue
        for i, (name, at, parts, label) in enumerate(tasks):
            db.add(
                RoutineTask(
                    room_id=room.id, name=name, time_of_day=hm(at), parts=parts,
                    part_label=label, sort_order=i, confirmed=False,
                )
            )  # fmt: skip
            added += 1
    db.commit()
    return added


if __name__ == "__main__":
    from .db import SessionLocal
    from .services.settings_service import ensure_defaults

    with SessionLocal() as session:
        ensure_defaults(session)
        print(f"added {seed_routines(session)} sample routine tasks")
