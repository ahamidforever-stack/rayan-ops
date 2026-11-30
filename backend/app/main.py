from fastapi import Depends, FastAPI

from .deps import csrf_protect
from .routers import (
    admin,
    auth,
    calendar,
    children,
    insights,
    leads,
    messaging,
    scheduling,
    staff,
    timeclock,
)

app = FastAPI(title="Rayan Academy Operations Platform", version="0.1.0")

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
app.include_router(leads.public)  # webhook uses its own secret, not a session


@app.get("/healthz")
def healthz():
    return {"ok": True}
