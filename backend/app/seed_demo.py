"""A made-up demo center for trying the scheduler. Never real people, never in production."""

import datetime as dt

from sqlalchemy.orm import Session

from .config import get_config
from .models import (
    AvailabilityWindow,
    Child,
    ChildSlot,
    KioskDevice,
    Room,
    StaffProfile,
    TrainingRecord,
    TrainingType,
    User,
)
from .security import hash_password
from .services import timeclock as tc
from .services.timeclock import _sha
from .services.training import expiry_for

# email, name, job title, employment, home room (by name)
STAFF = [
    ("lead2@demo.example", "Demo Lead Two", "lead_teacher", "full_time", "Toddler"),
    ("lead3@demo.example", "Demo Lead Three", "lead_teacher", "full_time", "Preschool"),
    ("assist1@demo.example", "Demo Assistant One", "assistant_teacher", "full_time", "Infant"),
    ("assist2@demo.example", "Demo Assistant Two", "assistant_teacher", "full_time", "Infant"),
    ("assist3@demo.example", "Demo Assistant Three", "assistant_teacher", "full_time", "Toddler"),
    ("assist4@demo.example", "Demo Assistant Four", "assistant_teacher", "full_time", "Toddler"),
    ("assist5@demo.example", "Demo Assistant Five", "assistant_teacher", "full_time", "Preschool"),
    ("floater@demo.example", "Demo Floater", "floater", "part_time", None),
    ("sub@demo.example", "Demo Substitute", "substitute", "substitute", None),
]  # fmt: skip

# existing demo users get a fixed weekly pattern (support staff are scheduled from it)
PATTERNS = {
    "director@demo.example": ("08:00", "16:30"),
    "office@demo.example": ("08:00", "16:00"),
    "cook@demo.example": ("07:00", "14:00"),
}

A, B, C, D, E = (
    ("07:30", "17:00"),
    ("08:00", "17:30"),
    ("06:30", "15:00"),
    ("09:30", "18:00"),
    ("08:00", "12:00"),
)
# months old, pattern. Infants, then the toddler transition group, toddlers, preschoolers.
CHILDREN = [
    (2, A), (4, B), (6, C), (9, D), (11, A), (13, E),
    (15, A), (18, B), (21, C),
    (25, A), (28, B), (30, A), (32, D), (34, E),
    (38, A), (42, B), (46, C), (50, D), (54, A), (58, B), (62, E), (40, A), (48, B), (66, A),
]  # fmt: skip


def _months_ago(day: dt.date, months: int) -> dt.date:
    y, m = divmod(day.year * 12 + day.month - 1 - months, 12)
    return dt.date(y, m + 1, min(day.day, 28))


def _t(text: str) -> dt.time:
    h, m = text.split(":")
    return dt.time(int(h), int(m))


