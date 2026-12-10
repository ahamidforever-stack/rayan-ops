"""Announcements: staff post, families read. Photos need consent for every child shown."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import Announcement, AnnouncementPhoto, Role, User
from ..services import announcements as svc
from ..services import audit, photos

router = APIRouter(prefix="/api/announcements", tags=["announcements"])
FLOOR = require_roles(*Role.FLOOR)
MANAGERS = (Role.ADMIN, Role.DIRECTOR, Role.OFFICE)


@router.get("")
def list_announcements(db: Session = Depends(get_db), _: User = Depends(FLOOR)) -> list[dict]:
    return svc.staff_list(db)


@router.post("", status_code=201)
async def post_announcement(
    title: str = Form(max_length=120),
    body: str = Form(max_length=2000),
    room_id: int | None = Form(default=None),
    children_shown: str = Form(default="", max_length=500),  # comma separated child ids
    urgent: bool = Form(default=False),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
    user: User = Depends(FLOOR),
) -> dict:
    try:
        ids = [int(x) for x in children_shown.split(",") if x.strip()]
    except ValueError as e:
        raise HTTPException(422, "children shown must be a list of ids") from e
    if urgent and user.role not in MANAGERS:
        raise HTTPException(403, "only the director or office can send an urgent notice")
    raws = [await f.read(photos.MAX_BYTES + 1) for f in files if f.filename]
    try:
        a = svc.create(db, user, title, body, room_id, ids, raws, urgent)
    except svc.AnnouncementError as e:
        raise HTTPException(422, str(e)) from e
    audit.log(db, user, "create", "announcement", a.id, after={"room_id": a.room_id, "photos": len(raws)})  # fmt: skip
    db.commit()
    return svc.staff_row(db, a)


@router.get("/photos/{pid}")
def view_photo(pid: int, db: Session = Depends(get_db), _: User = Depends(FLOOR)) -> Response:
    p = db.get(AnnouncementPhoto, pid)
    if p is None:
        raise HTTPException(404, "photo not found")
    return Response(p.data, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


@router.post("/{aid}/void")
def void_announcement(aid: int, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    a = db.get(Announcement, aid)
    if a is None:
        raise HTTPException(404, "announcement not found")
    if a.created_by_id != user.id and user.role not in MANAGERS:
        raise HTTPException(403, "only the author or the office can take this down")
    svc.void(db, a)
    audit.log(db, user, "void", "announcement", a.id)
    db.commit()
    return {"ok": True}
