from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import false, true

from .db import Base, UTCDateTime


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class Role:
    ADMIN = "admin"
    DIRECTOR = "director"
    OFFICE = "office_assistant"
    TEACHER = "teacher"
    SUBSTITUTE = "substitute"
    COOK = "cook"
    PARENT = "parent"  # portal only; never a staff role
    ALL = (ADMIN, DIRECTOR, OFFICE, TEACHER, SUBSTITUTE, COOK)  # staff roles
    FLOOR = (ADMIN, DIRECTOR, OFFICE, TEACHER, SUBSTITUTE)  # may run the check-in board
    MEALS = (ADMIN, DIRECTOR, OFFICE, TEACHER, SUBSTITUTE, COOK)  # may record meals served
    MFA_REQUIRED = (ADMIN, DIRECTOR, OFFICE)
    MANAGERS = (ADMIN, DIRECTOR, OFFICE)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(30))
    language: Mapped[str] = mapped_column(String(5), default="en")
    password_hash: Mapped[str] = mapped_column(String(255))
    totp_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    calendar_token: Mapped[str | None] = mapped_column(
        String(64), unique=True, index=True, nullable=True
    )
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    # sessions issued before this moment are refused (set when the password changes)
    sessions_valid_after: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[object] = mapped_column(JSON)
    scope: Mapped[str] = mapped_column(String(20), default="operations")  # system | operations
    description: Mapped[str] = mapped_column(String(500), default="")
    needs_director_confirmation: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    capacity: Mapped[int] = mapped_column(Integer)
    age_min_months: Mapped[int] = mapped_column(Integer)
    age_max_months: Mapped[int] = mapped_column(Integer)
    ratio_children: Mapped[int] = mapped_column(Integer)  # children per teacher
    mixed_ratio_children: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_group_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class ClosedDay(Base):
    __tablename__ = "closed_days"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date, unique=True)
    reason: Mapped[str] = mapped_column(String(200), default="")


class RoomCombination(Base):
    __tablename__ = "room_combinations"

    id: Mapped[int] = mapped_column(primary_key=True)
    room_ids: Mapped[list] = mapped_column(JSON)
    weekdays: Mapped[list] = mapped_column(JSON)  # 0 = Monday
    start_time: Mapped[str] = mapped_column(String(5))  # "06:30"
    end_time: Mapped[str] = mapped_column(String(5))


class AuditEntry(Base):
    __tablename__ = "audit_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(50))
    entity: Mapped[str] = mapped_column(String(50), index=True)
    entity_id: Mapped[str] = mapped_column(String(50))
    before: Mapped[object | None] = mapped_column(JSON, nullable=True)
    after: Mapped[object | None] = mapped_column(JSON, nullable=True)


class MessageTemplate(Base):
    __tablename__ = "message_templates"
    __table_args__ = (UniqueConstraint("key", "language", "channel"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80))
    language: Mapped[str] = mapped_column(String(5))
    channel: Mapped[str] = mapped_column(String(10), default="email")
    audience: Mapped[str] = mapped_column(String(10), default="family")  # family | staff
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    versions: Mapped[list[TemplateVersion]] = relationship(
        back_populates="template", order_by="TemplateVersion.version"
    )

    @property
    def current(self) -> TemplateVersion:
        return next(v for v in self.versions if v.version == self.current_version)


