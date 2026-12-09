"""Starter wording for Phase 1 emails. Every template starts unapproved: the director
must read and approve each one (and each language) before it can be sent."""

SIGN = {
    "en": "Warm regards,\n{{director_name}}",
    "es": "Saludos cordiales,\n{{director_name}}",
    "ar": "مع خالص التحية،\n{{director_name}}",
}
HI = {"en": "Hello {{parent_name}},", "es": "Hola {{parent_name}},", "ar": "مرحبًا {{parent_name}}،"}


def _t(subjects: dict, bodies: dict) -> dict:
    return {
        lang: (subjects[lang], f"{HI[lang]}\n\n{bodies[lang]}\n\n{SIGN[lang]}")
        for lang in ("en", "es", "ar")
    }


FAMILY = {
    "tour_confirmation": _t(
        {
            "en": "Your tour at Rayan Academy",
            "es": "Su visita a Rayan Academy",
            "ar": "زيارتكم لأكاديمية ريان",
        },
        {
            "en": "Your tour is booked for {{tour_date}}. We look forward to meeting you and {{child_name}}. If you need to change the time, just reply to this email.",
            "es": "Su visita está programada para {{tour_date}}. Esperamos conocerlos a usted y a {{child_name}}. Si necesita cambiar la hora, responda a este correo.",
            "ar": "تم تحديد موعد زيارتكم يوم {{tour_date}}. نتطلع للقائكم أنتم وطفلكم {{child_name}}. إذا أردتم تغيير الموعد يرجى الرد على هذه الرسالة.",
        },
    ),
    "tour_reminder": _t(
        {
            "en": "Reminder: your tour is tomorrow",
            "es": "Recordatorio: su visita es mañana",
            "ar": "تذكير: زيارتكم غدًا",
        },
        {
            "en": "This is a friendly reminder of your tour on {{tour_date}}. Reply if you need to reschedule.",
            "es": "Le recordamos amablemente su visita el {{tour_date}}. Responda si necesita reprogramarla.",
            "ar": "نذكّركم بموعد زيارتكم يوم {{tour_date}}. يرجى الرد إذا احتجتم لتغيير الموعد.",
        },
    ),
    "tour_no_show": _t(
        {
            "en": "We missed you at your tour",
            "es": "Lo extrañamos en su visita",
            "ar": "افتقدناكم في موعد الزيارة",
        },
        {
            "en": "We missed you yesterday. We understand things come up, and we would be glad to find another time for you and {{child_name}} to visit. Just reply with a day that works.",
            "es": "Lo extrañamos ayer. Entendemos que pueden surgir imprevistos y con gusto buscaremos otra hora para que usted y {{child_name}} nos visiten. Responda con un día que le convenga.",
            "ar": "افتقدناكم بالأمس. نتفهم أن الظروف قد تطرأ ويسعدنا تحديد موعد آخر لزيارتكم أنتم وطفلكم {{child_name}}. يكفي أن تردوا بيوم يناسبكم.",
        },
    ),
    "toured_followup_1": _t(
        {
            "en": "Thank you for visiting Rayan Academy",
            "es": "Gracias por visitar Rayan Academy",
            "ar": "شكرًا لزيارتكم أكاديمية ريان",
        },
        {
            "en": "Thank you for visiting us. Here are our current rates:\n\n{{rate_sheet}}\n\nPlease reply with any questions about {{child_name}} joining us.",
            "es": "Gracias por visitarnos. Estas son nuestras tarifas actuales:\n\n{{rate_sheet}}\n\nResponda con cualquier pregunta sobre la incorporación de {{child_name}}.",
            "ar": "شكرًا لزيارتكم. هذه أسعارنا الحالية:\n\n{{rate_sheet}}\n\nيرجى الرد بأي أسئلة حول انضمام {{child_name}}.",
        },
    ),
    "toured_followup_2": _t(
        {
            "en": "Still thinking about Rayan Academy?",
            "es": "¿Sigue pensando en Rayan Academy?",
            "ar": "هل ما زلتم تفكرون في أكاديمية ريان؟",
        },
        {
            "en": "We wanted to check in after your visit. Is there anything we can answer to help you decide about {{child_name}}?",
            "es": "Queríamos saber cómo está después de su visita. ¿Podemos responder algo para ayudarle a decidir sobre {{child_name}}?",
            "ar": "أردنا الاطمئنان عليكم بعد الزيارة. هل هناك ما نستطيع الإجابة عنه لمساعدتكم في قراركم بشأن {{child_name}}؟",
        },
    ),
    "interested_next_steps": _t(
        {
            "en": "Next steps to enroll",
            "es": "Próximos pasos para inscribirse",
            "ar": "خطوات التسجيل التالية",
        },
        {
            "en": "We are glad you would like {{child_name}} to join us. To enroll we need: a vaccination record, enrollment form, physical form, permission form, allergy form and a signed parent handbook acknowledgment. Your desired start date is {{start_date}}.",
            "es": "Nos alegra que quiera que {{child_name}} se una a nosotros. Para inscribirse necesitamos: registro de vacunas, formulario de inscripción, examen físico, formulario de permisos, formulario de alergias y el acuse del manual para padres. Fecha de inicio deseada: {{start_date}}.",
            "ar": "يسعدنا رغبتكم في انضمام {{child_name}}. للتسجيل نحتاج: سجل التطعيمات، استمارة التسجيل، نموذج الفحص الطبي، نموذج الإذن، نموذج الحساسية، والإقرار باستلام دليل أولياء الأمور. موعد البدء المطلوب: {{start_date}}.",
        },
    ),
    "paperwork_missing": _t(
        {
            "en": "Paperwork still needed for {{child_name}}",
            "es": "Documentos pendientes para {{child_name}}",
            "ar": "أوراق مطلوبة لـ {{child_name}}",
        },
        {
            "en": "To finish enrolling {{child_name}} we still need:\n\n{{missing_paperwork}}\n\nReply if you need another copy of any form.",
            "es": "Para terminar la inscripción de {{child_name}} aún necesitamos:\n\n{{missing_paperwork}}\n\nResponda si necesita otra copia de algún formulario.",
            "ar": "لإكمال تسجيل {{child_name}} ما زلنا بحاجة إلى:\n\n{{missing_paperwork}}\n\nيرجى الرد إذا احتجتم نسخة أخرى من أي نموذج.",
        },
    ),
    "cca_waiting": _t(
        {
            "en": "Checking in on your Child Care Assistance",
            "es": "Sobre su asistencia para cuidado infantil",
            "ar": "متابعة بشأن مساعدة رعاية الطفل",
        },
        {
            "en": "Your paperwork is complete. We are waiting for Child Care Assistance approval for {{child_name}}. If you have received any notice from CCA, please send it to us.",
            "es": "Sus documentos están completos. Esperamos la aprobación de asistencia para cuidado infantil de {{child_name}}. Si recibió algún aviso, envíenoslo.",
            "ar": "أوراقكم مكتملة. ننتظر موافقة مساعدة رعاية الطفل لـ {{child_name}}. إذا وصلكم أي إشعار يرجى إرساله لنا.",
        },
    ),
    "welcome_active": _t(
        {
            "en": "Welcome to Rayan Academy",
            "es": "Bienvenidos a Rayan Academy",
            "ar": "أهلًا بكم في أكاديمية ريان",
        },
        {
            "en": "Welcome! {{child_name}} is enrolled and we are excited to start on {{start_date}}.",
            "es": "¡Bienvenidos! {{child_name}} está inscrito/a y esperamos comenzar el {{start_date}}.",
            "ar": "أهلًا بكم! تم تسجيل {{child_name}} ونتطلع للبدء في {{start_date}}.",
        },
    ),
    "waitlist_confirmation": _t(
        {
            "en": "You are on our waitlist",
            "es": "Está en nuestra lista de espera",
            "ar": "أنتم في قائمة الانتظار",
        },
        {
            "en": "{{child_name}} is on our waitlist. We will contact you as soon as a spot opens.",
            "es": "{{child_name}} está en nuestra lista de espera. Le contactaremos en cuanto haya un lugar.",
            "ar": "تمت إضافة {{child_name}} إلى قائمة الانتظار. سنتواصل معكم فور توفر مكان.",
        },
    ),
    "waitlist_checkin": _t(
        {
            "en": "Still interested in a spot?",
            "es": "¿Sigue interesado en un lugar?",
            "ar": "هل ما زلتم مهتمين بمكان؟",
        },
        {
            "en": "{{child_name}} is still on our waitlist. Please reply to let us know you are still interested.",
            "es": "{{child_name}} sigue en nuestra lista de espera. Responda para confirmar que sigue interesado.",
            "ar": "ما زال {{child_name}} في قائمة الانتظار. يرجى الرد لتأكيد اهتمامكم.",
        },
    ),
    "waitlist_spot_offer": _t(
        {
            "en": "A spot is available for {{child_name}}",
            "es": "Hay un lugar para {{child_name}}",
            "ar": "يتوفر مكان لـ {{child_name}}",
        },
        {
            "en": "Good news: a spot has opened for {{child_name}}. Please reply soon so we can hold it for you.",
            "es": "Buenas noticias: hay un lugar para {{child_name}}. Responda pronto para reservarlo.",
            "ar": "خبر سار: توفر مكان لـ {{child_name}}. يرجى الرد قريبًا لنحجزه لكم.",
        },
    ),
    "parent_daily_update": _t(
        {
            "en": "{{child_name}}'s day is ready to read",
            "es": "El día de {{child_name}} está listo para leer",
            "ar": "ملخص يوم {{child_name}} جاهز للقراءة",
        },
        {
            "en": "A new update about {{child_name}}'s day is waiting for you in the family portal. Please sign in to read it.",
            "es": "Hay una nueva actualización sobre el día de {{child_name}} en el portal familiar. Inicie sesión para leerla.",
            "ar": "هناك تحديث جديد عن يوم {{child_name}} في بوابة العائلة. يرجى تسجيل الدخول لقراءته.",
        },
    ),
    "parent_new_message": _t(
        {
            "en": "New message about {{child_name}}",
            "es": "Nuevo mensaje sobre {{child_name}}",
            "ar": "رسالة جديدة بخصوص {{child_name}}",
        },
        {
            "en": "Your child's teachers sent you a message about {{child_name}}. Please sign in to the family portal to read and reply.",
            "es": "Los maestros le enviaron un mensaje sobre {{child_name}}. Inicie sesión en el portal familiar para leerlo y responder.",
            "ar": "أرسل المعلمون رسالة بخصوص {{child_name}}. يرجى تسجيل الدخول إلى بوابة العائلة للقراءة والرد.",
        },
    ),
    "parent_incident_notice": _t(
        {
            "en": "An incident report for {{child_name}}",
            "es": "Un informe de incidente de {{child_name}}",
            "ar": "تقرير حادث يخص {{child_name}}",
        },
        {
            "en": "We wrote an incident report about {{child_name}}. Please sign in to the family portal to read it and confirm you have seen it. Call us if you have questions.",
            "es": "Escribimos un informe de incidente sobre {{child_name}}. Inicie sesión en el portal familiar para leerlo y confirmar que lo vio. Llámenos si tiene preguntas.",
            "ar": "كتبنا تقرير حادث يخص {{child_name}}. يرجى تسجيل الدخول إلى بوابة العائلة لقراءته وتأكيد الاطلاع. اتصلوا بنا إن كانت لديكم أسئلة.",
        },
    ),
    "parent_contract_ready": _t(
        {
            "en": "An enrollment agreement for {{child_name}} is ready to sign",
            "es": "El contrato de inscripción de {{child_name}} está listo para firmar",
            "ar": "عقد التسجيل الخاص بـ {{child_name}} جاهز للتوقيع",
        },
        {
            "en": "The enrollment agreement for {{child_name}} is ready in the family portal. Please sign in, read it, and sign it there. Call us if you have questions before signing.",
            "es": "El contrato de inscripción de {{child_name}} está listo en el portal familiar. Inicie sesión, léalo y fírmelo allí. Llámenos si tiene preguntas antes de firmar.",
            "ar": "عقد التسجيل الخاص بـ {{child_name}} جاهز في بوابة العائلة. يرجى تسجيل الدخول وقراءته وتوقيعه هناك. اتصلوا بنا إن كانت لديكم أسئلة قبل التوقيع.",
        },
    ),
    "parent_invoice_ready": _t(
        {
            "en": "A new invoice for {{child_name}} is ready",
            "es": "Hay una nueva factura para {{child_name}}",
            "ar": "فاتورة جديدة لـ {{child_name}} جاهزة",
        },
        {
            "en": "A new tuition invoice for {{child_name}} is ready in the family portal. Please sign in to see the amount and due date. If you use auto-pay, your saved payment method will be charged on the due date.",
            "es": "Hay una nueva factura de matrícula para {{child_name}} en el portal familiar. Inicie sesión para ver el monto y la fecha de vencimiento. Si usa el pago automático, se cobrará su método de pago guardado en la fecha de vencimiento.",
            "ar": "فاتورة رسوم جديدة لـ {{child_name}} جاهزة في بوابة العائلة. يرجى تسجيل الدخول لمعرفة المبلغ وتاريخ الاستحقاق. إذا كنتم تستخدمون الدفع التلقائي فسيتم خصم المبلغ من وسيلة الدفع المحفوظة في تاريخ الاستحقاق.",
        },
    ),
    "parent_payment_received": _t(
        {
            "en": "We received your payment for {{child_name}}",
            "es": "Recibimos su pago por {{child_name}}",
            "ar": "استلمنا دفعتكم عن {{child_name}}",
        },
        {
            "en": "Thank you. We received your payment for {{child_name}}. You can see the receipt in the family portal.",
            "es": "Gracias. Recibimos su pago por {{child_name}}. Puede ver el recibo en el portal familiar.",
            "ar": "شكرًا لكم. استلمنا دفعتكم عن {{child_name}}. يمكنكم رؤية الإيصال في بوابة العائلة.",
        },
    ),
    "parent_payment_failed": _t(
        {
            "en": "Your payment for {{child_name}} did not go through",
            "es": "Su pago por {{child_name}} no se procesó",
            "ar": "لم تتم دفعتكم عن {{child_name}}",
        },
        {
            "en": "We could not collect the payment for {{child_name}}. Please sign in to the family portal to pay or to update your payment method, or call the front desk.",
            "es": "No pudimos cobrar el pago de {{child_name}}. Inicie sesión en el portal familiar para pagar o actualizar su método de pago, o llame a la recepción.",
            "ar": "لم نتمكن من تحصيل الدفعة الخاصة بـ {{child_name}}. يرجى تسجيل الدخول إلى بوابة العائلة للدفع أو لتحديث وسيلة الدفع، أو الاتصال بمكتب الاستقبال.",
        },
    ),
}

