"""Stage 8c: push notifications. Who gets which notification, what it says, and phones coming and going.
Firebase is replaced by FakeSender, which only records what would be sent."""
from datetime import datetime

import pytest
from sqlalchemy import select

from app.core import push
from app.models import DeviceToken, Enrollment
from app.services import notify
from tests.conftest import auth, login
from tests.test_announcements import poll, send
from tests.test_assignments import clock, new  # noqa: F401  (clock: the assignment rules' fixed "now")
from tests.test_grades import end_session

API = "/api/v1"


class FakeSender:
    enabled = True

    def __init__(self):
        self.sent: list[tuple[str, push.Push]] = []
        self.gone: set[str] = set()

    def send(self, token, p):
        self.sent.append((token, p))
        return push.GONE if token in self.gone else push.OK

    def to(self) -> list[str]:
        """Whose phones got something (token = 'phone-<login id>')."""
        return sorted(t.removeprefix("phone-") for t, _ in self.sent)

    def last(self) -> push.Push:
        return self.sent[-1][1]


@pytest.fixture
def sender(session_factory, monkeypatch):
    fake = FakeSender()
    push.set_sender(fake)
    monkeypatch.setattr(notify, "session_factory", session_factory)
    yield fake
    push.set_sender(None)


@pytest.fixture
def phones(client, world, sender):
    """Everyone has the app open on one phone; returns their login headers."""
    people = {"T001": "teacher", "T002": "teacher", "S001": "student", "S002": "student", "S003": "student"}
    headers = {}
    for login_id, role in people.items():
        headers[login_id] = auth(client, login_id, role)
        r = client.post(f"{API}/me/devices", json={"token": f"phone-{login_id}"}, headers=headers[login_id])
        assert r.status_code == 204, r.text
    return headers


@pytest.fixture
def s3_in_it_n(db, world):
    db.add(Enrollment(class_offering_id=world.it_n.id, student_id=world.student3.id))
    db.commit()


# ---------- chat ----------
def test_every_message_goes_to_the_class_except_the_sender(client, world, phones, sender, s3_in_it_n):
    m = send(client, phones["S001"], world.it_n, "Is the quiz tomorrow?").json()
    assert sender.to() == ["S003", "T001"]  # not S001 (sender), not T002 / S002 (another class)
    p = sender.last()
    assert (p.title, p.body) == ("IT101 · N", "student S001: Is the quiz tomorrow?")
    assert p.data == {"type": "chat", "offering_id": str(world.it_n.id), "message_id": str(m["id"])}
    assert p.group == f"chat-{world.it_n.id}"

    sender.sent.clear()
    send(client, phones["T001"], world.it_n, "Yes, at 10. " + "Bring your notes and a pen. " * 5)
    assert sender.to() == ["S001", "S003"]
    assert len(sender.last().body) == notify.PREVIEW and sender.last().body.endswith("…")  # short preview


def test_photos_files_and_polls_say_what_they_are(client, world, phones, sender):
    send(client, phones["T001"], world.it_n, file=("board.jpg", b"\xff\xd8\xffjpg", "image/jpeg"))
    assert sender.last().body.endswith(": 📷 Photo")
    send(client, phones["T001"], world.it_n, "Read chapter 2", file=("notes.pdf", b"%PDF-1", "application/pdf"))
    assert sender.last().body.endswith(": 📎 notes.pdf: Read chapter 2")
    poll(client, phones["T001"], world.it_n)
    assert sender.last().body.endswith(": 📊 Poll: Extra class on Saturday?")
    assert sender.to() == ["S001", "S001", "S001"]


def test_inactive_and_dropped_people_get_nothing(client, db, world, phones, sender, s3_in_it_n, admin_headers):
    client.patch(f"{API}/admin/users/{world.student3.id}/active", json={"is_active": False}, headers=admin_headers)
    db.execute(Enrollment.__table__.update().where(Enrollment.student_id == world.student1.id).values(status="dropped"))
    db.commit()
    send(client, phones["T001"], world.it_n, "Hello")
    assert sender.sent == []


