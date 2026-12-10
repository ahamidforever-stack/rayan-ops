from fastapi import Depends, FastAPI, Request

from .config import get_config
from .deps import csrf_protect
from .routers import (
    admin,
    announcements,
    attendance,
    auth,
    billing,
    calendar,
    care,
    children,
    contracts,
    extras,
    families,
    family_desk,
    finance,
    health,
    incidents,
    insights,
    leads,
    messaging,
    mobile,
    parent,
    safety,
    scheduling,
    sms,
    staff,
    staff_app,
    tasks,
    timeclock,
    wellknown,
)

_config = get_config()
if _config.is_production and (problems := _config.production_problems()):
    raise RuntimeError("Refusing to start in production: " + "; ".join(problems))

app = FastAPI(
    title="Rayan Academy Operations Platform",
    version="0.1.0",
    docs_url=None if _config.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if _config.is_production else "/openapi.json",
)

CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    h = response.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "no-referrer"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    h["Content-Security-Policy"] = CSP
    if request.url.path.startswith(("/api/", "/calendar/", "/u/")):
        h["Cache-Control"] = "no-store"  # personal data must not sit in shared caches
    if _config.is_production:
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


app.include_router(auth.router, dependencies=[Depends(csrf_protect)])
app.include_router(admin.router, dependencies=[Depends(csrf_protect)])
app.include_router(messaging.router, dependencies=[Depends(csrf_protect)])
app.include_router(messaging.public)
app.include_router(leads.router, dependencies=[Depends(csrf_protect)])
app.include_router(staff.router, dependencies=[Depends(csrf_protect)])
app.include_router(children.router, dependencies=[Depends(csrf_protect)])
app.include_router(scheduling.router, dependencies=[Depends(csrf_protect)])
app.include_router(calendar.router, dependencies=[Depends(csrf_protect)])
app.include_router(calendar.public)
app.include_router(timeclock.router, dependencies=[Depends(csrf_protect)])
app.include_router(insights.router, dependencies=[Depends(csrf_protect)])
app.include_router(timeclock.kiosk)  # tablet: device token instead of a session
app.include_router(extras.router, dependencies=[Depends(csrf_protect)])
app.include_router(tasks.router, dependencies=[Depends(csrf_protect)])
app.include_router(finance.router, dependencies=[Depends(csrf_protect)])
app.include_router(families.router, dependencies=[Depends(csrf_protect)])
app.include_router(attendance.router, dependencies=[Depends(csrf_protect)])
app.include_router(health.router, dependencies=[Depends(csrf_protect)])
app.include_router(parent.router, dependencies=[Depends(csrf_protect)])
app.include_router(incidents.router, dependencies=[Depends(csrf_protect)])
app.include_router(care.router, dependencies=[Depends(csrf_protect)])
app.include_router(announcements.router, dependencies=[Depends(csrf_protect)])
app.include_router(wellknown.router)
app.include_router(staff_app.router, dependencies=[Depends(csrf_protect)])
app.include_router(mobile.router, dependencies=[Depends(csrf_protect)])
app.include_router(family_desk.parent, dependencies=[Depends(csrf_protect)])
app.include_router(family_desk.staff, dependencies=[Depends(csrf_protect)])
app.include_router(contracts.router, dependencies=[Depends(csrf_protect)])
app.include_router(billing.router, dependencies=[Depends(csrf_protect)])
app.include_router(billing.public)  # Stripe signs its own requests
app.include_router(safety.router, dependencies=[Depends(csrf_protect)])
app.include_router(sms.router, dependencies=[Depends(csrf_protect)])
app.include_router(sms.public)  # provider replies use their own secret
app.include_router(leads.public)  # webhook uses its own secret, not a session


@app.get("/healthz")
def healthz():
    return {"ok": True}
