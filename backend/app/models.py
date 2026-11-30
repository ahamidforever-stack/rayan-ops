from __future__ import annotations

import datetime as dt

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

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
    ALL = (ADMIN, DIRECTOR, OFFICE, TEACHER, SUBSTITUTE, COOK)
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
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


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
