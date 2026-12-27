"""Stage 10d: everyone edits their own phone, email and photo; photos are squared and made small on the
server; only people who share a class (and admins) see a photo; the admin can remove one."""
import io

import pytest
from PIL import Image

from app.core.config import get_settings
from app.models import StoredFile, User
from tests.conftest import auth, make_user

API = "/api/v1"


@pytest.fixture(autouse=True)
def uploads(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    return tmp_path


def picture(width=800, height=600, kind="JPEG", mode="RGB", color=(200, 30, 30)) -> bytes:
    out = io.BytesIO()
    Image.new(mode, (width, height), color).save(out, kind)
    return out.getvalue()


def upload(client, headers, data, name="me.jpg", mime="image/jpeg"):
    return client.put(f"{API}/me/photo", files={"file": (name, data, mime)}, headers=headers)


def photo(client, headers, user_id):
    return client.get(f"{API}/users/{user_id}/photo", headers=headers)


# ---------- phone and email ----------
def test_change_my_phone_and_email(client, db, world):
    s1 = auth(client, "T001", "teacher")  # a student can't: test_study_status.py
    r = client.put(f"{API}/me/contact", json={"email": "Sita@Example.com", "phone": "+977 980-1234567"}, headers=s1)
    assert r.status_code == 200, r.text
    assert (r.json()["email"], r.json()["phone"]) == ("Sita@example.com", "+977 980-1234567")
    # only what is sent changes; null clears
    r = client.put(f"{API}/me/contact", json={"phone": None}, headers=s1)
    assert (r.json()["email"], r.json()["phone"]) == ("Sita@example.com", None)
    assert client.get(f"{API}/me", headers=s1).json()["email"] == "Sita@example.com"


def test_email_must_be_unique_and_valid(client, db, world):
    world.teacher1.email = "anita@college.edu"
    db.commit()
    s1 = auth(client, "T002", "teacher")
    r = client.put(f"{API}/me/contact", json={"email": "ANITA@college.edu"}, headers=s1)
    assert r.status_code == 409 and "already used" in r.json()["detail"]
    for bad in ({"email": "not-an-email"}, {"phone": "call me"}, {"phone": "1" * 31}, {"full_name": "New name"},
                {"login_id": "X1"}):
        assert client.put(f"{API}/me/contact", json=bad, headers=s1).status_code == 422, bad
    # keeping my own email is fine
    t1 = auth(client, "T001", "teacher")
    assert client.put(f"{API}/me/contact", json={"email": "anita@college.edu"}, headers=t1).status_code == 200


# ---------- the photo ----------
def test_photo_is_squared_and_small_and_replaces_the_old_one(client, db, world, uploads):
    s1 = auth(client, "S001", "student")
    r = upload(client, s1, picture(1200, 800))
    assert r.status_code == 200, r.text
    first = r.json()["photo_id"]
    assert first is not None
    got = photo(client, s1, world.student1.id)
    assert got.status_code == 200 and got.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(got.content)).size == (512, 512)

    r = upload(client, s1, picture(300, 900, kind="PNG", mode="RGBA", color=(0, 0, 255, 0)), "me.png", "image/png")
    second = r.json()["photo_id"]
    assert second != first
    # the old one is not shown any more, but waits for a while (test_bring_back.py)
    assert db.get(StoredFile, first).unused_since is not None and db.get(StoredFile, second).unused_since is None
    assert client.get(f"{API}/files/{first}", headers=auth(client, "T001", "teacher")).status_code == 403
    img = Image.open(io.BytesIO(photo(client, s1, world.student1.id).content))
    assert img.size == (512, 512) and img.getpixel((256, 256)) == (255, 255, 255)  # transparent → white

    r = client.delete(f"{API}/me/photo", headers=s1)
    assert r.json()["photo_id"] is None
    assert len(list((uploads / "photos").iterdir())) == 2
    assert photo(client, s1, world.student1.id).status_code == 404


def test_only_real_jpg_or_png_up_to_5_mb(client, world, monkeypatch):
    s1 = auth(client, "S001", "student")
    assert upload(client, s1, b"%PDF-1.4 not a photo", "cv.jpg").status_code == 422
    assert upload(client, s1, picture(kind="GIF", mode="P"), "a.gif", "image/gif").status_code == 422
    assert upload(client, s1, b"").status_code == 422
    from app.services import photos

    monkeypatch.setattr(photos, "MAX_PHOTO_BYTES", 1000)
    assert upload(client, s1, picture(800, 800)).status_code == 413


