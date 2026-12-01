"""Follow-up automation, driven by lead state and a clock so it is easy to test.

`run_followups(db, now)` looks at every open lead and enqueues whatever is due. The
idempotency key of each message names its event, so running it twice, or after a
restart, never sends the same message twice. History-only leads are skipped, a parent's
reply stops the follow-ups and repeats, and unsubscribed families are skipped by the
notification engine.
"""

import datetime as dt

from sqlalchemy.orm import Session

from ..models import (
    Lead,
    LeadStatus,
    LeadTask,
    Message,
    RateSheet,
    Role,
    Tour,
    User,
    utcnow,
)
from . import leads as lead_service
from . import notifications
from .settings_service import get_setting

PAPERWORK_LABELS = {
    "vaccination_record": {
        "en": "Vaccination record",
        "es": "Registro de vacunas",
        "ar": "سجل التطعيمات",
    },
    "enrollment_form": {
        "en": "Enrollment form",
        "es": "Formulario de inscripción",
        "ar": "استمارة التسجيل",
    },
    "physical_form": {
        "en": "Physical form",
        "es": "Formulario de examen físico",
        "ar": "نموذج الفحص الطبي",
    },
    "permission_form": {
        "en": "Permission form",
        "es": "Formulario de permisos",
        "ar": "نموذج الإذن",
    },
    "allergy_form": {"en": "Allergy form", "es": "Formulario de alergias", "ar": "نموذج الحساسية"},
    "parent_handbook": {
        "en": "Parent handbook acknowledgment",
        "es": "Acuse de recibo del manual para padres",
        "ar": "الإقرار باستلام دليل أولياء الأمور",
    },
}
FALLBACK_CHILD = {"en": "your child", "es": "su hijo o hija", "ar": "طفلكم"}
FALLBACK_START = {"en": "your start date", "es": "su fecha de inicio", "ar": "موعد البدء"}


def _ts(d: dt.datetime) -> int:
    return int(d.timestamp())


def current_rate_sheet(db: Session, today: dt.date) -> RateSheet | None:
    return (
        db.query(RateSheet)
        .filter(RateSheet.start_date <= today, RateSheet.end_date >= today)
        .order_by(RateSheet.start_date.desc())
        .first()
    )


def _window_opens(db: Session) -> dt.time:
    """When messages may go out in the morning (setting quiet_hours_end)."""
    h, m = str(get_setting(db, "quiet_hours_end")).split(":")[:2]
    return dt.time(int(h), int(m))


def _lead_context(db: Session, lead: Lead, now: dt.datetime, tour: Tour | None = None) -> dict:
    lang = lead.language if lead.language in FALLBACK_CHILD else "en"
    local = lead_service.tz(db)
    ctx = {
        "parent_name": lead.parent_name,
        "child_name": lead.child_name or FALLBACK_CHILD[lang],
        "director_name": get_setting(db, "director_display_name"),
        "start_date": (
            lead.start_date_wanted.strftime("%B %d, %Y")
            if lead.start_date_wanted
            else FALLBACK_START[lang]
        ),
    }
    missing = lead_service.paperwork_missing(lead)
    if missing:
        ctx["missing_paperwork"] = "\n".join(f"- {PAPERWORK_LABELS[i][lang]}" for i in missing)
    sheet = current_rate_sheet(db, now.astimezone(local).date())
    if sheet:
        ctx["rate_sheet"] = sheet.body
    if tour:
        ctx["tour_date"] = tour.scheduled_at.astimezone(local).strftime("%A, %B %d at %I:%M %p")
    return ctx


class EmailRun:
    def __init__(self, db: Session, now: dt.datetime):
        self.db, self.now = db, now
        self.sent = 0
        self.blocked = 0

    def family(self, lead: Lead, template: str, key: str, tour: Tour | None = None) -> None:
        if not lead.email:
            return
        if self.db.query(Message).filter_by(idempotency_key=key).first():
            return
        try:
            notifications.enqueue(
                self.db,
                template_key=template,
                language=lead.language,
                recipient_email=lead.email,
                recipient_name=lead.parent_name,
                context=_lead_context(self.db, lead, self.now, tour),
                now=self.now,
                idempotency_key=key,
                related_type="lead",
                related_id=str(lead.id),
            )
            self.sent += 1
        except notifications.NotificationError as exc:
            self.blocked += 1
            lead_service.add_system_note(
                self.db,
                lead,
                f"Automatic email '{template}' is blocked: {exc}",
                key=f"blocked-{lead.id}-{template}",
            )

    def staff(
        self,
        users: list[User],
        template: str,
        key: str,
        context: dict,
        lead: Lead | None = None,
        attachments: list | None = None,
        urgent: bool = False,
    ):
        for u in users:
            k = f"{key}-{u.id}"
            if self.db.query(Message).filter_by(idempotency_key=k).first():
                continue
            try:
                notifications.enqueue(
                    self.db,
                    template_key=template,
                    language=u.language,
                    recipient_email=u.email,
                    recipient_name=u.name,
                    context=context,
                    now=self.now,
                    idempotency_key=k,
                    related_type="lead" if lead else None,
                    related_id=str(lead.id) if lead else None,
                    attachments=attachments,
                    urgent=urgent,
                )
                self.sent += 1
            except notifications.NotificationError:
                self.blocked += 1