class TemplateVersion(Base):
    __tablename__ = "template_versions"
    __table_args__ = (UniqueConstraint("template_id", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("message_templates.id"))
    version: Mapped[int] = mapped_column(Integer)
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    template: Mapped[MessageTemplate] = relationship(back_populates="versions")

    @property
    def approved(self) -> bool:
        return self.approved_at is not None


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    template_version_id: Mapped[int] = mapped_column(ForeignKey("template_versions.id"))
    channel: Mapped[str] = mapped_column(String(10), default="email")
    status: Mapped[str] = mapped_column(String(15), default="queued", index=True)
    from_address: Mapped[str] = mapped_column(String(255))
    to_addresses: Mapped[list] = mapped_column(JSON)
    intended_recipient: Mapped[str] = mapped_column(String(255))
    recipient_name: Mapped[str] = mapped_column(String(200), default="")
    subject: Mapped[str] = mapped_column(String(400))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    send_after: Mapped[dt.datetime] = mapped_column(UTCDateTime, index=True)
    sent_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    provider_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    related_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    related_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    test_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    attachments: Mapped[list | None] = mapped_column(
        JSON, nullable=True
    )  # [{name, type, data_b64}]


class Unsubscribe(Base):
    __tablename__ = "unsubscribes"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


# ---------------------------------------------------------------- Phase 1: leads
class LeadStatus:
    NEW = "new"
    TOUR_SCHEDULED = "tour_scheduled"
    TOURED = "toured"
    INTERESTED = "interested"
    PENDING_PAPERWORK = "pending_paperwork"
    WAITING_FOR_CCA = "waiting_for_cca"
    ACTIVE = "active"
    WAITLIST = "waitlist"
    NOT_ENROLLED = "not_enrolled"
    ALL = (
        NEW, TOUR_SCHEDULED, TOURED, INTERESTED, PENDING_PAPERWORK,
        WAITING_FOR_CCA, ACTIVE, WAITLIST, NOT_ENROLLED,
    )  # fmt: skip


LOST_REASONS = (
    "price", "hours", "location", "chose_elsewhere", "no_response", "no_longer_needed", "other",
)  # fmt: skip
SOURCES = (
    "website", "phone", "google_business_profile", "referral", "walk_in",
    "care_com", "daycare_com", "winnie", "facebook", "other",
)  # fmt: skip
PROGRAMS = ("infant", "transition", "toddler", "preschool", "school_age")
PAPERWORK_ITEMS = (
    "vaccination_record", "enrollment_form", "physical_form",
    "permission_form", "allergy_form", "parent_handbook",
)  # fmt: skip


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(primary_key=True)
    parent_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    phone_digits: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    preferred_contact: Mapped[str | None] = mapped_column(String(30), nullable=True)
    child_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    child_dob: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    program: Mapped[str | None] = mapped_column(String(20), nullable=True)
    schedule_type: Mapped[str | None] = mapped_column(String(15), nullable=True)
    schedule_days: Mapped[list | None] = mapped_column(JSON, nullable=True)
    schedule_notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    start_date_wanted: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    source: Mapped[str] = mapped_column(String(30))
    language: Mapped[str] = mapped_column(String(5), default="en")
    cca: Mapped[bool] = mapped_column(Boolean, default=False)
    cca_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    paid: Mapped[bool] = mapped_column(Boolean, default=False)  # registration and tuition paid
    discount_5pct: Mapped[bool] = mapped_column(Boolean, default=False)
    assigned_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=LeadStatus.NEW, index=True)
    created_status: Mapped[str] = mapped_column(String(20), default=LeadStatus.NEW)
    status_changed_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    not_enrolled_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    history_only: Mapped[bool] = mapped_column(Boolean, default=False)
    replied: Mapped[bool] = mapped_column(Boolean, default=False)
    last_contact: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    first_response_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    next_action_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    activated_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    paperwork: Mapped[list[PaperworkItem]] = relationship(
        back_populates="lead", cascade="all, delete-orphan", order_by="PaperworkItem.id"
    )
    tours: Mapped[list[Tour]] = relationship(
        back_populates="lead", cascade="all, delete-orphan", order_by="Tour.scheduled_at"
    )
    notes: Mapped[list[LeadNote]] = relationship(
        back_populates="lead", cascade="all, delete-orphan", order_by="LeadNote.id"
    )


