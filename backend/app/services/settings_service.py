"""Business numbers live here as settings, never in code paths.

Each default is (value, scope, description, needs_director_confirmation).
scope "system" can be changed by admin only; "operations" by admin and director.
"""

from sqlalchemy.orm import Session

from ..models import Setting

DEFAULTS: dict[str, tuple[object, str, str, bool]] = {
    # licensing and facility
    "licensed_capacity": (
        58,
        "operations",
        "Total licensed capacity; rooms must add up to it",
        False,
    ),
    "open_time": ("06:30", "operations", "Opening time (America/Chicago)", False),
    "close_time": ("18:00", "operations", "Closing time (America/Chicago)", False),
    "min_adults_on_site": (2, "operations", "Minimum adults on site every block", False),
    "block_minutes": (30, "operations", "Length of a ratio-check block", False),
    "toddler_mixed_mode": (
        "whole_room_1_4",
        "operations",
        "whole_room_1_4 or split_group when children aged 14 months to 2 years are present",
        True,
    ),
    "combined_room_ratio_rule": (
        "youngest_child",
        "operations",
        "Ratio used when rooms are combined at opening or closing",
        True,
    ),
    # staff hours
    "max_weekly_hours": (40, "operations", "Hard weekly cap per person", False),
    "part_time_target_hours": (20, "operations", "Target weekly hours for part-time staff", False),
    "full_time_shift_hours": (8, "operations", "Standard full-time shift length", False),
    "break_minutes": (30, "operations", "Default unpaid break length", True),
    "break_unpaid_threshold_minutes": (
        20,
        "operations",
        "Breaks longer than this are unpaid",
        False,
    ),
    # training alerts
    "expiry_alert_days": ([60, 30, 7], "operations", "Days before expiry to alert", False),
    # forecast
    "hiring_lead_days": (21, "operations", "Recruit plus onboard time", False),
    "overstaff_threshold_pct": (
        15,
        "operations",
        "Hours above need that count as overstaffed",
        False,
    ),
    "overstaff_weeks": (2, "operations", "Weeks over threshold before alerting", False),
    # messaging
    "test_mode": (True, "system", "When on, every message goes only to test recipients", False),
    "test_mode_recipients": ([], "system", "Approved internal addresses used in test mode", False),
    "sender_family": (
        "admission@rayanacademy.net",
        "system",
        "From address for family emails",
        True,
    ),
    "sender_staff": ("support@rayanacademy.net", "system", "From address for staff emails", True),
    "timezone": ("America/Chicago", "system", "Local time zone", False),
    "quiet_hours_start": ("18:00", "operations", "No messages after this local time", True),
    "quiet_hours_end": ("08:00", "operations", "No messages before this local time", True),
    "urgent_bypasses_quiet_hours": (
        True,
        "operations",
        "Urgent staffing alerts ignore quiet hours",
        True,
    ),
    "max_messages_per_run": (100, "system", "Rate limit per queue run", False),
    "public_base_url": ("http://localhost:8000", "system", "Base URL for unsubscribe links", False),
    "sms_enabled": (False, "system", "Text messaging switch (stays off until approved)", False),
}


def ensure_defaults(db: Session) -> None:
    existing = {s.key for s in db.query(Setting.key).all()}
    for key, (value, scope, desc, confirm) in DEFAULTS.items():
        if key not in existing:
            db.add(
                Setting(
                    key=key,
                    value=value,
                    scope=scope,
                    description=desc,
                    needs_director_confirmation=confirm,
                )
            )
    db.commit()


def get_setting(db: Session, key: str):
    row = db.get(Setting, key)
    if row is not None:
        return row.value
    return DEFAULTS[key][0]


