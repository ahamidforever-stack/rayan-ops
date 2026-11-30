"""How many teachers each room needs in each 30-minute block.

Pure rules, no solver. Every number comes from the rooms table or the settings table.
Required teachers = ceil(children present / ratio) per room per block; the toddler room
uses its mixed ratio when children in the transition group are present; rooms combined at
opening or closing use the ratio of the youngest child present.
"""

import datetime as dt
import math
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..models import Child, ClosedDay, Room, RoomCombination
from .settings_service import get_setting


def hm(text: str) -> dt.time:
    h, m = text.split(":")
    return dt.time(int(h), int(m))


def months_between(dob: dt.date, on: dt.date) -> int:
    months = (on.year - dob.year) * 12 + on.month - dob.month
    return months - (1 if on.day < dob.day else 0)


@dataclass
class Grid:
    """Operating blocks of a day."""

    open_min: int
    close_min: int
    block_min: int

    @property
    def count(self) -> int:
        return (self.close_min - self.open_min) // self.block_min

    def start_of(self, i: int) -> dt.time:
        t = self.open_min + i * self.block_min
        return dt.time(t // 60, t % 60)

    def minutes_of(self, i: int) -> int:
        return self.open_min + i * self.block_min

    def index_of(self, t: dt.time) -> float:
        return (t.hour * 60 + t.minute - self.open_min) / self.block_min


def get_grid(db: Session) -> Grid:
    o, c = hm(get_setting(db, "open_time")), hm(get_setting(db, "close_time"))
    return Grid(
        o.hour * 60 + o.minute, c.hour * 60 + c.minute, int(get_setting(db, "block_minutes"))
    )


@dataclass
class Placement:
    room_id: int
    transition: bool  # in the toddler room but younger than the transition end age


def placement(db_rooms: list[Room], child: Child, on: dt.date, cfg: dict) -> Placement | None:
    """Which room a child is in on a date. None = not enrolled that day or outside every room."""
    if not child.active:
        return None
    if child.enrolled_from and on < child.enrolled_from:
        return None
    if child.enrolled_until and on > child.enrolled_until:
        return None
    rooms = db_rooms
    if not rooms:
        return None
    if child.room_override_id:
        room = next((r for r in rooms if r.id == child.room_override_id), None)
        if room:
            return Placement(room.id, False)
    months = months_between(child.dob, on)
    if cfg["room_move_rule"] == "first_of_month" and on.day != 1:
        # a child moves on the 1st after reaching the age: judge by the age at the last 1st
        months = months_between(child.dob, on.replace(day=1))
    infant, toddler, preschool = rooms[0], rooms[1], rooms[2]
    if months < cfg["transition_start"]:
        return Placement(infant.id, False)
    if months < preschool.age_min_months:
        return Placement(toddler.id, months < cfg["transition_end"])
    if months <= preschool.age_max_months:
        return Placement(preschool.id, False)
    return None  # school age: not in any room


def settings_cfg(db: Session) -> dict:
    return {
        "room_move_rule": get_setting(db, "room_move_rule"),
        "transition_start": int(get_setting(db, "toddler_transition_start_months")),
        "transition_end": int(get_setting(db, "toddler_transition_end_months")),
        "toddler_mode": get_setting(db, "toddler_mixed_mode"),
    }


def ordered_rooms(db: Session) -> list[Room]:
    return db.query(Room).order_by(Room.sort_order, Room.id).all()


def is_open_day(db: Session, day: dt.date) -> bool:
    if day.weekday() >= 5:
        return False
    return db.query(ClosedDay).filter_by(date=day).first() is None


@dataclass
class BlockNeed:
    date: dt.date
    block: int
    rooms: tuple[int, ...]  # one room, or several when combined
    children: int
    required: int
    ratio: int | None  # children per teacher used (None when nobody is present)
    youngest: str = ""


@dataclass
class DayNeeds:
    date: dt.date
    needs: list[BlockNeed] = field(
        default_factory=list
    )  # every block and group, even with 0 children
    children_by_room: dict[int, int] = field(default_factory=dict)  # peak present


def _child_ratio(rooms: dict[int, Room], p: Placement) -> int:
    room = rooms[p.room_id]
    if p.transition and room.mixed_ratio_children:
        return room.mixed_ratio_children
    return room.ratio_children


def _groups(
    db: Session,
    day: dt.date,
    block_start: dt.time,
    rooms: list[Room],
    combos: list[RoomCombination] | None = None,
) -> list[tuple[int, ...]]:
    """Rooms that are combined in this block are one group; everything else stands alone."""
    parent = {r.id: r.id for r in rooms}

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for combo in db.query(RoomCombination) if combos is None else combos:
        if day.weekday() in combo.weekdays and hm(combo.start_time) <= block_start < hm(
            combo.end_time
        ):
            ids = [i for i in combo.room_ids if i in parent]
            for other in ids[1:]:
                parent[find(other)] = find(ids[0])
    groups: dict[int, list[int]] = {}
    for r in rooms:
        groups.setdefault(find(r.id), []).append(r.id)
    return [tuple(sorted(g)) for g in sorted(groups.values())]


def day_needs(db: Session, day: dt.date, children: list[Child] | None = None) -> DayNeeds:
    """Per block and room group: children present and teachers required."""
    grid = get_grid(db)
    rooms = ordered_rooms(db)
    by_id = {r.id: r for r in rooms}
    cfg = settings_cfg(db)
    if children is None:
        children = db.query(Child).filter_by(active=True).all()
    result = DayNeeds(day)
    present_by_block: list[list[Placement]] = [[] for _ in range(grid.count)]
    for child in children:
        p = placement(rooms, child, day, cfg)
        if p is None:
            continue
        for slot in child.slots:
            if slot.weekday != day.weekday():
                continue
            for i in range(grid.count):
                start = grid.minutes_of(i)
                end = start + grid.block_min
                s = slot.start_time.hour * 60 + slot.start_time.minute
                e = slot.end_time.hour * 60 + slot.end_time.minute
                if s < end and e > start:  # any overlap with the block counts as present
                    present_by_block[i].append(p)
    for i in range(grid.count):
        present = present_by_block[i]
        for room_id in {p.room_id for p in present}:
            result.children_by_room[room_id] = max(
                result.children_by_room.get(room_id, 0),
                sum(1 for p in present if p.room_id == room_id),
            )
        for group in _groups(db, day, grid.start_of(i), rooms):
            members = [p for p in present if p.room_id in group]
            n = len(members)
            if n == 0:
                result.needs.append(BlockNeed(day, i, group, 0, 0, None))
                continue
            ratios = [_child_ratio(by_id, p) for p in members]
            youngest_room = min(
                (by_id[p.room_id] for p in members), key=lambda r: (r.sort_order, r.id)
            )
            mixed = by_id[group[0]].mixed_ratio_children if len(group) == 1 else None
            if mixed and cfg["toddler_mode"] == "split_group":
                room = by_id[group[0]]
                t = sum(1 for p in members if p.transition)
                required = math.ceil(t / mixed) + math.ceil((n - t) / room.ratio_children)
                used = mixed if t else room.ratio_children
            else:
                used = min(ratios)  # the youngest child present sets the ratio
                required = math.ceil(n / used)
            result.needs.append(BlockNeed(day, i, group, n, required, used, youngest_room.name))
    return result


def week_dates(week_start: dt.date) -> list[dt.date]:
    return [week_start + dt.timedelta(days=i) for i in range(7)]


def open_dates(db: Session, week_start: dt.date) -> list[dt.date]:
    return [d for d in week_dates(week_start) if is_open_day(db, d)]


def children_for_week(db: Session) -> list[Child]:
    return db.query(Child).filter_by(active=True).order_by(Child.id).all()