def _users(db: Session, *roles: str) -> list[User]:
    return db.query(User).filter(User.active.is_(True), User.role.in_(roles)).all()


def _repeat_index(now: dt.datetime, t0: dt.datetime, days: int) -> int:
    return int((now - t0) / dt.timedelta(days=days))


def _lead_rules(run: EmailRun, lead: Lead) -> None:
    db, now = run.db, run.now
    s, t0 = lead.status, lead.status_changed_at
    stamp = _ts(t0)

    # a lead moved on before the worker ran still gets its thank-you, but only within a day
    if lead.created_status == LeadStatus.NEW and (
        s == LeadStatus.NEW or now - lead.created_at <= dt.timedelta(days=1)
    ):
        run.family(lead, "lead_thank_you", f"lead-{lead.id}-thank-you")

    reminder = dt.timedelta(hours=int(get_setting(db, "followup_tour_reminder_hours")))
    for tour in lead.tours:
        if tour.outcome == "scheduled" and tour.scheduled_at > now:
            run.family(lead, "tour_confirmation", f"tour-{tour.id}-confirm", tour)
            booked_in_time = tour.created_at < tour.scheduled_at - reminder
            if booked_in_time and now >= tour.scheduled_at - reminder:
                run.family(lead, "tour_reminder", f"tour-{tour.id}-remind", tour)
        if tour.outcome == "no_show" and tour.outcome_at:
            local = tour.outcome_at.astimezone(lead_service.tz(db))
            morning = dt.datetime.combine(
                local.date() + dt.timedelta(days=1), _window_opens(db), tzinfo=local.tzinfo
            )
            if now >= morning:
                run.family(lead, "tour_no_show", f"tour-{tour.id}-noshow", tour)

    if s == LeadStatus.TOURED and not lead.replied:
        first_due = t0 + dt.timedelta(hours=int(get_setting(db, "followup_toured_first_hours")))
        second_due = first_due + dt.timedelta(
            days=int(get_setting(db, "followup_toured_second_days"))
        )
        if now >= first_due:
            run.family(lead, "toured_followup_1", f"lead-{lead.id}-toured1-{stamp}")
        first_sent = (
            db.query(Message).filter_by(idempotency_key=f"lead-{lead.id}-toured1-{stamp}").first()
        )
        if now >= second_due and first_sent:
            run.family(lead, "toured_followup_2", f"lead-{lead.id}-toured2-{stamp}")

    elif s == LeadStatus.INTERESTED:
        run.family(lead, "interested_next_steps", f"lead-{lead.id}-interested-{stamp}")

    elif s == LeadStatus.PENDING_PAPERWORK and lead_service.paperwork_missing(lead):
        n = _repeat_index(now, t0, int(get_setting(db, "followup_paperwork_repeat_days")))
        if n == 0 or not lead.replied:
            run.family(lead, "paperwork_missing", f"lead-{lead.id}-paperwork-{stamp}-{n}")
        waited = (now - t0).days
        if waited >= int(get_setting(db, "followup_paperwork_alert_days")):
            run.staff(
                _users(db, Role.DIRECTOR),
                "paperwork_overdue_alert",
                f"paperwork-alert-{lead.id}-{stamp}",
                {
                    "parent_name": lead.parent_name,
                    "child_name": lead.child_name or "the child",
                    "days_waiting": str(waited),
                },
                lead,
            )
            if (
                not db.query(LeadTask)
                .filter_by(dedupe_key=f"paperwork-task-{lead.id}-{stamp}")
                .first()
            ):
                director = _users(db, Role.DIRECTOR)
                db.add(
                    LeadTask(
                        lead_id=lead.id,
                        title=f"Paperwork pending {waited} days for {lead.parent_name}",
                        assigned_to_id=director[0].id if director else None,
                        due_date=now.date(),
                        dedupe_key=f"paperwork-task-{lead.id}-{stamp}",
                    )
                )

    elif s == LeadStatus.WAITING_FOR_CCA:
        n = _repeat_index(now, t0, int(get_setting(db, "followup_cca_checkin_days")))
        if n == 0 or not lead.replied:
            run.family(lead, "cca_waiting", f"lead-{lead.id}-cca-{stamp}-{n}")

    elif s == LeadStatus.ACTIVE:
        run.family(lead, "welcome_active", f"lead-{lead.id}-welcome-{stamp}")

    elif s == LeadStatus.WAITLIST:
        n = _repeat_index(now, t0, int(get_setting(db, "followup_waitlist_checkin_days")))
        if n == 0:
            run.family(lead, "waitlist_confirmation", f"lead-{lead.id}-waitlist-{stamp}-0")
        elif not lead.replied:
            run.family(lead, "waitlist_checkin", f"lead-{lead.id}-waitlist-{stamp}-{n}")