# Phase 1: follow-up timings (director can change any of them)
DEFAULTS.update(
    {
        "followup_toured_first_hours": (
            24,
            "operations",
            "Hours after a tour for the first follow-up",
            False,
        ),
        "followup_toured_second_days": (
            3,
            "operations",
            "Days after the first follow-up for the second",
            False,
        ),
        "followup_tour_reminder_hours": (
            24,
            "operations",
            "Hours before a tour to remind the family",
            False,
        ),
        "followup_paperwork_repeat_days": (
            3,
            "operations",
            "Repeat paperwork reminder every N days",
            True,
        ),
        "followup_paperwork_alert_days": (
            10,
            "operations",
            "Alert the director after N days pending",
            True,
        ),
        "followup_cca_checkin_days": (
            7,
            "operations",
            "Check in every N days while waiting for CCA",
            True,
        ),
        "followup_waitlist_checkin_days": (
            30,
            "operations",
            "Check in every N days while on the waitlist",
            True,
        ),
        "rate_sheet_reminder_days": (
            14,
            "operations",
            "Remind the team N days before rates end",
            False,
        ),
        "director_display_name": (
            "The Rayan Academy team",
            "operations",
            "Name used to sign family emails",
            True,
        ),
        "digest_weekday": (0, "operations", "Weekday for the director digest (0 = Monday)", False),
        "tour_webhook_secret": (
            "",
            "system",
            "Shared secret for the website tour-booking webhook",
            False,
        ),
        "tour_webhook_field_map": (
            {},
            "system",
            "Map the booking plugin's field names to ours",
            False,
        ),
    }
)


# Phase 2: training alerts and uploads
DEFAULTS.update(
    {
        "training_alert_days": (
            [60, 30, 7],
            "operations",
            "Alert at these days before expiry (staff and director)",
            True,
        ),
        "training_missing_grace_days": (
            14,
            "operations",
            "Days after the start date before a missing item triggers daily reminders",
            True,
        ),
        "certificate_max_mb": (10, "system", "Largest certificate upload in MB", False),
    }
)


# Phase 3: scheduling
DEFAULTS.update(
    {
        "shift_templates": (
            [
                {"name": "opening", "start": "06:30", "paid_hours": 8},
                {"name": "middle", "start": "08:00", "paid_hours": 8},
                {"name": "closing", "start": "09:30", "paid_hours": 8},
                {"name": "opening_half", "start": "06:30", "paid_hours": 4},
                {"name": "closing_half", "start": "14:00", "paid_hours": 4},
            ],
            "operations",
            "Shift patterns the solver may use (start time, paid hours; break is added on top)",
            True,
        ),
        "break_required_after_hours": (
            5,
            "operations",
            "Shifts with more paid hours than this get an unpaid break",
            True,
        ),
        "break_window_start_hours": (
            3,
            "operations",
            "Earliest a break may start, hours after shift start",
            True,
        ),
        "break_window_end_hours": (
            5,
            "operations",
            "Latest a break may start, hours after shift start",
            True,
        ),
        "lead_teacher_coverage": (
            "daily",
            "operations",
            "daily = a lead teacher in each room at some point each day; all_blocks = in every block with children",
            True,
        ),
        "toddler_transition_start_months": (
            14,
            "operations",
            "Age in months when a child moves from Infant to Toddler",
            False,
        ),
        "toddler_transition_end_months": (
            24,
            "operations",
            "Below this age a toddler-room child is in the transition group",
            False,
        ),
        "room_move_rule": (
            "on_date",
            "operations",
            "on_date = move the day the child reaches the age; first_of_month = the 1st of the following month",
            True,
        ),
        "solver_deterministic_seconds": (
            10,
            "system",
            "Search budget for the schedule solver (deterministic time)",
            False,
        ),
    }
)
DEFAULTS.update(
    {
        "review_each_send_templates": (
            ["waitlist_spot_offer"],
            "operations",
            "Email templates held for the director to read and release one by one",
            True,
        ),
        "review_when_quoting_rates": (
            True,
            "operations",
            "Hold any family email that quotes the rate sheet for director review",
            True,
        ),
    }
)
DEFAULTS.update(
    {
        "kiosk_allowed_ips": (
            [],
            "system",
            "If set, the clock-in screen only works from these IP addresses (the center's wifi)",
            False,
        ),
        "late_grace_minutes": (
            5,
            "operations",
            "Minutes after the shift start before someone counts as late",
            False,
        ),
        "open_entry_alert_hours": (
            14,
            "operations",
            "A clock-in with no clock-out after this many hours is flagged as missing a clock-out",
            False,
        ),
        "punch_rounding_minutes": (
            0,
            "operations",
            "Round clock times to the nearest N minutes when adding up hours (0 = exact). Confirm with your accountant",
            True,
        ),
        "overtime_after_hours": (
            40,
            "operations",
            "Hours in a Monday to Sunday week after which overtime pay applies",
            True,
        ),
        "overtime_multiplier": (1.5, "operations", "Overtime pay multiplier", True),
        "payroll_period_days": (
            14,
            "operations",
            "Length of a pay period in days (14 = bi-weekly)",
            True,
        ),
        "payroll_period_anchor": (
            "2026-11-30",
            "operations",
            "A Monday that starts a pay period (periods repeat every 14 days; Nov 30 2026 = the Monday after the 27 Nov payday)",
            True,
        ),
        "pin_max_failures": (5, "system", "Wrong PIN tries before a person is locked out", False),
        "pin_lock_minutes": (
            5,
            "system",
            "Minutes a person is locked out after too many wrong PINs",
            False,
        ),
        "min_punch_gap_seconds": (
            20,
            "system",
            "Ignore a second punch by the same person within this many seconds (double taps)",
            False,
        ),
    }
)