# ---------- assignments, DQs and grades ----------
def test_students_hear_about_work_when_it_is_published(client, world, phones, sender, s3_in_it_n):
    a = new(client, phones["T001"], world.it_n).json()
    assert sender.to() == ["S001", "S003"]  # students only; the teacher made it
    p = sender.last()
    assert (p.title, p.body) == ("New assignment in IT101", "Week 3 essay · due in 2 days")
    assert p.data == {"type": "assignment", "offering_id": str(world.it_n.id), "assignment_id": str(a["id"])}

    sender.sent.clear()
    draft = new(client, phones["T001"], world.it_n, kind="discussion", title="DQ 1", publish=False).json()
    assert sender.sent == []  # drafts are silent
    client.post(f"{API}/assignments/{draft['id']}/publish", json={"publish": True}, headers=phones["T001"])
    assert sender.last().title == "New DQ in IT101" and len(sender.sent) == 2
    client.post(f"{API}/assignments/{draft['id']}/publish", json={"publish": True}, headers=phones["T001"])
    assert len(sender.sent) == 2  # already published: no second push


def test_planned_sessions_stay_silent(client, world, phones, sender, admin_headers):
    new(client, admin_headers, world.it_n_planned, due_at="2027-03-10T10:00:00Z")
    assert sender.sent == []


def test_grades_published(client, db, world, phones, sender):
    end_session(db, world)
    client.post(f"{API}/offerings/{world.it_n.id}/grades/publish", json={"publish": True}, headers=phones["T001"])
    assert sender.to() == ["S001"]
    assert sender.last().title == "Grades published" and sender.last().body.startswith("IT101 · N ")
    assert not any(ch.isdigit() for ch in sender.last().body.removeprefix("IT101"))  # never any marks
    client.post(f"{API}/offerings/{world.it_n.id}/grades/publish", json={"publish": True}, headers=phones["T001"])
    assert len(sender.sent) == 1


# ---------- phones ----------
def tokens(db) -> dict[str, int]:
    db.rollback()
    return {d.token: d.user_id for d in db.scalars(select(DeviceToken))}


def test_a_shared_phone_follows_the_last_login(client, db, world, phones):
    client.post(f"{API}/me/devices", json={"token": "phone-S001"}, headers=phones["S003"])
    assert tokens(db)["phone-S001"] == world.student3.id


def test_logout_stops_notifications_on_that_phone(client, db, world, sender):
    tokens_ = login(client, "S001", "student")
    h = {"Authorization": f"Bearer {tokens_['access_token']}"}
    client.post(f"{API}/me/devices", json={"token": "phone-S001"}, headers=h)
    # a made-up refresh token can't remove someone's phone
    client.post(f"{API}/auth/logout", json={"refresh_token": "nope", "device_token": "phone-S001"})
    assert "phone-S001" in tokens(db)
    r = client.post(f"{API}/auth/logout", json={"refresh_token": tokens_["refresh_token"], "device_token": "phone-S001"})
    assert r.status_code == 204
    assert "phone-S001" not in tokens(db)


def test_reset_password_and_deactivation_remove_phones(client, db, world, phones, admin_headers):
    client.post(f"{API}/admin/users/{world.student1.id}/reset-password", headers=admin_headers)
    client.patch(f"{API}/admin/users/{world.teacher2.id}/active", json={"is_active": False}, headers=admin_headers)
    assert sorted(tokens(db)) == ["phone-S002", "phone-S003", "phone-T001"]


def test_phones_firebase_no_longer_knows_are_forgotten(client, db, world, phones, sender):
    sender.gone.add("phone-S001")  # the app was uninstalled
    send(client, phones["T001"], world.it_n, "Hello")
    assert "phone-S001" not in tokens(db)


def test_without_firebase_nothing_is_sent_and_nothing_breaks(client, world, phones):
    push.set_sender(push.NoSender())
    assert send(client, phones["T001"], world.it_n, "Hello").status_code == 201


def test_device_token_checks(client, world):
    h = auth(client, "S001", "student")
    assert client.post(f"{API}/me/devices", json={"token": "short"}, headers=h).status_code == 422
    assert client.post(f"{API}/me/devices", json={"token": "x" * 513}, headers=h).status_code == 422
    assert client.post(f"{API}/me/devices", json={"token": "phone-ok-1", "platform": "nokia"},
                       headers=h).status_code == 422


