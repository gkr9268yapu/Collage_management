"""Login, tokens, logout, temporary passwords."""
from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.database import utcnow
from app.models import RefreshToken
from tests.conftest import PASSWORD, auth, login, make_user

API = "/api/v1"


def test_login_success_returns_tokens_and_profile(client, world):
    body = login(client, "S001", "student")
    assert body["access_token"] and body["refresh_token"]
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900  # access token: 15 minutes (Stage 8a)
    assert body["user"]["role"] == "student"
    assert body["user"]["student"]["program"]["code"] == "BIT"
    assert body["user"]["student"]["section"]["name"] == "N"


def test_login_rejects_wrong_password_and_unknown_user(client, world):
    for login_id, password in [("S001", "wrong-password"), ("NOBODY", PASSWORD)]:
        r = client.post(f"{API}/auth/login", json={"login_id": login_id, "password": password})
        assert r.status_code == 401, login_id
        assert r.json()["detail"] == "Wrong login ID or password"


def test_role_comes_from_the_id(client, world):
    """One login page: nobody chooses a role, the server finds it from the ID."""
    assert login(client, "admin1", "admin")["user"]["role"] == "admin"
    assert login(client, "T001", "teacher")["user"]["role"] == "teacher"
    assert login(client, "S001", "student")["user"]["role"] == "student"
    # sending a role is refused, so the app cannot pick one
    r = client.post(f"{API}/auth/login", json={"login_id": "S001", "password": PASSWORD, "role": "admin"})
    assert r.status_code == 422


def test_login_answer_says_when_the_session_ends(client, world):
    body = login(client, "S001", "student")
    ends = datetime.fromisoformat(body["session_expires_at"])
    assert timedelta(days=29, hours=23) < ends - utcnow() <= timedelta(days=30)


def test_deactivated_user_cannot_log_in(client, db, world):
    world.student1.is_active = False
    db.commit()
    r = client.post(f"{API}/auth/login", json={"login_id": "S001", "password": PASSWORD})
    assert r.status_code == 403


def test_deactivation_blocks_existing_access_token_immediately(client, db, world):
    headers = auth(client, "S001", "student")
    assert client.get(f"{API}/me", headers=headers).status_code == 200
    world.student1.is_active = False
    db.commit()
    assert client.get(f"{API}/me", headers=headers).status_code == 401


def test_missing_or_bad_token_is_401(client, world):
    assert client.get(f"{API}/me").status_code == 401
    assert client.get(f"{API}/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    refresh = login(client, "S001", "student")["refresh_token"]
    # a refresh token is not an access token
    assert client.get(f"{API}/me", headers={"Authorization": f"Bearer {refresh}"}).status_code == 401


def test_refresh_gives_new_tokens_and_old_one_stops_working(client, world):
    first = login(client, "S001", "student")
    r = client.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert r.status_code == 200
    second = r.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert client.get(f"{API}/me", headers={"Authorization": f"Bearer {second['access_token']}"}).status_code == 200


def test_reusing_an_old_refresh_token_logs_out_everywhere(client, world):
    first = login(client, "S001", "student")
    second = client.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]}).json()
    # someone replays the old token -> rejected, and the newest token is revoked too
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]}).status_code == 401
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": second["refresh_token"]}).status_code == 401


def test_refresh_keeps_original_expiry(client, db, world):
    first = login(client, "S001", "student")
    original = db.scalar(select(RefreshToken.expires_at).order_by(RefreshToken.id))
    client.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]})
    newest = db.scalar(select(RefreshToken.expires_at).order_by(RefreshToken.id.desc()))
    assert newest == original  # session cannot be stretched beyond 30 days


def test_expired_refresh_token_is_rejected(client, db, world):
    tokens = login(client, "S001", "student")
    row = db.scalar(select(RefreshToken))
    row.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_refresh_lifetime_comes_from_session_days_setting(client, db, world):
    client.put(f"{API}/admin/settings", json={"session_days": 2}, headers=auth(client, "admin1", "admin"))
    login(client, "S001", "student")
    row = db.scalar(select(RefreshToken).order_by(RefreshToken.id.desc()))
    assert timedelta(days=1, hours=23) < row.expires_at - utcnow() <= timedelta(days=2)


def test_logout_revokes_refresh_token(client, world):
    tokens = login(client, "S001", "student")
    assert client.post(f"{API}/auth/logout", json={"refresh_token": tokens["refresh_token"]}).status_code == 204
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_temporary_password_must_be_changed_first(client, db, world):
    make_user(db, "student", "NEW1", must_change=True, program=world.bit, section=world.sec_n)
    tokens = login(client, "NEW1", "student")
    assert tokens["must_change_password"] is True
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    assert client.get(f"{API}/me", headers=headers).status_code == 200  # allowed
    r = client.get(f"{API}/offerings/mine", headers=headers)
    assert r.status_code == 403 and r.json()["detail"] == "Password change required"

    r = client.put(f"{API}/me/password", headers=headers,
                   json={"current_password": PASSWORD, "new_password": "Brand-new-pass-1"})
    assert r.status_code == 200
    new = r.json()
    assert new["must_change_password"] is False
    assert client.get(f"{API}/offerings/mine", headers={"Authorization": f"Bearer {new['access_token']}"}).status_code == 200
    # old refresh token was revoked by the password change
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    # old password no longer works, new one does
    bad = client.post(f"{API}/auth/login", json={"login_id": "NEW1", "password": PASSWORD})
    assert bad.status_code == 401
    login(client, "NEW1", "student", "Brand-new-pass-1")


def test_change_password_rules(client, world):
    headers = auth(client, "S001", "student")
    wrong = client.put(f"{API}/me/password", headers=headers,
                       json={"current_password": "not-it", "new_password": "Another-pass-1"})
    assert wrong.status_code == 400
    same = client.put(f"{API}/me/password", headers=headers,
                      json={"current_password": PASSWORD, "new_password": PASSWORD})
    assert same.status_code == 422
    short = client.put(f"{API}/me/password", headers=headers,
                       json={"current_password": PASSWORD, "new_password": "short"})
    assert short.status_code == 422


def test_password_is_stored_hashed(db, world):
    assert world.student1.password_hash != PASSWORD
    assert world.student1.password_hash.startswith("$argon2")
