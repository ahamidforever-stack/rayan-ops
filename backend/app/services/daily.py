"""Who is in the building on a given day, calendar files and the printable sign-in sheet."""

import base64
import datetime as dt
import io
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from ..models import Child, Shift
from . import requirements as req
from .settings_service import get_setting


def children_on(db: Session, day: dt.date) -> list[dict]:
    cfg = req.settings_cfg(db)
    rooms = req.ordered_rooms(db)
    rows = []
    for child in db.query(Child).filter_by(active=True).order_by(Child.name):
        pl = req.placement(rooms, child, day, cfg)
        slot = next((s for s in child.slots if s.weekday == day.weekday()), None)
        if pl is None or slot is None:
            continue
        rows.append(
            {
                "child_id": child.id,
                "name": child.name,
                "room_id": pl.room_id,
                "transition": pl.transition,
                "start": slot.start_time.strftime("%H:%M"),
                "end": slot.end_time.strftime("%H:%M"),
            }
        )
    return rows


def signin_sheet(db: Session, day: dt.date, shifts: list[Shift]) -> dict:
    rooms = req.ordered_rooms(db)
    kids = children_on(db, day)
    out = []
    for r in rooms:
        out.append(
            {
                "room_id": r.id,
                "room": r.name,
                "children": [k for k in kids if k["room_id"] == r.id],
                "staff": [
                    {
                        "name": s.user.name,
                        "start": s.start_time.strftime("%H:%M"),
                        "end": s.end_time.strftime("%H:%M"),
                    }
                    for s in shifts
                    if s.date == day and s.room_id == r.id and s.status == "scheduled"
                ],
            }
        )
    others = [
        {
            "name": s.user.name,
            "start": s.start_time.strftime("%H:%M"),
            "end": s.end_time.strftime("%H:%M"),
        }
        for s in shifts
        if s.date == day and s.room_id is None and s.status == "scheduled"
    ]
    return {"date": day, "rooms": out, "office_and_kitchen": others}


def signin_pdf(db: Session, day: dt.date, shifts: list[Shift]) -> bytes:
    sheet = signin_sheet(db, day, shifts)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=f"Sign-in {day.isoformat()}")
    styles = getSampleStyleSheet()
    story: list = [Paragraph(f"Daily sign-in sheet: {day:%A, %B %d, %Y}", styles["Title"])]
    for room in sheet["rooms"]:
        story.append(Paragraph(room["room"], styles["Heading2"]))
        staff = ", ".join(f"{s['name']} {s['start']}-{s['end']}" for s in room["staff"]) or "none"
        story.append(Paragraph(f"Teachers: {staff}", styles["Normal"]))
        story.append(Spacer(1, 6))
        data = [["Child", "Expected", "Arrived", "Left", "Parent initials"]]
        for k in room["children"]:
            data.append([k["name"], f"{k['start']}-{k['end']}", "", "", ""])
        if len(data) == 1:
            data.append(["No children expected", "", "", "", ""])
        t = Table(data, colWidths=[150, 90, 70, 70, 100], repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.whitesmoke]),
                    ("TOPPADDING", (0, 1), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 1), (-1, -1), 6),
                ]
            )
        )
        story += [t, Spacer(1, 12)]
    if sheet["office_and_kitchen"]:
        names = ", ".join(
            f"{s['name']} {s['start']}-{s['end']}" for s in sheet["office_and_kitchen"]
        )
        story.append(Paragraph(f"Office and kitchen: {names}", styles["Normal"]))
    doc.build(story)
    return buf.getvalue()


def _utc(db: Session, day: dt.date, t: dt.time) -> str:
    local = dt.datetime.combine(day, t, tzinfo=ZoneInfo(str(get_setting(db, "timezone"))))
    return local.astimezone(dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def ics(db: Session, shifts: list[Shift], name: str = "Rayan Academy schedule") -> bytes:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Rayan Academy//Schedule//EN",
        f"X-WR-CALNAME:{name}",
    ]
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    for s in sorted(shifts, key=lambda x: (x.date, x.start_time)):
        room = s.room.name if s.room else (s.label or "")
        lines += [
            "BEGIN:VEVENT",
            f"UID:shift-{s.id}@rayan-ops",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{_utc(db, s.date, s.start_time)}",
            f"DTEND:{_utc(db, s.date, s.end_time)}",
            f"SUMMARY:Work at Rayan Academy{' (' + room + ')' if room else ''}",
        ]
        if s.break_start and s.break_end:
            lines.append(f"DESCRIPTION:Break {s.break_start:%H:%M}-{s.break_end:%H:%M}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines).encode()


def ics_attachment(db: Session, shifts: list[Shift]) -> list[dict]:
    data = base64.b64encode(ics(db, shifts)).decode()
    return [{"name": "schedule.ics", "data_b64": data, "type": "text/calendar"}]