class PaperworkItem(Base):
    __tablename__ = "paperwork_items"
    __table_args__ = (UniqueConstraint("lead_id", "item"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"))
    item: Mapped[str] = mapped_column(String(30))
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    done_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    lead: Mapped[Lead] = relationship(back_populates="paperwork")


class Tour(Base):
    __tablename__ = "tours"

    id: Mapped[int] = mapped_column(primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"))
    scheduled_at: Mapped[dt.datetime] = mapped_column(UTCDateTime)
    outcome: Mapped[str] = mapped_column(
        String(15), default="scheduled"
    )  # scheduled|attended|no_show|cancelled
    outcome_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    source: Mapped[str] = mapped_column(String(15), default="manual")  # website|manual
    external_id: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    calendar_event_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    lead: Mapped[Lead] = relationship(back_populates="tours")


class LeadNote(Base):
    __tablename__ = "lead_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="note")  # note | system | contact
    body: Mapped[str] = mapped_column(Text)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    mentioned_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    dedupe_key: Mapped[str | None] = mapped_column(String(200), nullable=True, unique=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    lead: Mapped[Lead] = relationship(back_populates="notes")


class LeadTask(Base):
    __tablename__ = "lead_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    due_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(200), nullable=True, unique=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class RateSheet(Base):
    __tablename__ = "rate_sheets"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    start_date: Mapped[dt.date] = mapped_column(Date)
    end_date: Mapped[dt.date] = mapped_column(Date)
    body: Mapped[str] = mapped_column(Text)  # plain text quoted in emails
    rates: Mapped[object | None] = mapped_column(
        JSON, nullable=True
    )  # {room: {full_time, part_time}}
    discount_note: Mapped[str] = mapped_column(String(300), default="")


class WaitlistEntry(Base):
    __tablename__ = "waitlist_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id"), unique=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    position: Mapped[int] = mapped_column(Integer)
    added_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    offer_sent_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)


# ---------------------------------------------------------------- Phase 2: staff and training
JOB_TITLES = (
    "director", "office_assistant", "lead_teacher", "assistant_teacher", "floater", "substitute", "cook",
)  # fmt: skip
JOB_TITLE_ROLE = {
    "director": Role.DIRECTOR, "office_assistant": Role.OFFICE, "lead_teacher": Role.TEACHER,
    "assistant_teacher": Role.TEACHER, "floater": Role.TEACHER, "substitute": Role.SUBSTITUTE,
    "cook": Role.COOK,
}  # fmt: skip
EMPLOYMENT_TYPES = ("full_time", "part_time", "substitute")
REQUEST_KINDS = ("weekly", "time_off", "unavailable")


class StaffProfile(Base):
    __tablename__ = "staff_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    job_title: Mapped[str] = mapped_column(String(30))
    employment_type: Mapped[str] = mapped_column(String(15), default="full_time")
    start_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    hourly_rate_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)  # restricted view
    max_weekly_hours: Mapped[float | None] = mapped_column(Float, nullable=True)  # None = setting
    home_room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    clock_required: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    pin_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pin_failed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    pin_locked_until: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    badge_hash: Mapped[str | None] = mapped_column(
        String(64), unique=True, index=True, nullable=True
    )
    user: Mapped[User] = relationship()


class AvailabilityWindow(Base):
    """The approved weekly pattern: one row per available block."""

    __tablename__ = "availability_windows"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)  # 0 = Monday
    start_time: Mapped[dt.time] = mapped_column(Time)
    end_time: Mapped[dt.time] = mapped_column(Time)


class AvailabilityException(Base):
    __tablename__ = "availability_exceptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(15))  # time_off | unavailable
    start_date: Mapped[dt.date] = mapped_column(Date)
    end_date: Mapped[dt.date] = mapped_column(Date)
    start_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)  # None = all day
    end_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)


class ChangeRequest(Base):
    """Availability or time-off change a staff member asks for; managers approve."""

    __tablename__ = "change_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(15))
    data: Mapped[dict] = mapped_column(JSON)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(500), nullable=True)


class TrainingType(Base):
    __tablename__ = "training_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[str] = mapped_column(String(10), default="training")  # training | record
    renewal_months: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )  # None = does not renew
    due_days_after_start: Mapped[int | None] = mapped_column(Integer, nullable=True)  # orientation
    hours_required: Mapped[float | None] = mapped_column(Float, nullable=True)  # annual PD hours
    counts_hours: Mapped[bool] = mapped_column(Boolean, default=False)  # sums hours over 12 months
    required_job_titles: Mapped[list] = mapped_column(JSON, default=list)
    safety_critical: Mapped[bool] = mapped_column(
        Boolean, default=False
    )  # CPR / first aid for room cover
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class TrainingRecord(Base):
    __tablename__ = "training_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    type_id: Mapped[int] = mapped_column(ForeignKey("training_types.id"), index=True)
    completed_on: Mapped[dt.date] = mapped_column(Date)
    provider: Mapped[str | None] = mapped_column(String(200), nullable=True)
    expires_on: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    certificate_file: Mapped[str | None] = mapped_column(String(80), nullable=True)  # our own name
    certificate_name: Mapped[str | None] = mapped_column(String(200), nullable=True)  # shown name
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


# ---------------------------------------------------------------- Phase 3: scheduling
SHIFT_SOURCES = ("solver", "pattern", "manual")
TEACHER_TITLES = ("lead_teacher", "assistant_teacher", "floater", "substitute")
SUPPORT_TITLES = ("director", "office_assistant", "cook")


