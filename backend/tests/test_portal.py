"""The browser portal: login kept in a cookie, branding per college, and the page itself."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import portal
from app.core.config import get_settings
from tests.conftest import PASSWORD

WEB = "/api/v1/auth/web"


def web_login(client, login_id="S001", password=PASSWORD):
    return client.post(f"{WEB}/login", json={"login_id": login_id, "password": password})


# ---------- login ----------
def test_login_keeps_the_long_token_in_a_safe_cookie(client, world):
    r = web_login(client)
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "student" and "refresh_token" not in r.text
    cookie = r.headers["set-cookie"].lower()
    for part in ("portal_session=", "httponly", "samesite=strict", f"path={WEB}", "max-age=25"):  # 30 days
        assert part in cookie
    assert "secure" not in cookie  # http on this PC; https in production, see below


def test_cookie_is_https_only_in_production(client, world, monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    assert "secure" in web_login(client).headers["set-cookie"].lower()


def test_wrong_password_sets_no_cookie(client, world):
    r = web_login(client, password="wrong-password")
    assert r.status_code == 401 and "set-cookie" not in r.headers


def test_refresh_works_in_two_tabs_until_logout(client, world):
    web_login(client)
    stolen = client.cookies.get("portal_session")
    for _ in range(2):  # both tabs use the same cookie
        r = client.post(f"{WEB}/refresh")
        assert r.status_code == 200
    me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["login_id"] == "S001"

    assert client.post(f"{WEB}/logout").status_code == 204
    assert client.post(f"{WEB}/refresh").status_code == 401
    client.cookies.set("portal_session", stolen, path=WEB)  # a copy of the cookie is dead too
    assert client.post(f"{WEB}/refresh").status_code == 401


def test_refresh_without_or_with_a_made_up_cookie(client, world):
    assert client.post(f"{WEB}/refresh").status_code == 401
    client.cookies.set("portal_session", "made-up", path=WEB)
    assert client.post(f"{WEB}/refresh").status_code == 401
    assert client.post(f"{WEB}/logout").status_code == 204


def test_deactivated_and_reset_accounts_are_logged_out(client, world, admin_headers):
    web_login(client)
    client.patch(f"/api/v1/admin/users/{world.student1.id}/active", headers=admin_headers, json={"is_active": False})
    assert client.post(f"{WEB}/refresh").status_code == 401
    client.patch(f"/api/v1/admin/users/{world.student1.id}/active", headers=admin_headers, json={"is_active": True})
    web_login(client)
    client.post(f"/api/v1/admin/users/{world.student1.id}/reset-password", headers=admin_headers)
    assert client.post(f"{WEB}/refresh").status_code == 401


def test_password_change_keeps_this_browser_and_ends_the_others(client, world):
    web_login(client)
    other = client.cookies.get("portal_session")
    token = client.post(f"{WEB}/refresh").json()["access_token"]
    r = client.put(f"{WEB}/password", headers={"Authorization": f"Bearer {token}"},
                   json={"current_password": PASSWORD, "new_password": "a-new-password-1"})
    assert r.status_code == 200 and r.json()["user"]["must_change_password"] is False
    assert client.post(f"{WEB}/refresh").status_code == 200
    client.cookies.clear()
    client.cookies.set("portal_session", other, path=WEB)
    assert client.post(f"{WEB}/refresh").status_code == 401


# ---------- branding ----------
def test_brand_of_mit(client):
    b = client.get("/portal/brand.json").json()
    assert b["short_name"] == "MIT" and b["full_name"] == "Model Institute of Technology"
    for key in ("logo", "logo_light", "photo"):
        r = client.get(b[key])
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/")


@pytest.mark.parametrize("name", ["college.json", "google-services.json", "..%2Fcollege.json", "nothing"])
def test_other_files_of_the_college_folder_are_never_served(client, name):
    r = client.get(f"/portal/brand/{name}")
    assert "app_id" not in r.text and "api_key" not in r.text
    assert r.status_code == 404 or "text/html" in r.headers["content-type"]  # the page itself


def test_another_college_and_a_missing_file(client, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "college_dir", tmp_path / "none")
    assert client.get("/portal/brand.json").json()["name"] == "College portal"
    folder = tmp_path / "evc"
    folder.mkdir()
    (folder / "college.json").write_text(json.dumps({"college": {
        "name": "Everest Valley College", "short_name": "EVC", "app_id": "np.edu.evc.app", "color": "#7A1F2B"}}))
    monkeypatch.setattr(get_settings(), "college_dir", folder)
    b = client.get("/portal/brand.json").json()
    assert (b["full_name"], b["color"], b["logo"], b["photo"]) == ("Everest Valley College", "#7A1F2B", None, None)
    assert client.get("/portal/brand/photo").status_code == 404


# ---------- the page ----------
def test_pages_assets_and_safety_rules(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<p>portal</p>")
    (tmp_path / "assets" / "app-1a2b.js").write_text("1")
    app = FastAPI()
    portal.add_portal(app, tmp_path)
    web = TestClient(app)
    for path in ("/", "/portal/", "/portal/students", "/portal/classes/3/attendance"):
        r = web.get(path)
        assert r.status_code == 200 and "portal" in r.text, path
        assert r.headers["cache-control"] == "no-cache"
        assert "script-src 'self';" in r.headers["content-security-policy"]
    script = web.get("/portal/assets/app-1a2b.js")
    assert "javascript" in script.headers["content-type"] and "immutable" in script.headers["cache-control"]
    assert web.get("/portal/assets/old-file.js").status_code == 404


def test_people_lists_say_how_many_there_are(client, world, admin_headers):
    r = client.get("/api/v1/admin/students", headers=admin_headers, params={"limit": 1})
    everyone = client.get("/api/v1/admin/students", headers=admin_headers)
    assert len(r.json()) == 1 and int(r.headers["X-Total-Count"]) == len(everyone.json()) > 1
    r = client.get("/api/v1/admin/teachers", headers=admin_headers, params={"search": "T001"})
    assert r.headers["X-Total-Count"] == "1"


def test_the_websites_types_match_the_server():
    """If this fails: .\\.venv\\Scripts\\python.exe -m scripts.portal_types"""
    from scripts.portal_types import OUT, text

    assert OUT.read_text(encoding="utf-8").replace("\r\n", "\n") == text()
