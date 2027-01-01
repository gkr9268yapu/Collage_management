"""Serves the college portal (the website in portal/, built with `npm run build`) at /portal/.

The same build works for every college: the page asks /portal/brand.json for the college's name, colour,
logo and campus photo, which come from colleges/<code>/college.json (MIT_COLLEGE_DIR).
"""
import mimetypes
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.staticfiles import StaticFiles

from app.core.college import CollegeInfo, ConfigError, PortalInfo, load_config
from app.core.config import BACKEND_DIR, get_settings

PORTAL_DIR = BACKEND_DIR.parent / "portal" / "dist"

# Only our own files may run or load; blob: is for photos and PDFs the page fetched with the login.
POLICY = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; "
          "font-src 'self' data:; connect-src 'self'; frame-src blob:; object-src 'none'; base-uri 'none'; "
          "form-action 'self'; frame-ancestors 'none'")


@lru_cache
def _college(folder: Path) -> tuple[CollegeInfo, PortalInfo]:
    """A missing or broken file must not stop the API: the portal then shows neutral branding."""
    try:
        config, _ = load_config(folder / "college.json")
        return config.college, config.portal
    except ConfigError:
        return CollegeInfo(name="College portal", short_name="College", app_id="np.edu.college.app"), PortalInfo()


def _files() -> dict[str, str | None]:
    college, portal = _college(get_settings().college_dir)
    return {"logo": college.header_logo or college.logo, "logo-light": portal.logo_light, "photo": portal.photo}


def logo_file() -> Path | None:
    """For a PDF on white paper: the full logo, when the college has one in a format that a PDF can show."""
    name = _college(get_settings().college_dir)[0].logo
    file = get_settings().college_dir / name if name else None
    return file if file and file.suffix.lower() in (".png", ".jpg", ".jpeg") and file.is_file() else None


def brand() -> dict:
    """Public: what the login page needs before anyone logs in."""
    college, portal = _college(get_settings().college_dir)
    return {
        "name": college.name, "short_name": college.short_name, "color": college.color,
        "full_name": portal.full_name or college.name, "motto": portal.motto, "tagline": portal.tagline,
        **{name.replace("-", "_"): f"/portal/brand/{name}" if file else None for name, file in _files().items()},
    }


def brand_file(name: str) -> FileResponse:
    """Only the three pictures named in college.json, never another file of the folder."""
    file = _files().get(name)
    if file is None:
        raise HTTPException(404, "Not found")
    return FileResponse(get_settings().college_dir / file, headers={"Cache-Control": "public, max-age=3600"})


class PortalFiles(StaticFiles):
    """Every address without a file (like /portal/students) is the page itself, which shows the right screen."""

    async def get_response(self, path: str, scope):
        in_assets = path.replace("\\", "/").startswith("assets/")
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code != 404 or in_assets:
                raise
            response = await super().get_response("index.html", scope)
        # files in assets/ get a new name after every change, so they can be kept; the page is checked each time
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if in_assets else "no-cache"
        response.headers["Content-Security-Policy"] = POLICY
        return response


def add_portal(app: FastAPI, folder: Path = PORTAL_DIR) -> None:
    app.add_api_route("/portal/brand.json", brand, include_in_schema=False)
    app.add_api_route("/portal/brand/{name}", brand_file, include_in_schema=False)
    if not (folder / "index.html").exists():
        return  # not built
    for kind, ending in (("text/javascript", ".js"), ("font/woff2", ".woff2")):
        mimetypes.add_type(kind, ending)  # Windows can map .js to the wrong type
    app.mount("/portal", GZipMiddleware(PortalFiles(directory=folder, html=True), compresslevel=6), name="portal")
    app.add_api_route("/", lambda: RedirectResponse("/portal/"), include_in_schema=False)
