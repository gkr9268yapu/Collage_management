"""The admin missed the password file: new temporary passwords for whoever has not chosen their own."""
from tests.conftest import PASSWORD, login, make_user

URL = "/api/v1/admin/users/temporary-passwords"


def test_list_and_new_passwords(client, db, world, admin_headers):
    a = make_user(db, "student", "S010", program=world.bit, section=world.sec_n, must_change=True)
    b = make_user(db, "student", "S011", program=world.mba, section=world.sec_x, must_change=True)
    make_user(db, "student", "S012", program=world.bit, must_change=True, is_active=False)
    t = make_user(db, "teacher", "T010", program=world.bit, must_change=True)

    def who(**params):
        r = client.get(URL, params=params, headers=admin_headers)
        assert r.status_code == 200, r.text
        return [x["login_id"] for x in r.json()]
    assert who(role="student") == ["S010", "S011"]  # not those with their own password or switched off
    assert who(role="student", program_id=world.bit.id, section_id=world.sec_n.id) == ["S010"]
    assert who(role="teacher") == ["T010"]

    old = login(client, "S010", "student")
    r = client.post(URL, json={"user_ids": [a.id, t.id]}, headers=admin_headers)
    assert r.status_code == 200, r.text
    new = {x["login_id"]: x["temporary_password"] for x in r.json()}
    assert set(new) == {"S010", "T010"} and new["S010"] != new["T010"]
    assert all(x["temporary_password_expires_at"] for x in r.json())
    assert client.post("/api/v1/auth/login", json={"login_id": "S010", "password": PASSWORD}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": old["refresh_token"]}).status_code == 401
    assert login(client, "S010", "student", new["S010"])["user"]["must_change_password"] is True
    assert login(client, "S011", "student")  # not in the list: unchanged
    assert b.id


def test_never_touches_someone_with_their_own_password(client, db, world, admin_headers):
    waiting = make_user(db, "student", "S010", program=world.bit, must_change=True)
    for other in (world.student1.id, world.admin.id, 99999):
        r = client.post(URL, json={"user_ids": [waiting.id, other]}, headers=admin_headers)
        assert r.status_code == 409, r.text
    assert login(client, "S010", "student") and login(client, "S001", "student")  # nothing changed for anyone