@pytest.mark.parametrize(("minutes", "text"), [(5, "5 min"), (59, "59 min"), (60, "1 h"), (6 * 60 + 20, "6 h"),
                                                (47 * 60, "47 h"), (49 * 60, "2 days"), (-10, "0 min")])
def test_time_left(minutes, text):
    start = datetime(2027, 1, 20, 10, 0)
    from datetime import timedelta
    assert notify.time_left(start + timedelta(minutes=minutes), start) == text


# ---------- due soon: banner and reminders ----------
from app.models import ReminderSent  # noqa: E402
from app.services import reminders  # noqa: E402
from tests.test_assignments import hand_in  # noqa: E402


def due_list(client, headers):
    r = client.get(f"{API}/me/due-soon", headers=headers)
    assert r.status_code == 200, r.text
    return [(d["title"], d["stage"]) for d in r.json()]


def test_due_soon_banner(client, world, phones, s3_in_it_n, clock):
    t1, s1, s3 = phones["T001"], phones["S001"], phones["S003"]
    a = new(client, t1, world.it_n, title="Essay", due_at="2027-01-21T08:00:00Z").json()  # in 22 h
    new(client, t1, world.it_n, title="Later", due_at="2027-01-21T12:00:00Z")  # in 26 h
    new(client, t1, world.it_n, title="Draft", due_at="2027-01-21T08:00:00Z", publish=False)
    assert due_list(client, s1) == [("Essay", "due")]
    hand_in(client, s1, a["id"])
    assert due_list(client, s1) == []  # handed in
    assert due_list(client, s3) == [("Essay", "due")]

    from datetime import datetime as dt
    clock.now = dt(2027, 1, 23, 9, 0)  # past due; the end date (due + 3 days) is in 23 h
    # Essay closes 24 Jan 08:00 (in 23 h); Later closes 24 Jan 12:00 (in 27 h): only Essay
    assert due_list(client, s3) == [("Essay", "end")]
    assert client.get(f"{API}/me/due-soon", headers=t1).status_code == 403


def test_reminders_are_sent_once_per_stage(client, db, world, phones, sender, s3_in_it_n, clock):
    from datetime import datetime as dt
    a = new(client, phones["T001"], world.it_n, title="Essay", due_at="2027-01-22T08:00:00Z").json()  # in 46 h
    hand_in(client, phones["S001"], a["id"])
    sender.sent.clear()

    clock.now = dt(2027, 1, 20, 10, 0)
    assert reminders.send_reminders(db, clock.now) == 0  # not within 24 h yet
    clock.now = dt(2027, 1, 21, 10, 0)  # due in 22 h
    assert reminders.send_reminders(db, clock.now) == 1
    assert sender.to() == ["S003"]  # S001 already handed in
    p = sender.last()
    assert (p.title, p.body) == ("Not submitted: Essay", "IT101 assignment · due in 22 h")
    assert p.data["assignment_id"] == str(a["id"])
    assert reminders.send_reminders(db, dt(2027, 1, 21, 20, 0)) == 0  # never twice

    clock.now = dt(2027, 1, 24, 12, 0)  # late; closes 25 Jan 08:00 = in 20 h
    assert reminders.send_reminders(db, clock.now) == 1
    assert (sender.last().title, sender.last().body) == ("Last chance: Essay",
                                                          "IT101 assignment · closes in 20 h (late cut applies)")
    assert reminders.send_reminders(db, clock.now) == 0
    db.rollback()
    assert sorted(r.kind for r in db.scalars(select(ReminderSent))) == ["due", "end"]


def test_without_firebase_reminders_go_only_into_the_bell(client, db, world, phones, clock):
    from datetime import datetime as dt
    new(client, phones["T001"], world.it_n, title="Essay", due_at="2027-01-21T08:00:00Z")
    push.set_sender(push.NoSender())
    assert reminders.send_reminders(db, dt(2027, 1, 20, 10, 0)) == 1  # Stage 10b: the bell list
    assert len(db.scalars(select(ReminderSent)).all()) == 1  # not again later
    items = client.get(f"{API}/me/notifications", headers=phones["S001"]).json()["items"]
    assert items[0]["title"] == "Not submitted: Essay"