# Phase 4: forecast and alerts (the director confirms each of these)
DEFAULTS.update(
    {
        "forecast_horizon_weeks": (
            12,
            "operations",
            "Weeks the staffing forecast looks ahead",
            False,
        ),
        "forecast_lead_weights_expected": (
            {"pending_paperwork": 0.8, "waiting_for_cca": 0.6, "interested": 0.4, "toured": 0.25},
            "operations",
            "Chance (0 to 1) that a lead in each status enrolls: the 'expected' scenario",
            True,
        ),
        "forecast_lead_weights_optimistic": (
            {"pending_paperwork": 1.0, "waiting_for_cca": 0.9, "interested": 0.7, "toured": 0.5},
            "operations",
            "Chance (0 to 1) that a lead in each status enrolls: the 'optimistic' scenario",
            True,
        ),
        "forecast_seasonal_factors": (
            {"5": 0.85, "6": 0.85, "7": 1.1, "8": 1.1, "9": 1.1, "12": 1.1, "1": 1.1},
            "operations",
            "Month number to factor that scales lead weights (slow May to June, busy July to September and December to January)",
            True,
        ),
        "forecast_lead_hours": (
            {"start": "07:30", "end": "17:30"},
            "operations",
            "Hours a not-yet-enrolled child is assumed to attend each day",
            False,
        ),
        "forecast_program_age_months": (
            {"infant": 9, "transition": 18, "toddler": 30, "preschool": 48},
            "operations",
            "Age in months assumed for a lead with no birth date, by program",
            False,
        ),
        "hiring_lead_days": (
            21,
            "operations",
            "Days to recruit and onboard a teacher; a shortfall starting sooner is urgent",
            True,
        ),
        "overstaff_threshold_pct": (
            15,
            "operations",
            "Scheduled teacher hours this percent above need count as overstaffed",
            True,
        ),
        "overstaff_min_weeks": (
            2,
            "operations",
            "Weeks in a row of overstaffing before it is flagged",
            True,
        ),
        "alert_scenario": (
            "expected",
            "operations",
            "Scenario that triggers the urgent shortfall email: confirmed, expected or optimistic",
            True,
        ),
        "forecast_alert_minutes": (
            5,
            "system",
            "Minutes between automatic forecast alert checks",
            False,
        ),
    }
)

# Phase 5: backups (the director confirms how long copies are kept)
DEFAULTS.update(
    {
        "backup_keep_days": (30, "system", "Days every daily backup is kept", True),
        "backup_keep_months": (12, "system", "Months the first backup of each month is kept", True),
    }
)


