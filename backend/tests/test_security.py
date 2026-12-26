"""Stage 8a security fixes: login lock, safety headers, production settings, real file content,
safe CSV cells."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from starlette.middleware.gzip import GZipMiddleware

from app.main import WebApp
from app.core.config import Settings
from app.core.csv_safe import safe_cell
from app.core.database import utcnow
from app.services.assignments import content_matches
from tests.conftest import PASSWORD, auth

API = "/api/v1"


def try_login(client, login_id, password):
    return client.post(f"{API}/auth/login", json={"login_id": login_id, "password": password})


def test_too_many_wrong_passwords_lock_the_login(client, db, world, admin_headers):
    for _ in range(9):
        assert try_login(client, "S001", "wrong-password").status_code == 401
    r = try_login(client, "S001", "wrong-password")  # the 10th
    assert r.status_code == 429 and "locked" in r.json()["detail"] and "15 minutes" in r.json()["detail"]
    # even the right password is refused while locked
    r = try_login(client, "S001", PASSWORD)
    assert r.status_code == 429
    # other users are not affected
    assert try_login(client, "S002", PASSWORD).status_code == 200

    # after the lock time it works again
    db.refresh(world.student1)
    world.student1.locked_until = utcnow() - timedelta(seconds=1)
    db.commit()
    assert try_login(client, "S001", PASSWORD).status_code == 200
    db.refresh(world.student1)
    assert (world.student1.failed_logins, world.student1.locked_until) == (0, None)


def test_a_good_login_resets_the_count_and_the_admin_can_unlock(client, db, world, admin_headers):
    for _ in range(9):
        try_login(client, "S001", "wrong-password")
    assert try_login(client, "S001", PASSWORD).status_code == 200  # 9 wrong, then right: fine
    db.refresh(world.student1)
    assert world.student1.failed_logins == 0

    for _ in range(10):
        try_login(client, "S001", "wrong-password")
    assert try_login(client, "S001", PASSWORD).status_code == 429
    temp = client.post(f"{API}/admin/users/{world.student1.id}/reset-password", headers=admin_headers).json()
    assert try_login(client, "S001", temp["temporary_password"]).status_code == 200  # reset = unlocked


def test_unknown_ids_get_the_same_answer(client, world):
    r = try_login(client, "nobody", "wrong-password")
    assert (r.status_code, r.json()["detail"]) == (401, "Wrong login ID or password")


def test_safety_headers(client, world):
    r = client.get(f"{API}/me", headers=auth(client, "S001", "student"))
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Cache-Control"] == "no-store"
    assert client.get("/health").headers["X-Content-Type-Options"] == "nosniff"


def test_browser_keeps_the_web_app_but_checks_for_a_new_build(tmp_path):
    (tmp_path / "main.js").write_text("a" * 5000)
    web = TestClient(GZipMiddleware(WebApp(directory=tmp_path, html=True)))
    r = web.get("/main.js")
    assert (r.headers["Cache-Control"], r.headers["Content-Encoding"]) == ("no-cache", "gzip")
    again = web.get("/main.js", headers={"If-None-Match": r.headers["ETag"]})
    assert (again.status_code, again.content) == (304, b"")  # nothing is sent twice
    (tmp_path / "main.js").write_text("b" * 6000)
    assert web.get("/main.js", headers={"If-None-Match": r.headers["ETag"]}).text == "b" * 6000


def test_production_settings_are_checked():
    good = Settings(db_user="u", db_password="a-strong-db-password", jwt_secret="x" * 40, environment="production",
                    mail_host="smtp.example.com", mail_from="college@example.com")
    assert good.is_production and good.problems() == []
    weak = Settings(db_user="u", db_password="change-me", jwt_secret="change-me", environment="prod",
                    mail_host="", mail_from="")
    assert len(weak.problems()) == 4
    assert not Settings(db_user="u", db_password="p", jwt_secret="s").is_production  # development by default


@pytest.mark.parametrize(("ext", "data", "ok"), [
    (".pdf", b"%PDF-1.7 ...", True),
    (".pdf", b"MZ\x90\x00 a program", False),
    (".docx", b"PK\x03\x04....", True),
    (".doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1...", True),
    (".jpg", b"\xff\xd8\xff\xe0JFIF", True),
    (".jpg", b"<html><script>", False),
    (".png", b"\x89PNG\r\n\x1a\n....", True),
    (".heic", b"\x00\x00\x00\x18ftypheic....", True),
    (".txt", "Namaste\n".encode(), True),
    (".txt", b"MZ\x00\x00", False),
    (".zip", b"%PDF", False),
])
def test_file_content_must_match_its_name(ext, data, ok):
    assert content_matches(ext, data) is ok


def test_upload_with_fake_content_is_refused_and_type_comes_from_the_name(client, world, monkeypatch, tmp_path):
    from datetime import datetime

    from app.core.config import get_settings
    from app.services import announcements as chat_svc
    from app.services import assignments as assignment_svc

    monkeypatch.setattr(chat_svc, "now", lambda: datetime(2027, 1, 20, 10, 0))
    monkeypatch.setattr(assignment_svc, "now", lambda: datetime(2027, 1, 20, 10, 0))
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    t1 = auth(client, "T001", "teacher")
    url = f"{API}/offerings/{world.it_n.id}/messages"
    r = client.post(url, headers=t1, files={"file": ("notes.pdf", b"MZ\x90 program", "application/pdf")})
    assert r.status_code == 422 and "does not look like a real PDF" in r.json()["detail"]
    # the phone claims text/html: the server stores application/pdf
    r = client.post(url, headers=t1, files={"file": ("notes.pdf", b"%PDF-1.7", "text/html")})
    assert r.json()["file"]["mime_type"] == "application/pdf"
    got = client.get(f"{API}/files/{r.json()['file']['id']}", headers=t1)
    assert got.headers["content-type"] == "application/pdf"
    assert got.headers["content-disposition"].startswith("attachment")


def test_csv_cells_cannot_run_as_formulas():
    assert safe_cell("=HYPERLINK(\"http://x\")") == "'=HYPERLINK(\"http://x\")"
    assert safe_cell("+977") == "'+977"
    assert safe_cell("Asha Rai") == "Asha Rai"
    assert safe_cell(None) == ""
