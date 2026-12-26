"""Safe login (Stage 11d, rule 1.25): known devices, the code by email, backup codes, Where I am logged in."""
import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.core import mail
from app.core.config import Settings
from app.core.database import utcnow
from app.main import app
from app.models import BackupCode, DeviceToken, LoginCode, LoginDevice, RefreshToken, User, UserLevel
from app.services import logins
from tests.conftest import PASSWORD, make_user

pytestmark = pytest.mark.code_step
API = "/api/v1"
WEB = f"{API}/auth/web"
CHROME = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 "
          "Safari/537.36")


@pytest.fixture
def people(db, world):
    """The admin, the founder and HR have an email address; management has none yet."""
    world.admin.email = "admin@example.com"
    world.founder = make_user(db, "staff", "founder", levels=("founder",), email="founder@example.com")
    world.hr = make_user(db, "staff", "E-1001", levels=("hr",), email="hr@example.com")
    world.boss = make_user(db, "staff", "E-1002", levels=("management",))
    db.commit()
    return world


def ask(client, login_id="admin1", key=None, password=PASSWORD):
    body = {"login_id": login_id, "password": password, "device_name": "android"}
    return client.post(f"{API}/auth/login", json=body | ({"device_key": key} if key else {}))


def code_in(message: dict) -> str:
    return re.search(r"your code is: (\d{6})", message["text"]).group(1)


def finish(client, step: dict, code: str, key=None):
    return client.post(f"{API}/auth/step/code",
                       json={"ticket": step["ticket"], "code": code, "device_key": key or step["device_key"]})


def full_login(client, outbox, login_id="admin1", key=None) -> dict:
    """The whole login of the app on a new phone."""
    step = ask(client, login_id, key).json()
    r = finish(client, step, code_in(outbox[-1]))
    assert r.status_code == 200, r.text
    return r.json()