class Child(Base):
    """Enrolled child. Seed and demo data only ever use made-up names."""

    __tablename__ = "children"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    dob: Mapped[dt.date] = mapped_column(Date)
    enrolled_from: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    enrolled_until: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    room_override_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    photo_consent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    invoice_frequency: Mapped[str | None] = mapped_column(
        String(7), nullable=True
    )  # weekly | monthly; none = center default
    slots: Mapped[list[ChildSlot]] = relationship(
        back_populates="child", cascade="all, delete-orphan", order_by="ChildSlot.weekday"
    )


class ChildSlot(Base):
    """Fixed weekly schedule: one row per day of the week the child attends."""

    __tablename__ = "child_slots"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)  # 0 = Monday
    start_time: Mapped[dt.time] = mapped_column(Time)
    end_time: Mapped[dt.time] = mapped_column(Time)
    child: Mapped[Child] = relationship(back_populates="slots")


class Schedule(Base):
    __tablename__ = "schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    week_start: Mapped[dt.date] = mapped_column(Date, unique=True)  # a Monday
    status: Mapped[str] = mapped_column(String(12), default="draft")  # draft | published
    solver_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    solved_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    published_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    published_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    shifts: Mapped[list[Shift]] = relationship(
        back_populates="schedule",
        cascade="all, delete-orphan",
        order_by="Shift.date, Shift.start_time",
    )


class Shift(Base):
    __tablename__ = "shifts"

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("schedules.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    date: Mapped[dt.date] = mapped_column(Date, index=True)
    start_time: Mapped[dt.time] = mapped_column(Time)
    end_time: Mapped[dt.time] = mapped_column(Time)
    break_start: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    break_end: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    label: Mapped[str | None] = mapped_column(String(30), nullable=True)  # opening, middle, ...
    paid_hours: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(10), default="manual")
    locked: Mapped[bool] = mapped_column(Boolean, default=False)  # kept when the solver re-runs
    status: Mapped[str] = mapped_column(String(12), default="scheduled")  # scheduled | called_out
    confirmed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    schedule: Mapped[Schedule] = relationship(back_populates="shifts")
    user: Mapped[User] = relationship(foreign_keys=[user_id])
    room: Mapped[Room | None] = relationship(foreign_keys=[room_id])


class ShiftSwap(Base):
    """A staff member hands a shift to a colleague: colleague accepts, then a manager approves."""

    __tablename__ = "shift_swaps"

    id: Mapped[int] = mapped_column(primary_key=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("shifts.id"), index=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    colleague_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(20), default="pending_colleague", index=True)
    # pending_colleague | pending_manager | approved | declined | denied | cancelled
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    colleague_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)


class KioskDevice(Base):
    """A tablet allowed to run the clock-in screen. Only a hash of its secret is stored."""

    __tablename__ = "kiosk_devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_seen_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)


class TimeEntry(Base):
    """One stretch of work. A break is simply a clock-out followed by a clock-in."""

    __tablename__ = "time_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    clock_in: Mapped[dt.datetime] = mapped_column(UTCDateTime, index=True)
    clock_out: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    source: Mapped[str] = mapped_column(String(10), default="kiosk")  # kiosk | manual
    kiosk_id: Mapped[int | None] = mapped_column(ForeignKey("kiosk_devices.id"), nullable=True)
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
    edit_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    edited_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    voided: Mapped[bool] = mapped_column(Boolean, default=False)  # never deleted, only voided
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    user: Mapped[User] = relationship(foreign_keys=[user_id])


# ---------------------------------------------------------------- Phase 5: text messages
class SmsConsent(Base):
    """Recorded permission to text one phone number. Texting is refused without it."""

    __tablename__ = "sms_consents"

    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True)  # digits only
    name: Mapped[str] = mapped_column(String(200), default="")
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    source: Mapped[str] = mapped_column(
        String(20)
    )  # signed_form | website_form | verbal_logged | reply_start
    wording: Mapped[str] = mapped_column(
        String(500), default=""
    )  # exactly what the person agreed to
    opted_in_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    opted_out_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    recorded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class RoutineTask(Base):
    """One task in a room's daily routine, for example 'Diaper changes (morning)' at 09:00.

    `parts` is how many people share it (three diaper sets means three parts). Sample
    routines start with confirmed=False until the director confirms them.
    """

    __tablename__ = "routine_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    time_of_day: Mapped[dt.time] = mapped_column(Time)
    parts: Mapped[int] = mapped_column(Integer, default=1)
    part_label: Mapped[str | None] = mapped_column(String(30), nullable=True)  # "set", "group"
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    room: Mapped[Room] = relationship(foreign_keys=[room_id])