STAFF = {
    "paperwork_overdue_alert": (
        "Paperwork pending {{days_waiting}} days: {{parent_name}}",
        "{{parent_name}} ({{child_name}}) has had paperwork pending for {{days_waiting}} days. A task was added to the lead.",
    ),
    "rate_sheet_expiring": (
        "Rates '{{rate_sheet_name}}' end {{end_date}}",
        "The rate sheet '{{rate_sheet_name}}' ends on {{end_date}}. Please add the next one under Rate sheets.",
    ),
    "weekly_digest": ("Weekly leads digest", "Good morning {{director_name}},\n\n{{digest}}"),
}

STAFF.update(
    {
        "training_expiring": (
            "{{training_name}} expires in {{days_left}} days",
            "Hello {{staff_name}},\n\nYour {{training_name}} expires on {{expires_on}} ({{days_left}} days from now). Please renew it and give the new certificate to the office so your record stays current.\n\nThank you,\n{{director_name}}",
        ),
        "training_expiring_director": (
            "{{staff_name}}: {{training_name}} expires in {{days_left}} days",
            "{{staff_name}}'s {{training_name}} expires on {{expires_on}} ({{days_left}} days from now).",
        ),
        "training_overdue_staff": (
            "Training items that need your attention",
            "Hello {{staff_name}},\n\nThese items are expired or not yet on file:\n\n{{items}}\n\nPlease take care of them as soon as you can and give any certificate to the office.\n\nThank you,\n{{director_name}}",
        ),
        "training_overdue_director": (
            "Staff training items that need attention",
            "Good morning {{director_name}},\n\nThese items are expired or not on file today:\n\n{{items}}",
        ),
        "change_request_submitted": (
            "New request from {{staff_name}}",
            "{{staff_name}} asked for: {{request_summary}}.\n\nPlease review it under Requests in the app.",
        ),
        "change_request_decision": (
            "Your request was {{decision}}",
            "Hello {{staff_name}},\n\nYour request ({{request_summary}}) was {{decision}}.\n\n{{decision_note}}\n\n{{director_name}}",
        ),
    }
)

