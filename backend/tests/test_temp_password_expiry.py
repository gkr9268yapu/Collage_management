"""Temporary passwords work for `temp_password_days` days (7); after that the admin resets them."""
from datetime import datetime, timedelta

from app.core.database import utcnow
from app.models import User
from tests.conftest import PASSWORD, login, make_user

API = "/api/v1"
EXPIRED = "Your temporary password has expired. Ask the college office for a new one."


def _days_left(value: str) -> float:
    return (datetime.fromisoformat(value).replace(tzinfo=None) - utcnow()).total_seconds() / 86400


def _expire(db, login_id: str) -> None:
    """Moves the user's temporary password deadline into the past."""
    db.expire_all()
    user = db.query(User).filter_by(login_id=login_id).one()
    user.temp_password_expires_at = utcnow() - timedelta(minutes=1)
    db.commit()


def test_new_account_import_and_reset_say_until_when_the_password_works(client, world, admin_headers):
    h = admin_headers
    r = client.post(f"{API}/admin/teachers", json={"employee_no": "E100", "full_name": "Mr Byte"}, headers=h)
    assert 6.99 < _days_left(r.json()["temporary_password_expires_at"]) <= 7

    csv = "student_no,full_name,program_code\nC1,Asha Rai,BIT\nC2,Bikash Thapa,BIT\n"
    r = client.post(f"{API}/admin/students/import", files={"file": ("s.csv", csv.encode(), "text/csv")}, headers=h)
    assert r.status_code == 201, r.text
    for row in r.json()["created"]:
        assert 6.99 < _days_left(row["temporary_password_expires_at"]) <= 7

    preview = client.post(f"{API}/admin/students/import", params={"preview": True},
                          files={"file": ("s.csv", b"student_no,full_name,program_code\nC9,X Y,BIT\n", "text/csv")},
                          headers=h)
    assert preview.json()["created"][0]["temporary_password_expires_at"] is None

    r = client.post(f"{API}/admin/users/{world.student1.id}/reset-password", headers=h)
    assert 6.99 < _days_left(r.json()["temporary_password_expires_at"]) <= 7


def test_expired_temporary_password_is_refused_until_the_admin_resets_it(client, db, world, admin_headers):
    r = client.post(f"{API}/admin/teachers", json={"employee_no": "E100", "full_name": "Mr Byte"},
                    headers=admin_headers)
    teacher_id, temp = r.json()["teacher"]["id"], r.json()["temporary_password"]
    _expire(db, "E100")

    r = client.post(f"{API}/auth/login", json={"login_id": "E100", "password": temp})
    assert r.status_code == 403 and r.json()["detail"] == EXPIRED
    # a wrong password still only says "wrong" (nobody learns the account has an old temporary password)
    r = client.post(f"{API}/auth/login", json={"login_id": "E100", "password": "not-the-password"})
    assert r.status_code == 401

    r = client.post(f"{API}/admin/users/{teacher_id}/reset-password", headers=admin_headers)
    assert login(client, "E100", "teacher", r.json()["temporary_password"])["must_change_password"] is True


def test_own_password_never_expires(client, db, world):
    make_user(db, "student", "NEW1", must_change=True, program=world.bit, section=world.sec_n)
    db.query(User).filter_by(login_id="NEW1").one().temp_password_expires_at = utcnow() + timedelta(days=7)
    db.commit()
    tokens = login(client, "NEW1", "student")
    r = client.put(f"{API}/me/password", headers={"Authorization": f"Bearer {tokens['access_token']}"},
                   json={"current_password": PASSWORD, "new_password": "Brand-new-pass-1"})
    assert r.status_code == 200
    db.expire_all()
    assert db.query(User).filter_by(login_id="NEW1").one().temp_password_expires_at is None
    assert login(client, "NEW1", "student", "Brand-new-pass-1")["must_change_password"] is False


def test_temporary_password_from_before_the_time_limit_still_works(client, db, world):
    """Accounts made before this change have no deadline (NULL): they keep working."""
    make_user(db, "student", "OLD1", must_change=True, program=world.bit, section=world.sec_n)
    assert login(client, "OLD1", "student")["must_change_password"] is True


def test_the_number_of_days_is_a_setting(client, world, admin_headers):
    h = admin_headers
    assert client.put(f"{API}/admin/settings", json={"temp_password_days": 2}, headers=h).status_code == 200
    r = client.post(f"{API}/admin/users/{world.student1.id}/reset-password", headers=h)
    assert 1.99 < _days_left(r.json()["temporary_password_expires_at"]) <= 2
    for bad in (0, 91, 2.5):
        assert client.put(f"{API}/admin/settings", json={"temp_password_days": bad}, headers=h).status_code == 422