def seed_demo_center(db: Session, as_of: dt.date | None = None) -> None:
    if get_config().is_production:
        raise RuntimeError("refusing to seed demo data in production")
    as_of = as_of or dt.date.today()
    password_hash = hash_password(get_config().seed_password)
    rooms = {r.name: r.id for r in db.query(Room)}
    for email, name, title, employment, home in STAFF:
        if not db.query(User).filter_by(email=email).first():
            role = "substitute" if title == "substitute" else "teacher"
            db.add(User(email=email, name=name, role=role, password_hash=password_hash))
            db.flush()
            user = db.query(User).filter_by(email=email).one()
            db.add(StaffProfile(
                user_id=user.id, job_title=title, employment_type=employment,
                start_date=dt.date(2025, 9, 1), home_room_id=rooms.get(home) if home else None,
                hourly_rate_cents=1700,
            ))  # fmt: skip
    # the lead teacher from Phase 2 belongs to the Infant room; give the others a rate too
    lead1 = db.query(User).filter_by(email="teacher@demo.example").first()
    if lead1:
        p = db.query(StaffProfile).filter_by(user_id=lead1.id).one()
        p.home_room_id = p.home_room_id or rooms.get("Infant")
        p.hourly_rate_cents = p.hourly_rate_cents or 2000
    for email, (start, end) in PATTERNS.items():
        pattern_user = db.query(User).filter_by(email=email).first()
        if pattern_user and not db.query(AvailabilityWindow).filter_by(user_id=user.id).first():
            for wd in range(5):
                db.add(
                    AvailabilityWindow(
                        user_id=user.id, weekday=wd, start_time=_t(start), end_time=_t(end)
                    )
                )
    db.flush()
    # current CPR and first aid for everyone who needs them, so the demo has no safety warnings
    types = {t.name: t for t in db.query(TrainingType)}
    done = as_of - dt.timedelta(days=30)
    for p in db.query(StaffProfile):
        for tname in ("Pediatric CPR", "Pediatric first aid"):
            t = types.get(tname)
            if t and p.job_title in (t.required_job_titles or []):
                if not db.query(TrainingRecord).filter_by(user_id=p.user_id, type_id=t.id).first():
                    db.add(TrainingRecord(
                        user_id=p.user_id, type_id=t.id, completed_on=done,
                        expires_on=expiry_for(t, done), provider="Demo provider",
                    ))  # fmt: skip
    for i, (months, (start, end)) in enumerate(CHILDREN, start=1):
        name = f"Demo Child {i:02d}"
        if db.query(Child).filter_by(name=name).first():
            continue
        child = Child(name=name, dob=_months_ago(as_of, months), enrolled_from=dt.date(2025, 1, 1))
        days = [0, 2, 4] if (start, end) == E else range(5)
        for wd in days:
            child.slots.append(ChildSlot(weekday=wd, start_time=_t(start), end_time=_t(end)))
        db.add(child)
    db.flush()
    seed_finance_demo(db, as_of)
    seed_families_demo(db, as_of)
    seed_phase9_demo(db)
    seed_contracts_demo(db, as_of)
    seed_billing_demo(db, as_of)
    # demo PINs (fake people only): everyone who clocks in uses 123456
    for prof in db.query(StaffProfile).filter(StaffProfile.clock_required.is_(True)):
        if not prof.pin_hash:
            prof.pin_hash = hash_password("123456")
    # a demo tablet with a well-known code (fake data only; never created in production)
    if not db.query(KioskDevice).filter_by(name="Demo tablet").first():
        db.add(KioskDevice(name="Demo tablet", token_hash=_sha("demo-kiosk-token")))
    db.commit()


def seed_contracts_demo(db: Session, as_of: dt.date) -> None:
    """One sample agreement, already sent to a demo parent, so the signing screens have something."""
    from .models import ChildGuardian, Contract, ContractTemplate, utcnow
    from .services import contracts as cs

    link = db.query(ChildGuardian).order_by(ChildGuardian.id).first()
    director = db.query(User).filter_by(email="director@demo.example").first()
    tpl = db.query(ContractTemplate).first()
    if link is None or director is None or tpl is None or db.query(Contract).count():
        return
    now = utcnow()
    cs.approve_template(tpl, director, now)
    child = db.get(Child, link.child_id)
    assert child is not None
    try:
        c = cs.create(
            db, director, now, child, tpl, [link.guardian_id], as_of + dt.timedelta(days=14), None
        )
        cs.send(db, c, director, now)
    except cs.ContractError:
        db.rollback()  # no tuition on file for this child: skip the sample
        return
    db.commit()


def seed_billing_demo(db: Session, as_of: dt.date) -> None:
    """This week's weekly invoices, issued, with practice online payments switched on (demo only)."""
    from .models import Invoice, Setting, utcnow
    from .services import billing
    from .services import timeclock as tc

    director = db.query(User).filter_by(email="director@demo.example").first()
    if director is None or db.query(Invoice).count():
        return
    db.merge(Setting(key="payments_enabled", value=True, scope="operations"))
    now = utcnow()
    billing.generate(db, director, now, tc.monday_of(as_of))
    for inv in db.query(Invoice).filter(Invoice.status == "draft"):
        billing.issue(db, inv, now)
    db.commit()


