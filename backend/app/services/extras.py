"""Phase 5 extras: live ratio, CCA board, substitute call-out board, automatic waitlist offers."""

from __future__ import annotations

import datetime as dt

from sqlalchemy.orm import Session

from ..models import (
    Lead,
    LeadStatus,
    Schedule,
    Shift,
    TimeEntry,
    WaitlistEntry,
)
from . import attendance, metrics
from . import requirements as req
from . import scheduling as sch
from . import timeclock as tc
from .settings_service import get_setting


# ---------------------------------------------------------------- live ratio
def live_ratio(db: Session, now: dt.datetime) -> dict:
    """Right now: children expected per room (from the plan for this block) vs teachers clocked in."""
    zone = tc.tz(db)
    local = now.astimezone(zone)
    day = local.date()
    if not req.is_open_day(db, day):
        return {"open": False, "rooms": []}
    grid = req.get_grid(db)
    idx = int(grid.index_of(local.time()))
    if idx < 0 or idx >= grid.count:
        return {"open": False, "rooms": []}
    needs = req.day_needs(db, day)
    clocked = {
        e.user_id
        for e in db.query(TimeEntry).filter(
            TimeEntry.clock_out.is_(None), TimeEntry.voided.is_(False)
        )
    }
    shifts = [
        s
        for s in db.query(Shift)
        .join(Schedule)
        .filter(Schedule.status == "published", Shift.date == day, Shift.status == "scheduled")
        if s.user_id in clocked and s.start_time <= local.time() < s.end_time
    ]
    here = attendance.here_now(db, now)  # children actually checked in, by room
    rows = []
    for r in req.ordered_rooms(db):
        need = next(
            (n for n in needs.needs if n.block == idx and r.id in n.rooms and n.children), None
        )
        if need is None:
            rows.append({"room": r.name, "children": 0, "here": here.get(r.id, 0), "required": 0, "teachers_in": 0, "status": "empty", "ratio_limit": r.ratio_children})  # fmt: skip
            continue
        t = sum(1 for s in shifts if s.room_id in need.rooms)
        rows.append({
            "room": r.name, "children": need.children, "here": here.get(r.id, 0),
            "required": need.required, "teachers_in": t,
            "ratio_limit": need.ratio or r.ratio_children,
            "status": "ok" if t >= need.required else "short",
        })  # fmt: skip
    return {"open": True, "as_of": now, "rooms": rows, "short_rooms": [x["room"] for x in rows if x["status"] == "short"]}  # fmt: skip


# ---------------------------------------------------------------- CCA
def cca_board(db: Session, now: dt.datetime) -> dict:
    """Families that need Child Care Assistance and are not yet approved, oldest first."""
    stale_days = int(get_setting(db, "cca_followup_days"))
    rows = []
    q = db.query(Lead).filter(
        Lead.cca.is_(True), Lead.cca_approved.is_(False), Lead.history_only.is_(False),
        Lead.status.notin_([LeadStatus.NOT_ENROLLED]),
    )  # fmt: skip
    for lead in q:
        age = (now - lead.status_changed_at).days if lead.status_changed_at else 0
        rows.append({
            "lead_id": lead.id, "parent_name": lead.parent_name, "child_name": lead.child_name,
            "status": lead.status, "start_date_wanted": lead.start_date_wanted,
            "days_in_status": age, "needs_follow_up": age >= stale_days,
            "last_contact": lead.last_contact,
        })  # fmt: skip
    rows.sort(key=lambda r: -int(r["days_in_status"] or 0))  # type: ignore[call-overload]
    return {"follow_up_after_days": stale_days, "count": len(rows), "families": rows}


# ---------------------------------------------------------------- substitute board
def callout_board(db: Session, today: dt.date) -> dict:
    """Open called-out shifts from today on, each with the people who could cover (fewest hours first)."""
    ctx = sch.load_context(db)
    out = []
    shifts = (
        db.query(Shift).join(Schedule).filter(Shift.status == "called_out", Shift.date >= today).order_by(Shift.date, Shift.start_time)
    )  # fmt: skip
    for s in shifts:
        covered = any(
            o.status == "scheduled" and o.date == s.date and o.room_id == s.room_id
            and o.start_time == s.start_time and o.end_time == s.end_time and o.user_id != s.user_id
            and o.source == "manual" and o.locked
            for o in s.schedule.shifts
        )  # fmt: skip
        if covered:
            continue
        blocks = sorted(sch.shift_blocks(s, ctx.grid)) or [0]
        cands = [c for c in sch.candidates(ctx, s.schedule, s.date, blocks[0], blocks[-1], limit=20) if c["user_id"] != s.user_id]  # fmt: skip
        out.append({
            "shift_id": s.id, "date": s.date, "start": s.start_time.strftime("%H:%M"), "end": s.end_time.strftime("%H:%M"),
            "room": s.room.name if s.room else None, "called_out": s.user.name,
            "substitutes_first": sorted(cands, key=lambda c: c["job_title"] != "substitute")[:5],
        })  # fmt: skip
    return {"open": out, "count": len(out)}


# ---------------------------------------------------------------- automatic waitlist offers
def auto_waitlist_offers(db: Session, today: dt.date, now: dt.datetime) -> list[int]:
    """When a room has open places and nobody is already holding an offer for them, offer the next family.

    Off unless setting waitlist_auto_offers is true. The offer email stays held for the director
    (waitlist_spot_offer is a review-each-send template). Returns the lead ids offered.
    """
    from . import followups, notifications

    if not get_setting(db, "waitlist_auto_offers"):
        return []
    offered: list[int] = []
    for row in metrics.occupancy(db, today):
        entries = (
            db.query(WaitlistEntry)
            .filter_by(room_id=row["room_id"])
            .order_by(WaitlistEntry.position)
            .all()
        )
        pending = sum(1 for e in entries if e.offer_sent_at is not None)
        free = row["open_places"] - pending
        for e in [x for x in entries if x.offer_sent_at is None]:
            if free <= 0:
                break
            lead = db.get(Lead, e.lead_id)
            if lead is None or not lead.email:
                continue
            try:
                notifications.enqueue(
                    db, template_key="waitlist_spot_offer", language=lead.language, recipient_email=lead.email,
                    recipient_name=lead.parent_name, context=followups._lead_context(db, lead, now),
                    idempotency_key=f"waitlist-offer-{lead.id}-{today.isoformat()}",
                    related_type="lead", related_id=str(lead.id),
                )  # fmt: skip
            except notifications.NotificationError:
                continue
            e.offer_sent_at = now
            offered.append(lead.id)
            free -= 1
    db.commit()
    return offered