class TaskAssignment(Base):
    """Who does one part of one task on one day, and whether it was done."""

    __tablename__ = "task_assignments"
    __table_args__ = (UniqueConstraint("task_id", "date", "part", name="uq_task_assignment_part"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("routine_tasks.id"), index=True)
    date: Mapped[dt.date] = mapped_column(Date, index=True)
    part: Mapped[int] = mapped_column(Integer, default=1)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)
    assigned_by: Mapped[str] = mapped_column(String(10), default="system")  # system | manager
    flag: Mapped[str | None] = mapped_column(
        String(30), nullable=True
    )  # doubled_up | no_teacher | not_in_room
    done_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    done_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    task: Mapped[RoutineTask] = relationship(foreign_keys=[task_id])
    user: Mapped[User | None] = relationship(foreign_keys=[user_id])
    done_by: Mapped[User | None] = relationship(foreign_keys=[done_by_id])


# ---------------------------------------------------------------- Phase 7: finance
PAYERS = ("cca", "private")
EXPENSE_RECURRENCE = ("none", "weekly", "monthly", "yearly")


class ChildBilling(Base):
    """What a child brings in each week, from a start date until the next record.

    A CCA child has a state amount and a parent co-pay; a privately paying child has only
    the parent amount (the tuition). Revenue = state + parent. Records are never edited in
    place for a rate change: add a new record with a new start date so history stays right.
    """

    __tablename__ = "child_billing"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    effective_from: Mapped[dt.date] = mapped_column(Date, index=True)
    payer: Mapped[str] = mapped_column(String(10))  # cca | private
    state_weekly_cents: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    parent_weekly_cents: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    voided: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    child: Mapped[Child] = relationship(foreign_keys=[child_id])


class Expense(Base):
    """An overhead or other cost. Payroll from the time clock is worked out, not stored here.

    A repeating expense (rent every month) is one row; a one-off has recurrence 'none' and
    counts on start_date only. Rows are voided, never deleted.
    """

    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(60), index=True)
    amount_cents: Mapped[int] = mapped_column(Integer)
    recurrence: Mapped[str] = mapped_column(String(10), default="none")
    start_date: Mapped[dt.date] = mapped_column(Date, index=True)
    end_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    voided: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


# ---------------------------------------------------------------- Phase 8: families, attendance, health


