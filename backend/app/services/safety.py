"""Quality and safety audits: reusable checklists, runs, and corrective actions."""

import datetime as dt

from sqlalchemy.orm import Session

from ..models import ChecklistRun, CorrectiveAction, SafetyChecklist, User

FREQUENCIES = ("daily", "weekly", "monthly", "quarterly")

DEFAULT_CHECKLISTS = [
    ("Playground and outdoor check", "daily", [
        "Gate latches and fence are secure", "Ground is free of litter, glass and hazards",
        "Equipment has no broken parts, sharp edges or loose bolts", "Surfacing is level and in place",
        "Shade and drinking water are available"]),
    ("Classroom safety walk", "weekly", [
        "Outlets are covered", "Cabinets with chemicals are locked", "Exits and hallways are clear",
        "First-aid kit is stocked and not expired", "Cribs and cots meet safe-sleep rules"]),
    ("Fire drill and emergency", "monthly", [
        "Fire drill held and everyone out within the target time", "Extinguishers checked and tagged",
        "Smoke and carbon monoxide alarms tested", "Emergency contact lists are up to date",
        "Evacuation routes posted in every room"]),
    ("Kitchen and food safety", "weekly", [
        "Fridge and freezer temperatures logged", "Allergy list posted and matches current records",
        "Cleaning supplies stored away from food", "Handwashing station stocked"]),
]  # samples: the director edits them  # fmt: skip


class SafetyError(Exception):
    """A problem the person can fix; the message is safe to show."""


def seed_defaults(db: Session) -> None:
    if db.query(SafetyChecklist).count():
        return
    for name, freq, items in DEFAULT_CHECKLISTS:
        db.add(SafetyChecklist(name=name, frequency=freq, items=items))
    db.flush()


def save_checklist(db: Session, cl: SafetyChecklist | None, name: str, frequency: str, items: list[str], active: bool) -> SafetyChecklist:  # fmt: skip
    items = [i.strip() for i in items if i.strip()]
    if frequency not in FREQUENCIES:
        raise SafetyError("choose how often")
    if not name.strip() or not items:
        raise SafetyError("a checklist needs a name and at least one item")
    if len(items) > 40:
        raise SafetyError("40 items at most")
    clash = db.query(SafetyChecklist).filter(SafetyChecklist.name == name.strip())
    if cl is not None:
        clash = clash.filter(SafetyChecklist.id != cl.id)
    if clash.first():
        raise SafetyError("that name is already used")
    if cl is None:
        cl = SafetyChecklist(name=name.strip(), frequency=frequency, items=items, active=active)
        db.add(cl)
    else:
        cl.name, cl.frequency, cl.items, cl.active = name.strip(), frequency, items, active
    db.flush()
    return cl


def period_start(freq: str, today: dt.date) -> dt.date:
    if freq == "daily":
        return today
    if freq == "weekly":
        return today - dt.timedelta(days=today.weekday())
    if freq == "monthly":
        return today.replace(day=1)
    return today.replace(month=3 * ((today.month - 1) // 3) + 1, day=1)


def run(db: Session, cl: SafetyChecklist, user: User, today: dt.date, results: list[dict], assignee_id: int | None = None) -> ChecklistRun:  # fmt: skip
    if not cl.active:
        raise SafetyError("this checklist is switched off")
    if len(results) != len(cl.items):
        raise SafetyError("answer every item")
    clean = []
    for item, r in zip(cl.items, results, strict=True):
        ok, note = bool(r.get("ok")), (r.get("note") or "").strip() or None
        if not ok and not note:
            raise SafetyError(f"say what is wrong: {item}")
        clean.append({"item": item, "ok": ok, "note": note})
    row = ChecklistRun(checklist_id=cl.id, run_on=today, done_by_id=user.id, results=clean)
    db.add(row)
    db.flush()
    for r in clean:
        if not r["ok"]:
            db.add(CorrectiveAction(run_id=row.id, item=r["item"], description=r["note"], assigned_to_id=assignee_id, due_date=today + dt.timedelta(days=7)))  # fmt: skip
    db.flush()
    return row


def status(db: Session, today: dt.date) -> list[dict]:
    out = []
    for cl in db.query(SafetyChecklist).order_by(SafetyChecklist.id):
        last = db.query(ChecklistRun).filter_by(checklist_id=cl.id).order_by(ChecklistRun.run_on.desc(), ChecklistRun.id.desc()).first()  # fmt: skip
        start = period_start(cl.frequency, today)
        done = bool(last and last.run_on >= start)
        out.append({
            "id": cl.id, "name": cl.name, "frequency": cl.frequency, "items": cl.items, "active": cl.active,
            "last_run_on": last.run_on if last else None, "done_this_period": done,
            "due": cl.active and not done,
        })  # fmt: skip
    return out


def action_dict(db: Session, a: CorrectiveAction, today: dt.date) -> dict:
    who = db.get(User, a.assigned_to_id) if a.assigned_to_id else None
    return {
        "id": a.id, "item": a.item, "description": a.description, "assigned_to_id": a.assigned_to_id,
        "assigned_to": who.name if who else None, "due_date": a.due_date, "status": a.status,
        "overdue": a.status == "open" and a.due_date is not None and a.due_date < today,
        "done_at": a.done_at, "done_note": a.done_note,
    }  # fmt: skip


def complete_action(a: CorrectiveAction, user: User, now: dt.datetime, note: str | None) -> None:
    if a.status == "done":
        raise SafetyError("already done")
    a.status, a.done_by_id, a.done_at, a.done_note = "done", user.id, now, note