# Starting training and record types. Required-per-role and renewal periods are NOT confirmed:
# the director edits them in the app and confirms them against Iowa HHS rules.
TEACHING = ["lead_teacher", "assistant_teacher", "floater", "substitute"]
EVERYONE = [*TEACHING, "director", "office_assistant", "cook"]
CARE = [*TEACHING, "director"]
TRAINING_TYPES = [
    # name, kind, renewal_months, due_days_after_start, counts_hours, safety_critical, roles
    ("Pediatric CPR", "training", 24, None, False, True, CARE),
    ("AED", "training", 24, None, False, False, CARE),
    ("Pediatric first aid", "training", 24, None, False, True, CARE),
    ("Child abuse and mandated reporter", "training", 36, None, False, False, EVERYONE),
    ("Safety training", "training", None, None, False, False, EVERYONE),
    ("Safe sleep and infant care", "training", None, None, False, False, TEACHING),
    ("Medication administration", "training", None, None, False, False, CARE),
    ("Orientation", "training", None, 30, False, False, EVERYONE),
    ("Annual professional development hours", "training", None, None, True, False, CARE),
    ("Background check", "record", None, None, False, False, EVERYONE),
    ("Child abuse registry check", "record", None, None, False, False, EVERYONE),
    ("Health screening", "record", None, None, False, False, EVERYONE),
    ("TB test", "record", None, None, False, False, EVERYONE),
    ("License", "record", None, None, False, False, ["director"]),
]  # fmt: skip