def test_sideways_phone_photos_are_turned_upright(client, world):
    img = Image.new("RGB", (400, 200), (0, 200, 0))
    exif = img.getexif()
    exif[0x0112] = 6  # "rotate 90°", as phones save it
    out = io.BytesIO()
    img.save(out, "JPEG", exif=exif)
    s1 = auth(client, "S001", "student")
    assert upload(client, s1, out.getvalue()).status_code == 200


# ---------- who sees it ----------
def test_photo_shown_to_classmates_teachers_and_admin_only(client, db, world, admin_headers):
    s1, s2, s3 = (auth(client, i, "student") for i in ("S001", "S002", "S003"))
    t1, t2 = auth(client, "T001", "teacher"), auth(client, "T002", "teacher")
    upload(client, s1, picture())
    upload(client, t1, picture())
    from app.models import Enrollment

    db.add(Enrollment(class_offering_id=world.it_n.id, student_id=world.student3.id))  # S3 joins S1's class
    db.commit()
    assert photo(client, s3, world.student1.id).status_code == 200  # classmate
    assert photo(client, t1, world.student1.id).status_code == 200  # their teacher
    assert photo(client, admin_headers, world.student1.id).status_code == 200
    assert photo(client, s1, world.teacher1.id).status_code == 200  # my teacher
    assert photo(client, s2, world.student1.id).status_code == 403  # another class
    assert photo(client, t2, world.student1.id).status_code == 403
    assert photo(client, s2, world.teacher1.id).status_code == 403
    assert photo(client, s1, 999999).status_code == 404
    assert client.get(f"{API}/users/{world.student1.id}/photo").status_code == 401


def test_photo_id_comes_with_people_everywhere(client, db, world, admin_headers):
    t1 = auth(client, "T001", "teacher")
    pid = upload(client, auth(client, "S001", "student"), picture()).json()["photo_id"]
    tid = upload(client, t1, picture()).json()["photo_id"]
    assert client.get(f"{API}/admin/students/{world.student1.id}", headers=admin_headers).json()["photo_id"] == pid
    rows = client.get(f"{API}/admin/students", headers=admin_headers).json()
    rows = rows["items"] if isinstance(rows, dict) else rows
    assert any(r.get("photo_id") == pid for r in rows)
    assert client.get(f"{API}/students/{world.student1.id}", headers=t1).json()["student"]["photo_id"] == pid
    summary = client.get(f"{API}/offerings/{world.it_n.id}/attendance/summary", headers=t1).json()
    assert [s["photo_id"] for s in summary["students"] if s["student_id"] == world.student1.id] == [pid]
    offering = client.get(f"{API}/offerings/{world.it_n.id}", headers=t1).json()
    assert offering["teachers"][0]["photo_id"] == tid
    client.post(f"{API}/offerings/{world.it_n.id}/messages", data={"body": "Hi"}, headers=t1)
    msgs = client.get(f"{API}/offerings/{world.it_n.id}/messages", headers=t1).json()["messages"]
    assert msgs[-1]["sender"]["photo_id"] == tid
    s1 = auth(client, "S001", "student")
    assert client.get(f"{API}/me/teachers", headers=s1).json()[0]["photo_id"] == tid


# ---------- the admin removes one ----------
def test_admin_removes_a_photo(client, db, world, admin_headers):
    s1 = auth(client, "S001", "student")
    upload(client, s1, picture())
    assert client.delete(f"{API}/admin/users/{world.student1.id}/photo", headers=admin_headers).status_code == 204
    assert client.get(f"{API}/me", headers=s1).json()["photo_id"] is None
    assert client.delete(f"{API}/admin/users/999999/photo", headers=admin_headers).status_code == 404
    other = make_user(db, "student", "S010", program=world.bit)
    t1 = auth(client, "T001", "teacher")
    assert client.delete(f"{API}/admin/users/{other.id}/photo", headers=t1).status_code == 403
    assert client.delete(f"{API}/admin/users/{other.id}/photo", headers=s1).status_code == 403