def head(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def other_code(code: str) -> str:
    return f"{(int(code) + 1) % 10 ** 6:06d}"


# ---------- who needs a code ----------
@pytest.mark.parametrize("login_id", ["admin1", "founder"])
def test_1_25_high_levels_need_a_code_on_a_new_device(client, people, outbox, login_id):
    r = ask(client, login_id)
    assert r.status_code == 200
    step = r.json()
    assert "access_token" not in step and "refresh_token" not in step and "user" not in step
    assert step["first"] is True and step["needs_email"] is False
    address = {"admin1": "admin@example.com", "founder": "founder@example.com"}[login_id]
    assert step["email"] == f"{address[0]}•••@example.com"  # not the whole address
    assert [m["to"] for m in outbox] == [address]
    assert code_in(outbox[0]) not in r.text
    out = finish(client, step, code_in(outbox[0])).json()
    assert out["user"]["login_id"] == login_id and out["user"]["email_step"] is True
    assert client.get(f"{API}/me", headers=head(out)).status_code == 200


def test_hr_and_management_need_a_code_on_the_website(people, client, outbox):
    r = client.post(f"{WEB}/login", json={"login_id": "E-1001", "password": PASSWORD}, headers={"User-Agent": CHROME})
    assert r.status_code == 200 and "portal_session" not in r.headers["set-cookie"]
    assert "Chrome on Windows" in outbox[-1]["text"]
    cookie = r.headers["set-cookie"].lower()
    assert "portal_device=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    done = client.post(f"{WEB}/step/code", json={"ticket": r.json()["ticket"], "code": code_in(outbox[-1])})
    assert done.status_code == 200 and "portal_session=" in done.headers["set-cookie"]
    assert "refresh_token" not in done.text and len(done.json()["backup_codes"]) == 10
    assert client.post(f"{WEB}/refresh").status_code == 200
    # the same browser again: only the password
    client.post(f"{WEB}/logout")
    again = client.post(f"{WEB}/login", json={"login_id": "E-1001", "password": PASSWORD})
    assert "access_token" in again.json() and len(outbox) == 1
    # another person on this browser still needs a code
    assert "ticket" in client.post(f"{WEB}/login", json={"login_id": "admin1", "password": PASSWORD}).json()


@pytest.mark.parametrize("login_id", ["S001", "T001"])
def test_students_and_teachers_log_in_as_before(client, people, outbox, login_id):
    for _ in range(2):
        out = ask(client, login_id).json()
        assert out["user"]["email_step"] is False and out["backup_codes"] is None
        assert client.get(f"{API}/me", headers=head(out)).status_code == 200
    assert outbox == []


def test_a_wrong_password_sends_no_code(client, people, outbox):
    assert ask(client, password="wrong-password").status_code == 401
    assert outbox == []


# ---------- known devices ----------
def test_a_known_device_needs_only_the_password(client, db, people, outbox):
    first = full_login(client, outbox)
    second = ask(client, key=first["device_key"]).json()
    assert second["access_token"] and second["device_key"] == first["device_key"]
    assert len(outbox) == 1
    assert db.scalar(select(func.count()).select_from(LoginDevice)) == 1
    # another phone has another key
    assert "ticket" in ask(client).json() and "ticket" in ask(client, key="x" * 64).json()


def test_a_device_is_unknown_again_after_90_days(client, db, people, outbox):
    first = full_login(client, outbox)
    until = db.scalar(select(LoginDevice.trusted_until))
    assert timedelta(days=89, hours=23) < until - utcnow() <= timedelta(days=90)
    db.execute(update(LoginDevice).values(trusted_until=utcnow() - timedelta(minutes=1)))
    db.commit()
    assert client.get(f"{API}/me", headers=head(first)).status_code == 200  # a running login goes on
    assert "ticket" in ask(client, key=first["device_key"]).json()


def test_the_admin_changes_the_90_days(client, db, people, outbox):
    first = full_login(client, outbox)
    assert client.put(f"{API}/admin/settings", json={"known_device_days": 7}, headers=head(first)).status_code == 200
    assert client.put(f"{API}/admin/settings", json={"known_device_days": 0}, headers=head(first)).status_code == 422
    full_login(client, outbox)
    until = db.scalar(select(LoginDevice.trusted_until).order_by(LoginDevice.id.desc()))
    assert until - utcnow() <= timedelta(days=7)


# ---------- the code ----------
def test_the_code_belongs_to_one_ticket_and_one_device(client, people, outbox):
    a, b = ask(client).json(), ask(client, "founder").json()
    code_a, code_b = code_in(outbox[0]), code_in(outbox[1])
    if code_a != code_b:
        assert finish(client, a, code_b).status_code == 400
    assert finish(client, a, code_a, key="y" * 64).status_code == 410  # typed on another device
    assert finish(client, {**a, "ticket": "z" * 64}, code_a).status_code == 410
    assert finish(client, a, code_a).status_code == 200
    assert finish(client, a, code_a).status_code == 410  # works once
    assert finish(client, b, code_b).status_code == 200


def test_a_ticket_of_the_app_does_not_open_the_website(client, people, outbox):
    step = ask(client).json()
    client.cookies.set("portal_device", step["device_key"])
    r = client.post(f"{WEB}/step/code", json={"ticket": step["ticket"], "code": code_in(outbox[-1])})
    assert r.status_code == 410


def test_five_wrong_codes(client, db, people, outbox):
    step = ask(client).json()
    code = code_in(outbox[0])
    for left in (4, 3, 2, 1):
        r = finish(client, step, other_code(code))
        assert r.status_code == 400 and f"try {left} more" in r.json()["detail"]
    assert "Send a new one" in finish(client, step, other_code(code)).json()["detail"]
    assert finish(client, step, code).status_code == 400  # now the right one is worthless too
    # a new code works
    db.execute(update(LoginCode).values(sent_at=utcnow() - timedelta(minutes=2)))
    db.commit()
    assert client.post(f"{API}/auth/step/resend", json={"ticket": step["ticket"]}).status_code == 200
    assert finish(client, step, code_in(outbox[1])).status_code == 200


def test_fifteen_wrong_codes_end_the_login(client, db, people, outbox):
    step = ask(client).json()
    db.execute(update(LoginCode).values(all_tries=logins.ALL_TRIES - 1))
    db.commit()
    assert finish(client, step, other_code(code_in(outbox[0]))).status_code == 410
    assert finish(client, step, code_in(outbox[0])).status_code == 410


def test_a_code_works_ten_minutes_and_a_ticket_thirty(client, db, people, outbox):
    step = ask(client).json()
    db.execute(update(LoginCode).values(sent_at=utcnow() - timedelta(minutes=11)))
    db.commit()
    r = finish(client, step, code_in(outbox[0]))
    assert r.status_code == 400 and "too old" in r.json()["detail"]
    db.execute(update(LoginCode).values(sent_at=utcnow(), created_at=utcnow() - timedelta(minutes=31)))
    db.commit()
    assert finish(client, step, code_in(outbox[0])).status_code == 410


def test_a_new_code_after_a_minute_and_ten_in_an_hour(client, db, people, outbox):
    step = ask(client).json()
    again = {"ticket": step["ticket"]}
    assert client.post(f"{API}/auth/step/resend", json=again).status_code == 429
    db.execute(update(LoginCode).values(sent_at=utcnow() - timedelta(seconds=61)))
    db.commit()
    assert client.post(f"{API}/auth/step/resend", json=again).status_code == 200
    if code_in(outbox[0]) != code_in(outbox[1]):
        assert finish(client, step, code_in(outbox[0])).status_code == 400  # the old one is dead
    db.execute(update(LoginCode).values(sends=10))
    db.commit()
    late = ask(client).json()
    assert "Too many codes" in late["problem"] and len(outbox) == 2


def test_codes_are_not_readable_in_the_database(client, db, people, outbox):
    ask(client)
    row = db.scalar(select(LoginCode))
    assert len(row.code_hash) == 64 and code_in(outbox[0]) not in row.code_hash
    assert len(db.scalar(select(LoginCode.ticket_hash))) == 64


def test_a_deactivated_person_cannot_finish(client, db, people, outbox):
    step = ask(client).json()
    people.admin.is_active = False
    db.commit()
    assert finish(client, step, code_in(outbox[0])).status_code == 410


def test_the_email_can_not_be_sent(client, db, people, outbox, monkeypatch):
    codes = full_login(client, outbox)["backup_codes"]

    def broken(*_):
        raise mail.MailError("down")
    monkeypatch.setattr(mail, "send", broken)
    step = ask(client).json()
    assert "could not be sent" in step["problem"] and step["backup"] is True and step["wait_seconds"] == 0
    assert finish(client, step, codes[0]).status_code == 200  # a founder is never locked out by the mail server


# ---------- the first login ----------
def test_the_first_login_asks_for_a_missing_address(client, db, people, outbox):
    r = client.post(f"{WEB}/login", json={"login_id": "E-1002", "password": PASSWORD}).json()
    assert r["needs_email"] is True and r["email"] is None and outbox == []
    ticket = r["ticket"]
    set_to = lambda email: client.post(f"{API}/auth/step/email", json={"ticket": ticket, "email": email})  # noqa: E731
    assert client.post(f"{API}/auth/step/resend", json={"ticket": ticket}).status_code == 409
    assert set_to("ADMIN@example.com").status_code == 409  # used by somebody else
    assert set_to("bos@example.com").json()["may_change_email"] is True
    step = set_to("boss@example.com").json()  # a typing mistake is corrected
    assert step["email"] == "boss@example.com" and outbox[-1]["to"] == "boss@example.com"
    done = client.post(f"{WEB}/step/code", json={"ticket": ticket, "code": code_in(outbox[-1])})
    assert done.status_code == 200
    db.expire_all()
    assert people.boss.email == "boss@example.com" and people.boss.email_confirmed_at is not None


def test_nobody_types_another_address_when_there_is_one(client, people, outbox):
    step = ask(client).json()
    r = client.post(f"{API}/auth/step/email", json={"ticket": step["ticket"], "email": "thief@example.com"})
    assert r.status_code == 409 and all(m["to"] != "thief@example.com" for m in outbox)


def test_first_password_then_code_then_own_password(client, db, people, outbox):
    make_user(db, "admin", "admin2", must_change=True, email="two@example.com")
    out = full_login(client, outbox, "admin2")
    assert out["must_change_password"] is True
    new = client.put(f"{API}/me/password", headers=head(out),
                     json={"current_password": PASSWORD, "new_password": "Brand-new-pass-1"})
    assert new.status_code == 200
    assert client.get(f"{API}/me/logins", headers=head(new.json())).status_code == 200
    # the phone stays known
    assert "access_token" in ask(client, "admin2", out["device_key"], "Brand-new-pass-1").json()


# ---------- backup codes ----------
def test_ten_backup_codes_each_works_once(client, db, people, outbox):
    out = full_login(client, outbox)
    codes = out["backup_codes"]
    assert len(set(codes)) == 10 and all(re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}", c) for c in codes)
    assert all(c.replace("-", "") not in str(db.scalars(select(BackupCode.code_hash)).all()) for c in codes)
    step = ask(client).json()
    assert step["backup"] is True and step["first"] is False
    second = finish(client, step, codes[0].lower().replace("-", " "))  # typed a bit differently
    assert second.status_code == 200 and second.json()["backup_codes"] is None
    assert finish(client, ask(client).json(), codes[0]).status_code == 400
    assert client.get(f"{API}/me/logins", headers=head(out)).json()["backup_left"] == 9
    # somebody else's code
    assert finish(client, ask(client, "founder").json(), codes[1]).status_code == 400


def test_new_backup_codes_need_the_password(client, people, outbox):
    out = full_login(client, outbox)
    assert client.post(f"{API}/me/backup-codes", headers=head(out), json={"password": "wrong"}).status_code == 400
    r = client.post(f"{API}/me/backup-codes", headers=head(out), json={"password": PASSWORD})
    assert r.status_code == 200 and not set(r.json()["codes"]) & set(out["backup_codes"])
    assert finish(client, ask(client).json(), out["backup_codes"][0]).status_code == 400
    teacher = ask(client, "T001").json()
    assert client.post(f"{API}/me/backup-codes", headers=head(teacher), json={"password": PASSWORD}).status_code == 409


# ---------- the warning ----------
def test_a_warning_after_a_login_on_a_new_device(client, people, outbox):
    first = full_login(client, outbox)
    assert len(outbox) == 1  # the first login confirms the address, that is enough
    full_login(client, outbox)
    assert outbox[-1]["subject"] == "New login to your account" and outbox[-1]["to"] == "admin@example.com"
    assert "App on Android" in outbox[-1]["text"]
    ask(client, key=first["device_key"])
    assert len(outbox) == 3  # nothing for a known device


# ---------- Where I am logged in ----------
def test_everybody_sees_their_own_devices(client, people, outbox):
    mine = ask(client, "S001").json()
    client.post(f"{WEB}/login", json={"login_id": "S001", "password": PASSWORD}, headers={"User-Agent": CHROME})
    ask(client, "S002")
    r = client.get(f"{API}/me/logins", headers=head(mine)).json()
    assert r["email_step"] is False and r["backup_left"] == 0
    assert sorted(d["name"] for d in r["devices"]) == ["App on Android", "Chrome on Windows"]
    assert [d["name"] for d in r["devices"] if d["current"]] == ["App on Android"]
    assert all(d["logged_in"] and d["ip"] == "testclient" and d["known_until"] is None for d in r["devices"])


def test_log_out_another_device_works_at_once(client, db, people):
    lost, mine = ask(client, "T001").json(), ask(client, "T001").json()
    assert client.post(f"{API}/me/devices", headers=head(lost), json={"token": "phone-token-123"}).status_code == 204
    devices = client.get(f"{API}/me/logins", headers=head(mine)).json()["devices"]
    other = next(d["id"] for d in devices if not d["current"])
    current = next(d["id"] for d in devices if d["current"])
    assert client.delete(f"{API}/me/logins/{current}", headers=head(mine)).status_code == 409
    left = client.delete(f"{API}/me/logins/{other}", headers=head(mine)).json()["devices"]
    assert [d["id"] for d in left] == [current]
    assert client.get(f"{API}/me", headers=head(lost)).status_code == 401  # not only after 15 minutes
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": lost["refresh_token"]}).status_code == 401
    assert db.scalar(select(func.count()).select_from(DeviceToken)) == 0  # no more notifications there
    assert client.get(f"{API}/me", headers=head(mine)).status_code == 200


def test_nobody_logs_out_the_device_of_somebody_else(client, db, people):
    student, teacher = ask(client, "S001").json(), ask(client, "T001").json()
    theirs = db.scalar(select(LoginDevice.id).where(LoginDevice.user_id == people.teacher1.id))
    assert client.delete(f"{API}/me/logins/{theirs}", headers=head(student)).status_code == 404
    assert client.get(f"{API}/me", headers=head(teacher)).status_code == 200


def test_a_removed_device_needs_a_code_again(client, people, outbox):
    old, mine = full_login(client, outbox), full_login(client, outbox)
    client.post(f"{API}/auth/logout", json={"refresh_token": old["refresh_token"]})
    devices = client.get(f"{API}/me/logins", headers=head(mine)).json()["devices"]
    row = next(d for d in devices if not d["current"])
    assert row["logged_in"] is False and row["known_until"] is not None  # logged out, but still known
    client.delete(f"{API}/me/logins/{row['id']}", headers=head(mine))
    assert "ticket" in ask(client, key=old["device_key"]).json()


def test_a_logged_out_device_of_a_student_leaves_the_list(client, people):
    old, mine = ask(client, "S001").json(), ask(client, "S001").json()
    client.post(f"{API}/auth/logout", json={"refresh_token": old["refresh_token"]})
    assert len(client.get(f"{API}/me/logins", headers=head(mine)).json()["devices"]) == 1


def test_changing_the_password_makes_the_other_devices_unknown(client, people, outbox):
    other, mine = full_login(client, outbox), full_login(client, outbox)
    r = client.put(f"{API}/me/password", headers=head(mine),
                   json={"current_password": PASSWORD, "new_password": "Brand-new-pass-1"})
    assert r.status_code == 200 and client.get(f"{API}/me", headers=head(r.json())).status_code == 200
    assert client.get(f"{API}/me", headers=head(other)).status_code == 401
    assert "ticket" in ask(client, key=other["device_key"], password="Brand-new-pass-1").json()
    assert "access_token" in ask(client, key=mine["device_key"], password="Brand-new-pass-1").json()


# ---------- a level is given later, and logins from before this stage ----------
def test_who_gets_a_high_level_is_logged_out_at_once(client, db, people, outbox):
    boss = full_login(client, outbox, "founder")
    teacher = ask(client, "T001").json()
    r = client.put(f"{API}/access/people/{people.teacher1.id}/levels", headers=head(boss),
                   json={"levels": ["admin"], "rights": [], "head": None})
    assert r.status_code == 200 and r.json()["email_step"] is True
    assert client.get(f"{API}/me", headers=head(teacher)).status_code == 401
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": teacher["refresh_token"]}).status_code == 401
    assert ask(client, "T001", teacher["device_key"]).json()["needs_email"] is True


@pytest.mark.parametrize(("login_id", "ok"), [("S001", True), ("admin1", False)])
def test_a_login_from_before_this_stage(client, db, people, login_id, ok):
    """Students and teachers stay logged in. Who needs a code logs in once more."""
    user = db.scalar(select(User).where(User.login_id == login_id))
    raw, hashed = logins.new_refresh_token()
    db.add(RefreshToken(user_id=user.id, token_hash=hashed, device_name="android",
                        expires_at=utcnow() + timedelta(days=9)))
    db.commit()
    client.cookies.set("portal_session", raw)
    assert client.post(f"{WEB}/refresh").status_code == (200 if ok else 401)
    r = client.post(f"{API}/auth/refresh", json={"refresh_token": raw})
    assert r.status_code == (200 if ok else 401)
    if ok:
        r = client.get(f"{API}/me/logins", headers=head(r.json())).json()
        assert [d["name"] for d in r["devices"]] == ["App on Android"]


# ---------- another email address ----------
def test_changing_the_address_needs_both_codes(client, db, people, outbox):
    out = full_login(client, outbox)
    h = head(out)
    r = client.put(f"{API}/me/contact", headers=h, json={"email": "new@example.com"})
    assert r.status_code == 409  # not without a code
    assert client.put(f"{API}/me/contact", headers=h, json={"email": None}).status_code == 409
    assert client.put(f"{API}/me/contact", headers=h, json={"phone": "9800000000"}).status_code == 200
    start = lambda email, pw=PASSWORD: client.post(f"{API}/me/email", headers=h, json={"password": pw, "email": email})  # noqa: E731
    assert start("new@example.com", "wrong").status_code == 400
    assert start("founder@example.com").status_code == 409
    assert start("Admin@example.com").status_code == 409  # the same one
    outbox.clear()
    step = start("new@example.com").json()
    assert {m["to"] for m in outbox} == {"new@example.com", "admin@example.com"}
    new = code_in(next(m for m in outbox if m["to"] == "new@example.com"))
    old = code_in(next(m for m in outbox if m["to"] == "admin@example.com"))
    confirm = lambda **codes: client.post(f"{API}/me/email/confirm", headers=h, json={"ticket": step["ticket"], **codes})  # noqa: E731
    assert confirm(new_code=new).status_code == 400
    assert confirm(new_code=new, old_code=other_code(old)).status_code == 400
    assert confirm(new_code=other_code(new), old_code=old).status_code == 400
    r = confirm(new_code=new, old_code=old)
    assert r.status_code == 200 and r.json()["email"] == "new@example.com"
    assert outbox[-1]["to"] == "admin@example.com" and "was changed" in outbox[-1]["subject"]
    assert confirm(new_code=new, old_code=old).status_code == 410
    ask(client)
    assert outbox[-1]["to"] == "new@example.com"


def test_a_backup_code_instead_of_the_lost_old_address(client, people, outbox):
    out = full_login(client, outbox)
    step = client.post(f"{API}/me/email", headers=head(out), json={"password": PASSWORD, "email": "new@example.com"}).json()
    new = code_in(next(m for m in outbox if m["to"] == "new@example.com"))
    r = client.post(f"{API}/me/email/confirm", headers=head(out),
                    json={"ticket": step["ticket"], "new_code": new, "old_code": out["backup_codes"][3]})
    assert r.status_code == 200


def test_the_ticket_of_somebody_else_changes_nothing(client, people, outbox):
    admin, founder = full_login(client, outbox), full_login(client, outbox, "founder")
    outbox.clear()
    step = client.post(f"{API}/me/email", headers=head(admin), json={"password": PASSWORD, "email": "new@example.com"}).json()
    codes = {m["to"]: code_in(m) for m in outbox}
    r = client.post(f"{API}/me/email/confirm", headers=head(founder), json={
        "ticket": step["ticket"], "new_code": codes["new@example.com"], "old_code": codes["admin@example.com"]})
    assert r.status_code == 410


def test_teachers_change_their_email_as_before(client, people):
    h = head(ask(client, "T001").json())
    assert client.put(f"{API}/me/contact", headers=h, json={"email": "t@example.com"}).json()["email"] == "t@example.com"
    assert client.post(f"{API}/me/email", headers=h, json={"password": PASSWORD, "email": "u@example.com"}).status_code == 409


def test_the_office_changes_the_address_only_of_people_it_may_handle(client, db, people, outbox):
    """Otherwise an admin could send the codes of the founder to themselves."""
    db.add_all([UserLevel(user_id=people.teacher1.id, level="founder"), UserLevel(user_id=people.teacher2.id, level="admin")])
    db.commit()
    h = head(full_login(client, outbox))
    put = lambda u, email: client.put(f"{API}/admin/teachers/{u.id}", headers=h, json={"email": email})  # noqa: E731
    assert put(people.teacher1, "thief@example.com").status_code == 403
    assert client.put(f"{API}/admin/teachers/{people.teacher1.id}", headers=h, json={"designation": "Lecturer"}).status_code == 200
    r = put(people.teacher2, "second@example.com")
    assert r.status_code == 200
    # it must be confirmed at the next login on a new device
    db.expire_all()
    assert people.teacher2.email_confirmed_at is None


def test_a_revert_of_an_address_follows_the_same_rule(client, db, people, outbox):
    h = head(full_login(client, outbox))
    r = client.put(f"{API}/admin/teachers/{people.teacher1.id}", headers=h, json={"email": "a@example.com"})
    assert r.status_code == 200
    change = client.get(f"{API}/changes", headers=h).json()[0]["id"]
    db.add(UserLevel(user_id=people.teacher1.id, level="founder"))
    db.commit()
    r = client.post(f"{API}/changes/{change}/revert", headers=h, json={"reason": "wrong"})
    assert r.status_code in (403, 409), r.text
    db.expire_all()
    assert people.teacher1.email == "a@example.com"


# ---------- lost email and lost backup codes ----------
def test_the_founder_clears_the_email_step(client, db, people, outbox):
    admin, founder = full_login(client, outbox), full_login(client, outbox, "founder")
    url = f"{API}/access/people/{people.admin.id}/clear-email-step"
    assert client.post(url, headers=head(admin)).status_code == 403
    assert client.post(f"{API}/access/people/{people.founder.id}/clear-email-step", headers=head(founder)).status_code == 403
    assert client.post(f"{API}/access/people/{people.teacher1.id}/clear-email-step", headers=head(founder)).status_code == 409
    assert client.post(url, headers=head(founder)).status_code == 200
    assert client.get(f"{API}/me", headers=head(admin)).status_code == 401
    step = ask(client, key=admin["device_key"]).json()
    assert step["needs_email"] is True and step["backup"] is False
    assert finish(client, step, admin["backup_codes"][0]).status_code == 400
    # it is in the change history, and a revert brings the address back (it must be confirmed again)
    change = client.get(f"{API}/changes", headers=head(founder)).json()[0]
    assert change["title"].startswith("Cleared the email step of admin admin1")
    r = client.post(f"{API}/changes/{change['id']}/revert", headers=head(founder), json={"reason": "found it"})
    assert r.status_code == 200, r.text
    assert ask(client).json()["first"] is True and outbox[-1]["to"] == "admin@example.com"


def test_the_admin_clears_it_for_a_teacher_who_is_an_admin_too(client, db, people, outbox):
    db.add_all([UserLevel(user_id=people.teacher2.id, level="admin"), UserLevel(user_id=people.teacher1.id, level="management")])
    db.commit()
    h = head(full_login(client, outbox))
    url = lambda u: f"{API}/admin/users/{u.id}/clear-email-step"  # noqa: E731
    assert client.get(f"{API}/admin/teachers/{people.teacher2.id}", headers=h).json()["email_step"] is True
    assert client.post(url(people.teacher2), headers=h).status_code == 204
    assert client.post(url(people.teacher1), headers=h).status_code == 403
    assert client.post(url(people.admin), headers=h).status_code == 403  # not oneself
    assert client.post(url(people.student1), headers=h).status_code == 409


def test_management_clears_only_whom_it_may_handle(client, db, people, outbox):
    from app.models import ManagementRight
    db.add(ManagementRight(user_id=people.boss.id, right_key="decide_access"))
    people.boss.email = "boss@example.com"
    db.commit()
    h = head(full_login(client, outbox, "E-1002"))
    assert client.post(f"{API}/access/people/{people.founder.id}/clear-email-step", headers=h).status_code == 403
    assert client.post(f"{API}/access/people/{people.admin.id}/clear-email-step", headers=h).status_code == 403


def test_a_new_first_password_makes_all_devices_unknown(client, people, outbox):
    admin, founder = full_login(client, outbox), full_login(client, outbox, "founder")
    r = client.post(f"{API}/access/people/{people.admin.id}/reset-password", headers=head(founder))
    temp = r.json()["temporary_password"]
    assert client.get(f"{API}/me", headers=head(admin)).status_code == 401
    assert "ticket" in ask(client, key=admin["device_key"], password=temp).json()


def test_the_command_for_the_founder(db, people, monkeypatch, session_factory, capsys):
    from scripts import clear_email_step as script
    monkeypatch.setattr(script, "SessionLocal", session_factory)
    answers = iter(["founder", "y"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    script.main()
    db.expire_all()
    assert people.founder.email is None and "founder" in capsys.readouterr().out


# ---------- cleaning up, sending ----------
def test_old_devices_and_codes_are_deleted(client, db, people, outbox):
    known, student = full_login(client, outbox), ask(client, "S001").json()
    gone = ask(client, "S002").json()
    client.post(f"{API}/auth/logout", json={"refresh_token": gone["refresh_token"]})
    ask(client)
    db.execute(update(LoginDevice).values(last_used_at=utcnow() - timedelta(days=2)))
    db.execute(update(LoginCode).values(created_at=utcnow() - timedelta(days=2)))
    db.commit()
    logins.forget_old(db)
    assert db.scalar(select(func.count()).select_from(LoginDevice)) == 2
    assert db.scalar(select(func.count()).select_from(LoginCode)) == 0
    for h in (known, student):
        assert client.get(f"{API}/me", headers=head(h)).status_code == 200


@pytest.mark.parametrize(("agent", "name"), [
    (CHROME, "Chrome on Windows"), (CHROME + " Edg/143.0", "Edge on Windows"),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) AppleWebKit/605 Version/19.0 Mobile Safari/604.1", "Safari on iPhone"),
    ("Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0", "Firefox on Linux"),
    ("Mozilla/5.0 (Linux; Android 16) AppleWebKit/537 Chrome/143.0 Mobile Safari/537.36", "Chrome on Android"),
    ("curl/8", "Browser")])
def test_names_of_browsers(agent, name):
    assert logins._browser(agent) == name


class FakeServer:
    """Stands for smtplib.SMTP: remembers what happens, in order."""

    log: list = []

    def __init__(self, host, port, timeout, context=None):
        FakeServer.log = [(host, port)]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def starttls(self, context):
        FakeServer.log.append("encrypted")

    def login(self, user, password):
        FakeServer.log.append(("login", user))

    def send_message(self, message):
        FakeServer.log.append(message)


@pytest.fixture
def real_mail(monkeypatch):
    """The real function (the fixture `outbox` replaces it in all tests)."""
    import importlib.util
    spec = importlib.util.find_spec("app.core.mail")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _account(**more):
    return Settings(db_user="u", db_password="p", jwt_secret="s", **{
        "mail_host": "smtp.example.com", "mail_port": 587, "mail_user": "college@example.com", "mail_password": "secret",
        "mail_from": "college@example.com", **more})


def test_an_email_is_sent_encrypted(real_mail, monkeypatch):
    monkeypatch.setattr(real_mail, "get_settings", _account)
    monkeypatch.setattr(real_mail.smtplib, "SMTP", FakeServer)
    real_mail.send("a@example.com", "Code", "Text", "MIT")
    where, tls, login, message = FakeServer.log
    assert where == ("smtp.example.com", 587) and tls == "encrypted" and login == ("login", "college@example.com")
    assert message["To"] == "a@example.com" and message["From"] == "MIT <college@example.com>"


def test_without_an_account_it_is_shown_only_on_a_test_computer(real_mail, monkeypatch, capsys):
    monkeypatch.setattr(real_mail, "get_settings", lambda: _account(mail_host=""))
    real_mail.send("a@example.com", "123456 is your login code", "Text", "MIT")
    assert "123456" in capsys.readouterr().err
    monkeypatch.setattr(real_mail, "get_settings", lambda: _account(mail_host="", environment="production"))
    with pytest.raises(real_mail.MailError):
        real_mail.send("a@example.com", "123456 is your login code", "Text", "MIT")
    assert "123456" not in capsys.readouterr().err


def test_a_broken_mail_server_is_a_mail_error(real_mail, monkeypatch):
    def refuse(*_, **__):
        raise ConnectionRefusedError
    monkeypatch.setattr(real_mail, "get_settings", _account)
    monkeypatch.setattr(real_mail.smtplib, "SMTP", refuse)
    with pytest.raises(real_mail.MailError):
        real_mail.send("a@example.com", "Code", "Text", "MIT")


def test_two_browsers_are_two_devices(people, client, outbox):
    """The second browser of the same person has its own cookie."""
    with TestClient(app) as second:
        client.post(f"{WEB}/login", json={"login_id": "S001", "password": PASSWORD})
        second.post(f"{WEB}/login", json={"login_id": "S001", "password": PASSWORD})
        out = second.post(f"{WEB}/refresh").json()
        assert len(second.get(f"{API}/me/logins", headers=head(out)).json()["devices"]) == 2