# Phase 5: text messages (module is built but OFF)
DEFAULTS.update(
    {
        "sms_from_number": (
            "",
            "system",
            "Number texts are sent from (set when texting is approved)",
            False,
        ),
        "sms_webhook_secret": (
            "",
            "system",
            "Shared secret the text provider sends with replies (STOP and START)",
            False,
        ),
        "test_mode_sms_recipients": (
            [],
            "system",
            "In test mode every text goes only to these numbers",
            False,
        ),
        "sms_footer": (
            " Reply STOP to opt out.",
            "operations",
            "Added to every text to families",
            True,
        ),
        "sms_help_text": (
            "Rayan Academy: you get texts about your child's enrollment. Reply STOP to stop, START to resume.",
            "operations",
            "Reply sent when someone texts HELP",
            True,
        ),
    }
)


# Phase 5 extras (all default off or conservative; director confirms before use)
DEFAULTS.update(
    {
        "waitlist_auto_offers": (
            False,
            "operations",
            "Automatically prepare a spot offer for the next waitlisted family when a place opens (director still releases it)",
            True,
        ),
        "cca_followup_days": (
            7,
            "operations",
            "A family waiting on Child Care Assistance this many days needs a follow-up",
            True,
        ),
        "calendar_two_way": (
            False,
            "system",
            "Read changes made on the Rayan Ops Google calendar back into the app",
            True,
        ),
        "google_calendar_id": ("", "system", "Id of the separate Rayan Ops Google calendar", False),
    }
)


DEFAULTS.update(
    {
        "solver_weights": (
            {
                "ratio_gap": 10000,
                "adult_gap": 10000,
                "lead_gap": 3000,
                "substitute_hour": 40,
                "full_time_hour": 8,
                "part_time_hour": 10,
                "off_home_room": 6,
                "part_time_target_deviation": 2,
            },
            "operations",
            "How the schedule solver trades things off: gaps in ratio, two-adult and lead cover are penalised heavily; then cost per paid half-hour by staff type, moving someone out of their home room, and distance from a part-timer's target hours",
            True,
        ),
    }
)


# Phase 6: classroom routine tasks
DEFAULTS.update(
    {
        "task_overdue_minutes": (
            30,
            "operations",
            "Minutes after a task's time before it counts as overdue",
            False,
        ),
        "task_summary_time": (
            "18:30",
            "operations",
            "Local time the daily classroom task summary is emailed (director and office)",
            False,
        ),
        "task_rotation_days": (
            28,
            "operations",
            "Look-back days used to share each task fairly between teachers",
            False,
        ),
        "task_eligible_titles": (
            ["lead_teacher", "assistant_teacher"],
            "operations",
            "Job titles that receive classroom tasks (the room's own teachers)",
            True,
        ),
    }
)

DEFAULTS.update(
    {
        "announcement_photos_max": (
            6,
            "operations",
            "Most photos on one announcement (everyone or one room)",
            False,
        ),
        "absence_max_days_ahead": (
            30,
            "operations",
            "How many days ahead a family may report an absence",
            False,
        ),
        "pickup_request_max_days_ahead": (
            14,
            "operations",
            "How many days ahead a family may ask for a one-time pickup person",
            False,
        ),
        "family_document_max_mb": (
            6,
            "operations",
            "Largest file a family may upload (immunization record, physical form), in MB",
            False,
        ),
        "mobile_access_minutes": (
            15,
            "system",
            "How long a store-app access token works before the app refreshes it, in minutes",
            False,
        ),
        "mobile_refresh_days": (
            60,
            "operations",
            "How many days a phone stays signed in without being used before it must sign in again",
            False,
        ),
        "mobile_max_devices": (
            5,
            "operations",
            "Most phones a parent may be signed in on at once; the oldest is signed out",
            False,
        ),
        "staff_push_enabled": (
            False,
            "operations",
            "Send app notifications to staff phones (needs push keys; held while test mode is on)",
            True,
        ),
        "staff_idle_lock_minutes": (
            10,
            "operations",
            "Minutes without use before the staff phone app signs the person out (0 turns it off)",
            True,
        ),
        "push_enabled": (
            False,
            "operations",
            "Send app notifications to families (needs push keys; held while test mode is on)",
            True,
        ),
        "push_expire_hours": (
            24,
            "operations",
            "Hours after which a notification that could not be sent is dropped",
            False,
        ),
        "message_reply_target_hours": (
            24,
            "operations",
            "Hours a family message may wait for a reply before it is marked late for the director",
            False,
        ),
        "announcement_visible_days": (
            30,
            "operations",
            "Days an announcement stays visible to families",
            False,
        ),
    }
)