STAFF.update(
    {
        "schedule_published": (
            "Your schedule for {{week_label}}",
            "Hello {{staff_name}},\n\nYour schedule for the week of {{week_label}}:\n\n{{shift_list}}\n\nA calendar file is attached. Please open the app and confirm your shifts.\n\n{{director_name}}",
        ),
        "swap_request": (
            "{{requester_name}} asks you to take a shift",
            "Hello {{staff_name}},\n\n{{requester_name}} would like you to take this shift: {{shift_description}}.\n\nPlease accept or decline under My schedule in the app. If you accept, the director or office assistant still has to approve it.",
        ),
        "swap_needs_approval": (
            "Shift swap needs your approval",
            "{{requester_name}} and {{colleague_name}} agreed to swap: {{shift_description}}.\n\nPlease approve or deny it under Schedule in the app.",
        ),
        "swap_decision": (
            "Your shift swap was {{decision}}",
            "Hello {{staff_name}},\n\nThe swap for {{shift_description}} was {{decision}}.\n\n{{decision_note}}\n\n{{director_name}}",
        ),
    }
)

STAFF.update(
    {
        "staffing_shortfall_urgent": (
            "Urgent: not enough teachers from {{start_date}}",
            "Hello {{director_name}},\n\nThe staffing forecast shows we will be short of teachers:\n\n{{items}}\n\nHiring takes about three weeks, so please start now. Open Forecast in the app to see the weeks and rooms affected.",
        ),
    }
)

STAFF.update(
    {
        "daily_task_summary": (
            "Classroom tasks for {{summary_date}}",
            "Hello {{director_name}},\n\nHere is how today's classroom tasks went:\n\n{{items}}\n\nOpen Room tasks in the app to see who did what and when.",
        ),
    }
)