class Guardian(Base):
    """A parent or other adult responsible for a child. May have a portal login (a user with role parent)."""

    __tablename__ = "guardians"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    language: Mapped[str] = mapped_column(String(5), default="en")
    daily_report_email: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class ChildGuardian(Base):
    __tablename__ = "child_guardians"
    __table_args__ = (UniqueConstraint("child_id", "guardian_id", name="uq_child_guardian"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    guardian_id: Mapped[int] = mapped_column(ForeignKey("guardians.id"), index=True)
    relationship_label: Mapped[str] = mapped_column(String(40), default="parent")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    can_pickup: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class AuthorizedPickup(Base):
    """A person with no login who may collect a child (grandparent, neighbour, nanny)."""

    __tablename__ = "authorized_pickups"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    relationship_label: Mapped[str] = mapped_column(String(40), default="other")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    valid_on: Mapped[dt.date | None] = mapped_column(
        Date, nullable=True
    )  # one-time pickup: only that day


class AbsenceReport(Base):
    """A family tells the center the child will not come on a day."""

    __tablename__ = "absence_reports"
    __table_args__ = (UniqueConstraint("child_id", "day", name="uq_absence_child_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reported_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class PickupRequest(Base):
    """A family asks that someone not on the list may collect the child on one day. The director or admin decides."""

    __tablename__ = "pickup_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    relationship_label: Mapped[str] = mapped_column(String(40), default="other")
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(
        String(10), default="pending", index=True
    )  # pending | approved | denied | cancelled
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    pickup_id: Mapped[int | None] = mapped_column(
        ForeignKey("authorized_pickups.id"), nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class ChildDocument(Base):
    """A record a family uploads for the center (immunization record, physical form). Staff review it."""

    __tablename__ = "child_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # immunization | physical | other
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(40))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    size: Mapped[int] = mapped_column(Integer)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    status: Mapped[str] = mapped_column(
        String(10), default="received"
    )  # received | accepted | rejected
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(300), nullable=True)


class DeletionRequest(Base):
    """A parent asks to close their own portal account. Only the director or admin completes it."""

    __tablename__ = "deletion_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    guardian_id: Mapped[int] = mapped_column(ForeignKey("guardians.id"), index=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(
        String(10), default="requested", index=True
    )  # requested | completed | declined | cancelled
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    handled_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    handled_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(300), nullable=True)


class CenterEvent(Base):
    """An event families can see on the calendar (open house, picture day, parent night)."""

    __tablename__ = "center_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    start_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    voided: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class Attendance(Base):
    """One visit: arrival and departure. A child can have more than one visit a day."""

    __tablename__ = "attendance"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(10), default="present")  # present | absent
    checked_in_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    in_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    in_by_guardian_id: Mapped[int | None] = mapped_column(ForeignKey("guardians.id"), nullable=True)
    dropped_off_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    checked_out_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    out_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    out_by_guardian_id: Mapped[int | None] = mapped_column(
        ForeignKey("guardians.id"), nullable=True
    )
    picked_up_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    pickup_kind: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )  # guardian|authorized|override
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    unscheduled: Mapped[bool] = mapped_column(Boolean, default=False)
    voided: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class ChildHealth(Base):
    """Health record. Never logged, never emailed; the audit log keeps field names only."""

    __tablename__ = "child_health"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), unique=True, index=True)
    allergies: Mapped[str | None] = mapped_column(String(500), nullable=True)
    medications: Mapped[str | None] = mapped_column(String(500), nullable=True)
    conditions: Mapped[str | None] = mapped_column(String(500), nullable=True)
    dietary: Mapped[str | None] = mapped_column(String(300), nullable=True)
    special_instructions: Mapped[str | None] = mapped_column(String(500), nullable=True)
    physician_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    physician_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    physical_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    immunizations: Mapped[list | None] = mapped_column(JSON, nullable=True)  # [{"name","date"}]
    immunizations_complete: Mapped[bool] = mapped_column(Boolean, default=False)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class PrimaryCaregiver(Base):
    __tablename__ = "primary_caregivers"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="primary")  # primary | backup
    start_date: Mapped[dt.date] = mapped_column(Date)
    end_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    voided: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


INCIDENT_CATEGORIES = ("injury", "illness", "behavior", "safety", "other")
INCIDENT_SEVERITIES = ("minor", "moderate", "serious")
CARE_KINDS = ("nap", "diaper", "potty", "bottle", "meal", "activity", "mood", "note")


class Incident(Base):
    """Incident or safety report about one child. Voided, never deleted."""

    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    occurred_at: Mapped[dt.datetime] = mapped_column(UTCDateTime)
    location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    category: Mapped[str] = mapped_column(String(20))
    severity: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(String(1500))
    action_taken: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    medical_attention: Mapped[bool] = mapped_column(Boolean, default=False)
    reported_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    parent_notified_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    parent_notified_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    parent_notified_how: Mapped[str | None] = mapped_column(String(20), nullable=True)
    shared_with_parent: Mapped[bool] = mapped_column(Boolean, default=False)
    parent_ack_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    parent_ack_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    follow_up: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | closed
    closed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    closed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    voided: Mapped[bool] = mapped_column(Boolean, default=False)
    void_reason: Mapped[str | None] = mapped_column(String(250), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class CareEntry(Base):
    """One line of a child's day: nap, diaper, bottle, mood, activity, note."""

    __tablename__ = "care_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    at: Mapped[dt.datetime] = mapped_column(UTCDateTime)
    kind: Mapped[str] = mapped_column(String(12))
    detail: Mapped[str | None] = mapped_column(String(300), nullable=True)
    minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)  # nap length
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    voided: Mapped[bool] = mapped_column(Boolean, default=False)