def _rate_sheet_reminders(run: EmailRun) -> None:
    db = run.db
    local = lead_service.tz(db)
    today = run.now.astimezone(local).date()
    lead_days = dt.timedelta(days=int(get_setting(db, "rate_sheet_reminder_days")))
    team = _users(db, Role.DIRECTOR, Role.OFFICE)
    for sheet in db.query(RateSheet):
        if db.query(RateSheet).filter(RateSheet.start_date > sheet.end_date).first():
            continue  # a newer sheet already covers what follows
        ctx = {"rate_sheet_name": sheet.name, "end_date": sheet.end_date.strftime("%B %d, %Y")}
        if sheet.end_date - lead_days <= today <= sheet.end_date:
            run.staff(team, "rate_sheet_expiring", f"rates-{sheet.id}-early", ctx)
        if today >= sheet.end_date:
            run.staff(team, "rate_sheet_expiring", f"rates-{sheet.id}-final", ctx)


def build_digest(db: Session, now: dt.datetime) -> str:
    local = lead_service.tz(db)
    today = now.astimezone(local).date()
    week_ago = now - dt.timedelta(days=7)
    count = lambda status: db.query(Lead).filter_by(status=status, history_only=False).count()  # noqa: E731
    upcoming = (
        db.query(Tour)
        .filter(
            Tour.outcome == "scheduled",
            Tour.scheduled_at >= now,
            Tour.scheduled_at < now + dt.timedelta(days=7),
        )
        .count()
    )
    overdue = db.query(LeadTask).filter(LeadTask.done.is_(False), LeadTask.due_date < today).count()
    soon = [r for r in db.query(RateSheet) if today <= r.end_date <= today + dt.timedelta(days=30)]
    lines = [
        f"New leads in the last 7 days: {db.query(Lead).filter(Lead.created_at >= week_ago).count()}",
        f"Tours scheduled in the next 7 days: {upcoming}",
        f"Toured and waiting for a decision: {count(LeadStatus.TOURED)}",
        f"Interested: {count(LeadStatus.INTERESTED)}",
        f"Pending paperwork: {count(LeadStatus.PENDING_PAPERWORK)}",
        f"Waiting for CCA: {count(LeadStatus.WAITING_FOR_CCA)}",
        f"On the waitlist: {count(LeadStatus.WAITLIST)}",
        f"Overdue tasks: {overdue}",
    ]
    lines += [f"Rates '{r.name}' end on {r.end_date.strftime('%B %d')}" for r in soon]
    from . import forecast, metrics  # imported here: these modules import this one

    lines += forecast.digest_lines(db, today)
    t = metrics.training_summary(db, today)
    a = metrics.approvals(db)
    nxt = metrics.next_schedule_status(db, today)["weeks"]
    lines += ["", "TEAM AND SCHEDULES"]
    lines += [
        f"Schedule for the week of {w['week_start']:%b %d}: {w['status'].replace('none', 'not started')}"
        for w in nxt
    ]
    lines.append(
        f"Training and records: {t['expired']} expired, {t['missing']} missing, {t['expiring']} expiring soon"
    )
    lines.append(
        f"Waiting for your approval: {a['time_off_and_availability']} time-off or availability requests, {a['shift_swaps']} shift swaps, {a['emails_to_review']} emails to read and release"
    )
    return "\n".join(lines)


def _digest(run: EmailRun) -> None:
    db = run.db
    local = run.now.astimezone(lead_service.tz(db))
    if local.weekday() != int(get_setting(db, "digest_weekday")):
        return
    year, week, _ = local.isocalendar()
    run.staff(
        _users(db, Role.DIRECTOR, Role.OFFICE),
        "weekly_digest",
        f"digest-{year}-{week}",
        {
            "digest": build_digest(db, run.now),
            "director_name": get_setting(db, "director_display_name"),
        },
    )


def run_followups(db: Session, now: dt.datetime | None = None, lead_id: int | None = None) -> dict:
    now = now or utcnow()
    run = EmailRun(db, now)
    q = db.query(Lead).filter(Lead.history_only.is_(False), Lead.status != LeadStatus.NOT_ENROLLED)
    if lead_id:
        q = q.filter(Lead.id == lead_id)
    for lead in q:
        _lead_rules(run, lead)
    if lead_id is None:
        _rate_sheet_reminders(run)
        _digest(run)
    db.commit()
    return {"queued": run.sent, "blocked": run.blocked}
