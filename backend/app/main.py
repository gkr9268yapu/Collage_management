"""Starts the API. Run:  .\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --reload
Then open http://localhost:8000/docs to try every endpoint (only in development).

Production (MIT_ENVIRONMENT=production): /docs is off, and the server refuses to start with weak
secrets. Every answer carries safety headers (see add_security_headers)."""
import mimetypes

from fastapi import APIRouter, FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from app.core.config import BACKEND_DIR, get_settings
from app.portal import add_portal
from app.routers import (absent, access, admin, announcements, applicants, assignments, attendance, auth, changes, college, employees, grades, history, leave, me, new_students, notices, offerings, privacy,
                         photos, records, reports, requests, resources, salary, search, staff_times, students, timetable, web_auth)

settings = get_settings()
if settings.is_production and settings.problems():
    raise RuntimeError("Unsafe settings for production: " + "; ".join(settings.problems()))

app = FastAPI(
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
    title="MIT College API",
    version="0.9.0",
    description="Login, roles, admin management, attendance, assignments, grades, student details and announcements. "
    "Click **Authorize** and paste an access_token from /auth/login.",
)

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Safety headers on every answer:
    - nosniff: a browser must use the file type we send (an uploaded file can't pretend to be a web page)
    - DENY: the API can't be shown inside another website
    - no-store: private data (marks, chats) is not kept in caches on the way"""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


api = APIRouter(prefix="/api/v1")
api.include_router(auth.router)
api.include_router(web_auth.router)
api.include_router(college.router)
api.include_router(me.router)
api.include_router(offerings.router)
api.include_router(attendance.router)
api.include_router(assignments.router)
api.include_router(grades.router)
api.include_router(history.router)
api.include_router(students.router)
api.include_router(announcements.router)
api.include_router(notices.router)
api.include_router(resources.router)
api.include_router(requests.router)
api.include_router(absent.router)
api.include_router(applicants.router)
api.include_router(new_students.router)
api.include_router(timetable.router)
api.include_router(reports.router)
api.include_router(records.router)
api.include_router(search.router)
api.include_router(photos.router)
api.include_router(access.router)
api.include_router(employees.router)
api.include_router(leave.router)
api.include_router(staff_times.router)
api.include_router(salary.router)
api.include_router(changes.router)
api.include_router(admin.router)
app.include_router(api)
app.include_router(privacy.router)  # /privacy, outside /api/v1: a normal web page
add_portal(app)  # /portal/: the college's website for students, teachers and admins

class WebApp(StaticFiles):
    """The app's own files hold nothing private: the browser keeps them and only asks "still the same?"."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"  # keep, but check first: a new build shows at once
        return response


# The web TEST version of the app (test_web.ps1): http://<this PC>:8000/app/ for phones and browsers on
# your Wi-Fi. Only while developing and only after it was built; never in production.
WEB_TEST = BACKEND_DIR.parent / "mobile" / "build" / "web"
if not settings.is_production and (WEB_TEST / "index.html").exists():
    # Windows can map .js to the wrong type; with "nosniff" the browser would then refuse it
    for kind, ending in (("text/javascript", ".js"), ("text/javascript", ".mjs"), ("application/wasm", ".wasm")):
        mimetypes.add_type(kind, ending)
    app.mount("/app", GZipMiddleware(WebApp(directory=WEB_TEST, html=True), compresslevel=5), name="web-test")


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}
