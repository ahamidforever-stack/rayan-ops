"""Quality and safety audits: checklists, runs and corrective actions."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import ChecklistRun, CorrectiveAction, Role, SafetyChecklist, User, utcnow
from ..services import audit, safety
from ..services import timeclock as tc

router = APIRouter(prefix="/api/safety", tags=["safety"])
FLOOR = require_roles(*Role.FLOOR)
MANAGERS = require_roles(*Role.MANAGERS)


class ChecklistIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    frequency: str
    items: list[str] = Field(max_length=40)
    active: bool = True


class Result(BaseModel):
    ok: bool
    note: str | None = Field(default=None, max_length=300)


class RunIn(BaseModel):
    results: list[Result]
    assignee_id: int | None = None


class DoneIn(BaseModel):
    note: str | None = Field(default=None, max_length=300)


class AssignIn(BaseModel):
    assigned_to_id: int | None = None
    due_date: str | None = None


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except safety.SafetyError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/status")
def status(db: Session = Depends(get_db), _: User = Depends(FLOOR)) -> dict:
    today = tc.local_date(db, utcnow())
    acts = (
        db.query(CorrectiveAction)
        .filter(CorrectiveAction.status == "open")
        .order_by(CorrectiveAction.due_date)
    )
    return {
        "today": today, "checklists": safety.status(db, today),
        "open_actions": [safety.action_dict(db, a, today) for a in acts],
    }  # fmt: skip


@router.post("/checklists", status_code=201)
def create_checklist(
    body: ChecklistIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)
) -> dict:
    cl = _run(safety.save_checklist, db, None, body.name, body.frequency, body.items, body.active)
    audit.log(db, user, "create", "safety_checklist", cl.id)
    db.commit()
    return {"id": cl.id}


@router.put("/checklists/{cid}")
def update_checklist(
    cid: int, body: ChecklistIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)
) -> dict:
    cl = db.get(SafetyChecklist, cid)
    if cl is None:
        raise HTTPException(404, "checklist not found")
    _run(safety.save_checklist, db, cl, body.name, body.frequency, body.items, body.active)
    audit.log(db, user, "update", "safety_checklist", cl.id)
    db.commit()
    return {"id": cl.id}


@router.post("/checklists/{cid}/run", status_code=201)
def run_checklist(
    cid: int, body: RunIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)
) -> dict:
    cl = db.get(SafetyChecklist, cid)
    if cl is None:
        raise HTTPException(404, "checklist not found")
    if body.assignee_id is not None and db.get(User, body.assignee_id) is None:
        raise HTTPException(422, "choose a person on the staff list")
    row = _run(safety.run, db, cl, user, tc.local_date(db, utcnow()), [r.model_dump() for r in body.results], body.assignee_id)  # fmt: skip
    failed = sum(1 for r in body.results if not r.ok)
    audit.log(
        db, user, "run", "checklist_run", row.id, after={"checklist_id": cl.id, "failed": failed}
    )
    db.commit()
    return {"id": row.id, "failed": failed}


@router.get("/runs")
def runs(
    checklist_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> list[dict]:
    q = (
        db.query(ChecklistRun)
        .order_by(ChecklistRun.run_on.desc(), ChecklistRun.id.desc())
        .limit(60)
    )
    if checklist_id:
        q = q.filter(ChecklistRun.checklist_id == checklist_id)
    out = []
    for r in q:
        cl, who = db.get(SafetyChecklist, r.checklist_id), db.get(User, r.done_by_id)
        out.append({"id": r.id, "checklist": cl.name if cl else "", "run_on": r.run_on, "done_by": who.name if who else "", "failed": sum(1 for x in r.results if not x["ok"]), "results": r.results})  # fmt: skip
    return out


@router.post("/actions/{aid}/done")
def action_done(
    aid: int, body: DoneIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)
) -> dict:
    a = db.get(CorrectiveAction, aid)
    if a is None:
        raise HTTPException(404, "action not found")
    _run(safety.complete_action, a, user, utcnow(), body.note)
    audit.log(db, user, "complete", "corrective_action", a.id)
    db.commit()
    return {"ok": True}


@router.post("/actions/{aid}/assign")
def action_assign(
    aid: int, body: AssignIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)
) -> dict:
    import datetime as dt

    a = db.get(CorrectiveAction, aid)
    if a is None:
        raise HTTPException(404, "action not found")
    if body.assigned_to_id is not None:
        if db.get(User, body.assigned_to_id) is None:
            raise HTTPException(422, "choose a person on the staff list")
        a.assigned_to_id = body.assigned_to_id
    if body.due_date:
        try:
            a.due_date = dt.date.fromisoformat(body.due_date)
        except ValueError as e:
            raise HTTPException(422, "check the date") from e
    audit.log(db, user, "assign", "corrective_action", a.id)
    db.commit()
    return {"ok": True}
