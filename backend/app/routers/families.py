"""Office tools for guardians, pickup people and parent portal accounts."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import AuthorizedPickup, Child, ChildGuardian, Guardian, Role, User
from ..services import audit, families
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api/families", tags=["families"])
MANAGERS = require_roles(*Role.MANAGERS)


class LinkIn(BaseModel):
    child_id: int
    relationship: str = Field(default="parent", max_length=40)
    is_primary: bool = False
    can_pickup: bool = True


class GuardianIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    language: str = "en"
    links: list[LinkIn] = []


class GuardianPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    language: str | None = None
    active: bool | None = None


class PickupIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    relationship: str = Field(default="other", max_length=40)


def _row(db: Session, g: Guardian) -> dict:
    links = (
        db.query(ChildGuardian, Child)
        .join(Child, Child.id == ChildGuardian.child_id)
        .filter(ChildGuardian.guardian_id == g.id, ChildGuardian.active.is_(True))
        .order_by(Child.name)
    )
    return {
        "id": g.id, "name": g.name, "email": g.email, "phone": g.phone, "language": g.language,
        "active": g.active, "has_portal": g.user_id is not None,
        "children": [
            {"child_id": c.id, "name": c.name, "relationship": cg.relationship_label,
             "is_primary": cg.is_primary, "can_pickup": cg.can_pickup}
            for cg, c in links
        ],
    }  # fmt: skip


def _get(db: Session, gid: int) -> Guardian:
    g = db.get(Guardian, gid)
    if g is None:
        raise HTTPException(404, "guardian not found")
    return g


def _child(db: Session, cid: int) -> Child:
    c = db.get(Child, cid)
    if c is None:
        raise HTTPException(404, "child not found")
    return c


@router.get("/guardians")
def list_guardians(
    child_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> list[dict]:
    q = db.query(Guardian).order_by(Guardian.name)
    if child_id is not None:
        q = q.join(ChildGuardian, ChildGuardian.guardian_id == Guardian.id).filter(
            ChildGuardian.child_id == child_id, ChildGuardian.active.is_(True)
        )
    return [_row(db, g) for g in q]


@router.post("/guardians", status_code=201)
def create_guardian(
    body: GuardianIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    g = Guardian(
        name=body.name.strip(),
        email=body.email.lower() if body.email else None,
        phone=body.phone,
        language=body.language,
    )
    db.add(g)
    db.flush()
    for ln in body.links:
        families.link(db, _child(db, ln.child_id), g, ln.relationship, ln.is_primary, ln.can_pickup)
    audit.log(
        db, actor, "create", "guardian", g.id, after={"links": [ln.child_id for ln in body.links]}
    )
    db.commit()
    return _row(db, g)


@router.put("/guardians/{gid}")
def update_guardian(
    gid: int, body: GuardianPatch, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    g = _get(db, gid)
    data = body.model_dump(exclude_unset=True)
    if "email" in data and data["email"]:
        data["email"] = data["email"].lower()
        if g.user_id:
            raise HTTPException(
                409,
                "this parent already has a portal account; the sign-in email cannot change here",
            )
    for k, v in data.items():
        setattr(g, k, v)
    if data.get("active") is False and g.user_id:
        user = db.get(User, g.user_id)
        if user:
            user.active = False
    audit.log(db, actor, "update", "guardian", g.id, after={"fields": sorted(data)})
    db.commit()
    return _row(db, g)


@router.post("/guardians/{gid}/children", status_code=201)
def link_child(
    gid: int, body: LinkIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    g = _get(db, gid)
    families.link(
        db, _child(db, body.child_id), g, body.relationship, body.is_primary, body.can_pickup
    )
    audit.log(
        db,
        actor,
        "link",
        "guardian",
        g.id,
        after={"child_id": body.child_id, "can_pickup": body.can_pickup},
    )
    db.commit()
    return _row(db, g)


@router.delete("/guardians/{gid}/children/{child_id}")
def unlink_child(
    gid: int, child_id: int, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    g = _get(db, gid)
    row = (
        db.query(ChildGuardian)
        .filter_by(guardian_id=gid, child_id=child_id, active=True)
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "not linked")
    row.active = False
    audit.log(db, actor, "unlink", "guardian", g.id, after={"child_id": child_id})
    db.commit()
    return _row(db, g)


@router.post("/guardians/{gid}/portal-invite")
def portal_invite(gid: int, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)) -> dict:
    g = _get(db, gid)
    if not g.active:
        raise HTTPException(409, "this guardian is not active")
    try:
        user = families.create_portal_account(db, g)
    except families.FamilyError as e:
        raise HTTPException(422, str(e)) from e
    if not user.active:
        user.active = True
    token = families.make_invite(db, user)
    audit.log(db, actor, "portal_invite", "guardian", g.id)
    db.commit()
    return {
        "setup_path": f"/?invite={token}",
        "valid_days": int(get_setting(db, "portal_invite_days")),
        "note": "Give this link to the parent. It works once and expires.",
    }


@router.get("/children/{child_id}/pickups")
def list_pickups(
    child_id: int, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> list[dict]:
    _child(db, child_id)
    return families.pickup_options(db, child_id)


@router.post("/children/{child_id}/pickups", status_code=201)
def add_pickup(
    child_id: int, body: PickupIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    _child(db, child_id)
    p = AuthorizedPickup(
        child_id=child_id,
        name=body.name.strip(),
        phone=body.phone,
        relationship_label=body.relationship,
        created_by_id=actor.id,
    )
    db.add(p)
    db.flush()
    audit.log(db, actor, "create", "authorized_pickup", p.id, after={"child_id": child_id})
    db.commit()
    return {"id": p.id}


@router.delete("/children/{child_id}/pickups/{pickup_id}")
def remove_pickup(
    child_id: int, pickup_id: int, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    p = db.get(AuthorizedPickup, pickup_id)
    if p is None or p.child_id != child_id or not p.active:
        raise HTTPException(404, "not found")
    p.active = False
    audit.log(db, actor, "remove", "authorized_pickup", p.id, after={"child_id": child_id})
    db.commit()
    return {"ok": True}