class DailyReport(Base):
    """The parent-facing summary of a child's day. Parents see it only once published."""

    __tablename__ = "daily_reports"
    __table_args__ = (UniqueConstraint("child_id", "day", name="uq_report_child_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    summary: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    published_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    published_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class MealRecord(Base):
    """CACFP meal service record: what was served, which components, how many children."""

    __tablename__ = "meal_records"
    __table_args__ = (UniqueConstraint("day", "meal", "room_id", name="uq_meal_day_room"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    meal: Mapped[str] = mapped_column(String(20))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    menu: Mapped[str] = mapped_column(String(500))
    components: Mapped[list] = mapped_column(JSON, default=list)  # milk, fruit_veg, grain, protein
    children_served: Mapped[int] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    recorded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class ParentMessage(Base):
    """Two-way message between a family and the teachers, one thread per child."""

    __tablename__ = "parent_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    sender_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    from_parent: Mapped[bool] = mapped_column(Boolean)
    body: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    read_at: Mapped[dt.datetime | None] = mapped_column(
        UTCDateTime, nullable=True
    )  # by the other side


class SafetyChecklist(Base):
    """A reusable safety or quality checklist (playground check, fire drill, kitchen)."""

    __tablename__ = "safety_checklists"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    frequency: Mapped[str] = mapped_column(String(10))  # daily | weekly | monthly | quarterly
    items: Mapped[list] = mapped_column(JSON, default=list)  # list of strings
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ChecklistRun(Base):
    __tablename__ = "checklist_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    checklist_id: Mapped[int] = mapped_column(ForeignKey("safety_checklists.id"), index=True)
    run_on: Mapped[dt.date] = mapped_column(Date, index=True)
    done_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    results: Mapped[list] = mapped_column(JSON, default=list)  # [{"item","ok","note"}]
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class CorrectiveAction(Base):
    """A fix that a failed checklist item calls for. Stays open until someone closes it."""

    __tablename__ = "corrective_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("checklist_runs.id"), nullable=True)
    item: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    due_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | done
    done_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    done_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    done_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class CarePhoto(Base):
    """A photo of one child for the family's daily update. Re-encoded to strip location data."""

    __tablename__ = "care_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    caption: Mapped[str | None] = mapped_column(String(200), nullable=True)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    voided: Mapped[bool] = mapped_column(Boolean, default=False)


class Announcement(Base):
    """A notice for every family or one room, optionally with photos. Photos are only allowed
    when every child shown has photo consent; the children shown are recorded."""

    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(2000))
    room_id: Mapped[int | None] = mapped_column(
        ForeignKey("rooms.id"), nullable=True
    )  # none = everyone
    featured_child_ids: Mapped[list] = mapped_column(JSON, default=list)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    voided: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    voided_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    urgent: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )  # a closure or safety notice


class MobileSession(Base):
    """A signed-in phone for the store app. Parents only. The refresh token is stored hashed."""

    __tablename__ = "mobile_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    prev_refresh_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    device_name: Mapped[str] = mapped_column(String(80), default="phone")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_used_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[dt.datetime] = mapped_column(UTCDateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    revoked_reason: Mapped[str | None] = mapped_column(String(40), nullable=True)


class PushSubscription(Base):
    """One phone or browser that agreed to notifications. Holds the push address only."""

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(String(600), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class DeviceToken(Base):
    """A phone running the store app that agreed to notifications. Holds the push token only."""

    __tablename__ = "device_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    platform: Mapped[str] = mapped_column(String(10))  # ios | android
    token: Mapped[str] = mapped_column(String(512), unique=True)
    mobile_session_id: Mapped[int | None] = mapped_column(
        ForeignKey("mobile_sessions.id"), nullable=True, index=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class PushPref(Base):
    """Which kinds of notification a parent wants. Missing = everything on."""

    __tablename__ = "push_prefs"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    prefs: Mapped[dict] = mapped_column(JSON, default=dict)


class PushMessage(Base):
    """A notification waiting to go out, or the record of one. Never holds names, amounts or message text."""

    __tablename__ = "push_messages"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_push_user_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    key: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(
        String(10), default="pending", index=True
    )  # pending | sent | held | failed | expired
    urgent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    send_after: Mapped[dt.datetime] = mapped_column(UTCDateTime)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    sent_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    error: Mapped[str | None] = mapped_column(String(200), nullable=True)


class AnnouncementPhoto(Base):
    __tablename__ = "announcement_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    announcement_id: Mapped[int] = mapped_column(ForeignKey("announcements.id"), index=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)


CONTRACT_STATUSES = ("draft", "sent", "signed", "executed", "declined", "void")


class ContractTemplate(Base):
    """Wording for an enrollment agreement. Must be approved by the director before use."""

    __tablename__ = "contract_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    language: Mapped[str] = mapped_column(String(5), default="en")
    body: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class Contract(Base):
    """One enrollment agreement for one child. The text is copied in when it is made and cannot
    change once sent; the SHA-256 of that text is recorded so any later change is detectable."""

    __tablename__ = "contracts"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    template_id: Mapped[int | None] = mapped_column(
        ForeignKey("contract_templates.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(5), default="en")
    body: Mapped[str] = mapped_column(Text)
    body_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)  # set when sent
    start_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="draft", index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    sent_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    expires_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    family_signed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    executed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    void_reason: Mapped[str | None] = mapped_column(String(250), nullable=True)
    voided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    voided_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    signers: Mapped[list[ContractSigner]] = relationship(
        back_populates="contract", cascade="all, delete-orphan", order_by="ContractSigner.id"
    )


class ContractSigner(Base):
    """A person who must sign: each parent, then the center's representative."""

    __tablename__ = "contract_signers"

    id: Mapped[int] = mapped_column(primary_key=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("contracts.id"), index=True)
    guardian_id: Mapped[int | None] = mapped_column(ForeignKey("guardians.id"), nullable=True)
    is_center: Mapped[bool] = mapped_column(Boolean, default=False)
    display_name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(
        String(10), default="pending"
    )  # pending | signed | declined
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    typed_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    signed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    consent_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    consent_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True)
    decline_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    contract: Mapped[Contract] = relationship(back_populates="signers")


class Invoice(Base):
    """A tuition or fee invoice for one child, billed to one parent. Never deleted, only voided."""

    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("number", name="uq_invoice_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str | None] = mapped_column(String(30), nullable=True)  # assigned when issued
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    guardian_id: Mapped[int] = mapped_column(ForeignKey("guardians.id"), index=True)
    period_start: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[dt.date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(
        String(8), default="draft", index=True
    )  # draft | open | void
    memo: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    issued_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    void_reason: Mapped[str | None] = mapped_column(String(250), nullable=True)
    lines: Mapped[list[InvoiceLine]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="InvoiceLine.id"
    )
    payments: Mapped[list[Payment]] = relationship(back_populates="invoice", order_by="Payment.id")


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    description: Mapped[str] = mapped_column(String(200))
    amount_cents: Mapped[int] = mapped_column(Integer)  # negative for credits
    payer: Mapped[str] = mapped_column(String(6), default="family")  # family | state
    invoice: Mapped[Invoice] = relationship(back_populates="lines")


class Payment(Base):
    """Money received (or given back) against an invoice. Voided, never deleted."""

    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("provider_ref", name="uq_payment_provider_ref"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    kind: Mapped[str] = mapped_column(String(7), default="payment")  # payment | refund
    payer: Mapped[str] = mapped_column(String(6), default="family")  # family | state
    amount_cents: Mapped[int] = mapped_column(Integer)  # refunds are negative
    method: Mapped[str] = mapped_column(String(10))  # card | bank | cash | check | other | state
    received_on: Mapped[dt.date] = mapped_column(Date)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    provider_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    refunds_payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"), nullable=True)
    note: Mapped[str | None] = mapped_column(String(250), nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    voided: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    void_reason: Mapped[str | None] = mapped_column(String(250), nullable=True)
    recorded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    invoice: Mapped[Invoice] = relationship(back_populates="payments")


class AutoPay(Base):
    """A parent's saved payment method and their permission to charge it on due dates."""

    __tablename__ = "autopay"

    id: Mapped[int] = mapped_column(primary_key=True)
    guardian_id: Mapped[int] = mapped_column(ForeignKey("guardians.id"), unique=True)
    customer_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    payment_method_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(30), nullable=True)
    last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    exp_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exp_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    consented_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    consent_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    consent_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    disabled_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    disabled_reason: Mapped[str | None] = mapped_column(String(250), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class AutoPayAttempt(Base):
    __tablename__ = "autopay_attempts"
    __table_args__ = (UniqueConstraint("invoice_id", "attempt_on", name="uq_autopay_inv_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    attempt_on: Mapped[dt.date] = mapped_column(Date)
    amount_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10))  # processing | succeeded | failed
    provider_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class PaymentSession(Base):
    """A hosted checkout we started. The webhook trusts this record, never the metadata."""

    __tablename__ = "payment_sessions"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))  # payment | setup
    guardian_id: Mapped[int] = mapped_column(ForeignKey("guardians.id"), index=True)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"), nullable=True)
    amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    completed_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)


class WebhookEvent(Base):
    __tablename__ = "webhook_events"

    event_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    type: Mapped[str] = mapped_column(String(80))
    received_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