DEFAULTS.update(
    {
        "payroll_employer_cost_pct": (
            7.65,
            "operations",
            "Employer payroll costs added on top of wages in finance reports, in percent (7.65 = Social Security and Medicare only; ask your accountant about unemployment tax and workers' compensation)",
            True,
        ),
        "incident_notify_minutes": (
            60,
            "operations",
            "Minutes after an incident within which the parent should be told. Later is flagged.",
            True,
        ),
        "cacfp_meals": (
            "breakfast,am_snack,lunch,pm_snack",
            "operations",
            "Meals and snacks served each day, in order (breakfast, am_snack, lunch, pm_snack, supper).",
            True,
        ),
        "cacfp_pattern": (
            "breakfast=milk+fruit_veg+grain;lunch=milk+fruit_veg+grain+protein;supper=milk+fruit_veg+grain+protein;snack=2of4",
            "operations",
            "Required meal components. 'snack=2of4' means any two of milk, fruit_veg, grain, protein. Check against your state CACFP rules before relying on it.",
            True,
        ),
        "parent_message_max_per_day": (
            20,
            "operations",
            "Most messages one parent may send in a day (stops runaway use).",
            False,
        ),
        "photo_max_per_child_day": (
            10,
            "operations",
            "Most photos a teacher may add for one child in one day.",
            False,
        ),
        "contract_expiry_days": (
            14,
            "operations",
            "Days a family has to sign an enrollment agreement before it expires.",
            True,
        ),
        "center_legal_name": (
            "Rayan Academy",
            "operations",
            "Legal name printed in enrollment agreements.",
            True,
        ),
        "payments_enabled": (
            False,
            "operations",
            "Switch on online payments and auto-pay for families. Keep off until Stripe is set up and tested.",
            True,
        ),
        "invoice_frequency": (
            "weekly",
            "operations",
            "The center's usual billing schedule: weekly (Monday to Sunday) or monthly. Each child can be set to either one on the Billing screen.",
            True,
        ),
        "invoice_due_offset_days": (
            0,
            "operations",
            "Days after the start of the period that an invoice is due (0 = due on the first day).",
            True,
        ),
        "autopay_charge_hour": (
            9,
            "operations",
            "Hour of day (center time, 0 to 23) when auto-pay charges are made.",
            True,
        ),
        "autopay_notice_days": (
            2,
            "operations",
            "Days between an invoice being issued and auto-pay charging it, so families get notice first.",
            True,
        ),
        "autopay_max_attempts": (
            3,
            "operations",
            "Times auto-pay will try one invoice (one try a day) before leaving it for the office.",
            True,
        ),
        "portal_invite_days": (
            7,
            "operations",
            "Days a parent portal set-password link stays valid. The link works once.",
            True,
        ),
        "parent_checkin_enabled": (
            True,
            "operations",
            "Parents may check their own child in and out from the portal.",
            True,
        ),
        "physical_valid_months": (
            12,
            "operations",
            "A child's physical exam is listed as overdue this many months after its date.",
            True,
        ),
        "primary_caregiver_room": (
            "Infant",
            "operations",
            "Children in this room should each have one primary caregiver.",
            True,
        ),
        "expense_categories": (
            [
                "Rent or mortgage",
                "Utilities",
                "Food and kitchen",
                "Classroom supplies",
                "Cleaning and maintenance",
                "Insurance",
                "Curriculum and training",
                "Software and phone",
                "Licensing and fees",
                "Salaries not on the time clock",
                "Other",
            ],
            "operations",
            "Categories offered when entering an expense or overhead",
            False,
        ),
    }
)
