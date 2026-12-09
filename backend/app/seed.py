"""Fake demo data only. Real staff, parents and children are entered in the app, never here.

Run: python -m app.seed
"""

import datetime as dt

from sqlalchemy.orm import Session

from .config import get_config
from .db import SessionLocal
from .models import (
    MessageTemplate,
    Role,
    Room,
    StaffProfile,
    TemplateVersion,
    TrainingType,
    User,
)
from .security import hash_password
from .seed_routines import seed_routines
from .seed_templates import FAMILY, STAFF, TRAINING_TYPES
from .services.settings_service import ensure_defaults

ROOMS = [
    # name, capacity, age min months, age max months, ratio, mixed ratio, order
    ("Infant", 16, 1, 14, 4, None, 1),
    ("Toddler", 24, 24, 35, 7, 4, 2),
    ("Preschool", 18, 36, 71, 10, None, 3),
]

DEMO_USERS = [
    ("admin@demo.example", "Demo Admin", Role.ADMIN),
    ("director@demo.example", "Demo Director", Role.DIRECTOR),
    ("office@demo.example", "Demo Office Assistant", Role.OFFICE),
    ("teacher@demo.example", "Demo Teacher", Role.TEACHER),
    ("cook@demo.example", "Demo Cook", Role.COOK),
]

# Starter wording for the director to edit and approve. Spanish and Arabic are plain
# drafts for review by a native speaker before approval.
TEMPLATES = {
    "lead_thank_you": {
        "en": (
            "Thank you for contacting Rayan Academy",
            "Hello {{parent_name}},\n\nThank you for your interest in Rayan Academy for "
            "{{child_name}}. We would love to show you around. You can choose a tour time on "
            "our website, or reply to this email.\n\nWarm regards,\n{{director_name}}",
        ),
        "es": (
            "Gracias por contactar a Rayan Academy",
            "Hola {{parent_name}},\n\nGracias por su interés en Rayan Academy para "
            "{{child_name}}. Nos encantaría mostrarle el centro. Puede elegir una hora de "
            "visita en nuestro sitio web o responder a este correo.\n\nSaludos cordiales,\n"
            "{{director_name}}",
        ),
        "ar": (
            "شكرًا لتواصلكم مع أكاديمية ريان",
            "مرحبًا {{parent_name}}،\n\nنشكركم على اهتمامكم بأكاديمية ريان لطفلكم "
            "{{child_name}}. يسعدنا أن نزوركم المركز. يمكنكم اختيار موعد للزيارة عبر موقعنا "
            "أو الرد على هذه الرسالة.\n\nمع خالص التحية،\n{{director_name}}",
        ),
    },
}


def seed(db: Session, demo_users: bool = True) -> None:
    ensure_defaults(db)
    for name, cap, amin, amax, ratio, mixed, order in ROOMS:
        if not db.query(Room).filter_by(name=name).first():
            db.add(Room(name=name, capacity=cap, age_min_months=amin, age_max_months=amax,
                        ratio_children=ratio, mixed_ratio_children=mixed, sort_order=order))  # fmt: skip
    password = get_config().seed_password
    for email, name, role in DEMO_USERS if demo_users else []:
        if not db.query(User).filter_by(email=email).first():
            db.add(User(email=email, name=name, role=role, password_hash=hash_password(password)))
    db.flush()
    all_templates = [(k, v, "family") for k, v in {**TEMPLATES, **FAMILY}.items()]
    all_templates += [(k, {"en": v}, "staff") for k, v in STAFF.items()]
    for key, langs, audience in all_templates:
        for lang, (subject, body) in langs.items():
            if (
                not db.query(MessageTemplate)
                .filter_by(key=key, language=lang, channel="email")
                .first()
            ):
                t = MessageTemplate(key=key, language=lang, channel="email", audience=audience)
                db.add(t)
                db.flush()
                db.add(TemplateVersion(template_id=t.id, version=1, subject=subject, body=body))
    seed_staff(db, demo_users)
    db.commit()
    seed_routines(db)
    from .services import safety as _safety

    _safety.seed_defaults(db)
    from .services import contracts as _contracts

    _contracts.seed_sample_template(db)
    db.commit()


DEMO_PROFILES = {
    "director@demo.example": "director",
    "office@demo.example": "office_assistant",
    "teacher@demo.example": "lead_teacher",
    "cook@demo.example": "cook",
}


def seed_staff(db: Session, demo_users: bool = True) -> None:
    for i, (name, kind, months, due, hours, critical, roles) in enumerate(TRAINING_TYPES):
        if not db.query(TrainingType).filter_by(name=name).first():
            db.add(
                TrainingType(
                    name=name, kind=kind, renewal_months=months, due_days_after_start=due,
                    counts_hours=hours, safety_critical=critical, required_job_titles=roles,
                    sort_order=i,
                )
            )  # fmt: skip
    for email, title in DEMO_PROFILES.items() if demo_users else []:
        user = db.query(User).filter_by(email=email).first()
        if user and not db.query(StaffProfile).filter_by(user_id=user.id).first():
            db.add(
                StaffProfile(
                    user_id=user.id, job_title=title, start_date=dt.date(2025, 9, 1),
                    clock_required=title != "director",
                )
            )  # fmt: skip


def bootstrap_accounts(db: Session) -> list[str]:
    """Production: create the first director and office accounts from the environment.

    Each gets the temporary SEED_PASSWORD and must change it at first sign-in.
    """
    cfg = get_config()
    made = []
    for email, name, role, title in (
        (cfg.first_director_email, cfg.first_director_name, Role.DIRECTOR, "director"),
        (cfg.first_office_email, cfg.first_office_name, Role.OFFICE, "office_assistant"),
    ):
        email = email.strip().lower()
        if not email or db.query(User).filter_by(email=email).first():
            continue
        user = User(
            email=email, name=name, role=role, must_change_password=True,
            password_hash=hash_password(cfg.seed_password),
        )  # fmt: skip
        db.add(user)
        db.flush()
        db.add(StaffProfile(user_id=user.id, job_title=title, clock_required=title != "director"))
        made.append(email)
    db.commit()
    return made


if __name__ == "__main__":
    with SessionLocal() as session:
        if get_config().is_production:
            # reference data only (rooms, templates, settings, routines) and the first accounts
            seed(session, demo_users=False)
            made = bootstrap_accounts(session)
            print("seeded reference data;", f"created accounts: {', '.join(made)}" if made else "no new accounts")  # fmt: skip
            if not made and not session.query(User).first():
                raise SystemExit("set FIRST_DIRECTOR_EMAIL so someone can sign in")
        else:
            seed(session)
            from .seed_demo import seed_demo_center

            seed_demo_center(session)
            print("seeded")