def seed_phase9_demo(db: Session) -> None:
    """Fake care entries, one shared incident, and two meal records for the demo screens."""
    from .models import (
        Attendance,
        CareEntry,
        Child,
        ChildGuardian,
        DailyReport,
        Incident,
        MealRecord,
        Room,
        utcnow,
    )

    now = utcnow()
    link = db.query(ChildGuardian).order_by(ChildGuardian.id).first()
    teacher = db.query(User).filter_by(email="teacher@demo.example").first()
    if link is None or teacher is None or db.query(Incident).count():
        return
    child = db.get(Child, link.child_id)
    assert child is not None
    day = tc.local_date(db, now)
    db.add(CareEntry(child_id=child.id, day=day, at=now, kind="nap", minutes=60, detail="Slept well", created_by_id=teacher.id))  # fmt: skip
    db.add(CareEntry(child_id=child.id, day=day, at=now, kind="note", detail="Loved the sensory table", created_by_id=teacher.id))  # fmt: skip
    db.add(DailyReport(child_id=child.id, day=day, summary="A happy, busy day (sample).", published_at=now, published_by_id=teacher.id))  # fmt: skip
    db.add(Incident(
        child_id=child.id, occurred_at=now - dt.timedelta(hours=1), location="Playground", category="injury",
        severity="minor", description="Sample report: small scrape on the knee, cleaned and covered.",
        action_taken="Washed, bandage applied", reported_by_id=teacher.id, parent_notified_at=now,
        parent_notified_by_id=teacher.id, parent_notified_how="portal", shared_with_parent=True,
    ))  # fmt: skip
    # a second child, checked in with photo permission and nothing sent yet, for the daily care demo
    second = db.query(ChildGuardian).order_by(ChildGuardian.id).offset(1).first()
    if second is not None:
        kid = db.get(Child, second.child_id)
        assert kid is not None
        kid.photo_consent = True
        child.photo_consent = True
        if not db.query(Attendance).filter_by(child_id=kid.id, day=day).count():
            db.add(Attendance(child_id=kid.id, day=day, status="present", checked_in_at=now, in_by_user_id=teacher.id, dropped_off_by="Demo Parent"))  # fmt: skip
    room = db.query(Room).order_by(Room.sort_order).first()
    if room:
        db.add(MealRecord(day=day, meal="lunch", room_id=room.id, menu="Sample: chicken, rice, peas, milk", components=["milk", "fruit_veg", "grain", "protein"], children_served=5, recorded_by_id=teacher.id))  # fmt: skip
    db.commit()


def seed_families_demo(db: Session, as_of: dt.date) -> None:
    """Fake parents, health notes and primary caregivers so every Phase 8 screen has something to show."""
    from .models import Guardian, Role
    from .services import families, health
    from .services import requirements as req

    director = db.query(User).filter_by(email="director@demo.example").one()
    teacher = db.query(User).filter_by(email="teacher@demo.example").one()
    cfg, rooms = req.settings_cfg(db), req.ordered_rooms(db)
    names = {r.id: r.name for r in rooms}
    for i, child in enumerate(db.query(Child).order_by(Child.id).limit(8), start=1):
        email = f"demoparent{i:02d}@demo.example"
        if db.query(Guardian).filter_by(email=email).first():
            continue
        g = Guardian(name=f"Demo Parent {i:02d}", email=email, phone=f"319-555-02{i:02d}")
        db.add(g)
        db.flush()
        families.link(db, child, g, "parent", True, True)
        user = families.create_portal_account(db, g)
        user.password_hash = hash_password(get_config().seed_password)  # fake people only
        user.role = Role.PARENT
        if i % 2:
            health.apply(db, child, {"allergies": "Sample note: egg", "physical_date": as_of - dt.timedelta(days=90), "immunizations_complete": True, "immunizations": [{"name": "MMR", "date": None}]}, director, as_of, by_parent=False)  # fmt: skip
        pl = req.placement(rooms, child, as_of, cfg)
        if (
            pl
            and names.get(pl.room_id) == "Infant"
            and not health.active_caregivers(db, child.id, as_of)
        ):
            health.assign(db, child, teacher, "primary", as_of, director)


def seed_finance_demo(db: Session, as_of: dt.date) -> None:
    """Made-up billing amounts and overheads so the finance screens have something to show."""
    from .models import ChildBilling, Expense

    start = dt.date(2025, 1, 1)
    for i, child in enumerate(db.query(Child).order_by(Child.id)):
        if db.query(ChildBilling).filter_by(child_id=child.id).first():
            continue
        if i % 3 == 0:  # about a third of families use Child Care Assistance
            db.add(ChildBilling(child_id=child.id, effective_from=start, payer="cca", state_weekly_cents=21000, parent_weekly_cents=3500, note="Demo amounts"))  # fmt: skip
        else:
            db.add(ChildBilling(child_id=child.id, effective_from=start, payer="private", parent_weekly_cents=30500, note="Demo amounts"))  # fmt: skip
    if db.query(Expense).first():
        return
    for name, cat, cents, rec in [
        ("Rent", "Rent or mortgage", 350000, "monthly"),
        ("Electric, gas and water", "Utilities", 82000, "monthly"),
        ("Groceries and kitchen", "Food and kitchen", 28000, "weekly"),
        ("Classroom supplies", "Classroom supplies", 30000, "monthly"),
        ("Liability insurance", "Insurance", 480000, "yearly"),
        ("Director salary", "Salaries not on the time clock", 160000, "monthly"),
    ]:
        db.add(Expense(name=name, category=cat, amount_cents=cents, recurrence=rec, start_date=dt.date(2026, 1, 1), note="Demo amounts"))  # fmt: skip
