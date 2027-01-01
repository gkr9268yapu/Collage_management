"""Stage 10b: the bell list (every notification is saved, newest first, own only, 30 days) and the
switches (phone pop-ups per kind; the bell keeps everything)."""
import json
from datetime import datetime, timedelta

from app.core import push
from app.core.database import utcnow
from app.models import ChatRead, Notification
from app.services import inbox, notify, reminders
from tests.conftest import auth
from tests.test_announcements import send
from tests.test_assignments import clock, hand_in, new  # noqa: F401  (clock: the fixed "now")
from tests.test_grades import end_session
from tests.test_push import phones, s3_in_it_n, sender  # noqa: F401  (fixtures)

API = "/api/v1"


def bell(client, headers, **params) -> dict:
    r = client.get(f"{API}/me/notifications", headers=headers, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def titles(client, headers) -> list[str]:
    return [n["title"] for n in bell(client, headers)["items"]]


def unread(client, headers) -> int:
    return client.get(f"{API}/me/notifications/unread", headers=headers).json()["unread"]


# ---------- what goes into the bell ----------
def test_messages_work_and_grades_are_saved_for_the_bell(client, db, world, phones, sender, s3_in_it_n):
    t1, s1 = phones["T001"], phones["S001"]
    send(client, t1, world.it_n, "Class moved to room 204")
    a = new(client, t1, world.it_n, title="Week 3 essay").json()
    end_session(db, world)
    client.post(f"{API}/offerings/{world.it_n.id}/grades/publish", json={"publish": True}, headers=t1)

    items = bell(client, s1)["items"]
    assert [(n["kind"], n["title"]) for n in items] == [
        ("grades", "Grades published"), ("work", "New assignment in IT101"), ("messages", "IT101 · N")]
    assert items[1]["data"] == {"type": "assignment", "offering_id": str(world.it_n.id), "assignment_id": str(a["id"])}
    assert items[2]["body"] == "teacher T001: Class moved to room 204"
    assert all(n["read"] is False for n in items)
    assert unread(client, s1) == 3
    # the sender doesn't get their own message; another class gets nothing
    assert titles(client, t1) == []
    assert titles(client, phones["S002"]) == []


def test_admin_sees_class_messages_in_the_bell_without_a_pop_up(client, world, phones, sender, admin_headers):
    send(client, phones["T001"], world.it_n, "Hello class")
    assert titles(client, admin_headers) == ["IT101 · N"]
    assert "admin1" not in sender.to()  # no phone pop-up for the admin


def test_bell_works_without_firebase(client, world):
    push.set_sender(push.NoSender())
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    new(client, t1, world.it_n, title="Essay")
    assert titles(client, s1) == ["New assignment in IT101"]
    push.set_sender(None)


def test_teachers_see_hand_ins_in_the_bell_once_and_without_a_pop_up(client, world, phones, sender, clock):
    t1, s1 = phones["T001"], phones["S001"]
    a = new(client, t1, world.it_n, kind="discussion", title="DQ 1.1", questions=["Why?"]).json()
    sender.sent.clear()
    assert hand_in(client, s1, a["id"], "Because").status_code == 200
    items = bell(client, t1)["items"]
    assert [(n["kind"], n["title"], n["body"]) for n in items] == [
        ("submitted", "student S001 submitted DQ 1.1", "IT101 · N DQ")]
    assert items[0]["data"]["assignment_id"] == str(a["id"])
    assert sender.sent == []  # bell only
    hand_in(client, s1, a["id"], "Because, really")  # changing the answer doesn't ring again
    assert len(bell(client, t1)["items"]) == 1
    assert titles(client, phones["T002"]) == []  # not their class

    late = new(client, t1, world.it_n, title="Old essay", due_at="2027-01-19T10:00:00Z").json()
    hand_in(client, s1, late["id"])
    assert bell(client, t1)["items"][0]["body"] == "IT101 · N assignment · late"


def test_reminders_go_into_the_bell(client, db, world, phones, sender):
    new(client, phones["T001"], world.it_n, title="Essay", due_at="2027-01-21T08:00:00Z")
    reminders.send_reminders(db, datetime(2027, 1, 20, 10, 0))
    assert titles(client, phones["S001"])[0] == "Not submitted: Essay"


# ---------- reading ----------
def test_read_one_and_all_and_only_my_own(client, world, phones, sender, s3_in_it_n):
    t1, s1, s3 = phones["T001"], phones["S001"], phones["S003"]
    send(client, t1, world.it_n, "one")
    send(client, t1, world.it_n, "two")
    first, second = bell(client, s1)["items"]
    assert client.post(f"{API}/me/notifications/{first['id']}/read", headers=s1).status_code == 204
    assert [n["read"] for n in bell(client, s1)["items"]] == [True, False] and unread(client, s1) == 1
    # someone else's notification: as if it didn't exist (and it stays unread for them)
    other = bell(client, s3)["items"][0]
    assert client.post(f"{API}/me/notifications/{other['id']}/read", headers=s1).status_code == 404
    assert unread(client, s3) == 2
    assert client.post(f"{API}/me/notifications/read-all", headers=s1).status_code == 204
    assert unread(client, s1) == 0 and unread(client, s3) == 2


def test_pages_newest_first_and_30_days(client, db, world, phones, sender):
    s1 = phones["S001"]
    for i in range(5):
        send(client, phones["T001"], world.it_n, f"message {i}")
    page = bell(client, s1, limit=2)
    assert [n["body"][-1] for n in page["items"]] == ["4", "3"] and page["more"] is True and page["unread"] == 5
    page = bell(client, s1, limit=2, before_id=page["items"][-1]["id"])
    assert [n["body"][-1] for n in page["items"]] == ["2", "1"]
    last = bell(client, s1, limit=2, before_id=page["items"][-1]["id"])
    assert [n["body"][-1] for n in last["items"]] == ["0"] and last["more"] is False

    # older than 30 days: deleted
    oldest = db.get(Notification, last["items"][0]["id"])
    oldest.created_at = utcnow() - timedelta(days=31)
    db.commit()
    assert len(bell(client, s1)["items"]) == 4
    assert inbox.forget_old(db) == 0


# ---------- the switches ----------
def test_switches_stop_pop_ups_but_the_bell_keeps_everything(client, db, world, phones, sender):
    s1 = phones["S001"]
    assert client.get(f"{API}/me/notification-settings", headers=s1).json() == {
        "messages": True, "work": True, "grades": True}
    r = client.put(f"{API}/me/notification-settings", json={"messages": False}, headers=s1)
    assert r.json() == {"messages": False, "work": True, "grades": True}

    send(client, phones["T001"], world.it_n, "Quiz tomorrow")
    assert "S001" not in sender.to()  # no pop-up...
    assert titles(client, s1) == ["IT101 · N"]  # ...but it is in the bell
    sender.sent.clear()
    new(client, phones["T001"], world.it_n, title="Essay")
    assert sender.to() == ["S001"]  # work is still on

    client.put(f"{API}/me/notification-settings", json={"work": False}, headers=s1)
    sender.sent.clear()
    reminders.send_reminders(db, datetime(2027, 1, 21, 8, 0))  # Essay is due 22 Jan 10:00 (in 26 h): not yet
    reminders.send_reminders(db, datetime(2027, 1, 21, 12, 0))  # in 22 h: the reminder
    assert sender.sent == [] and titles(client, s1)[0] == "Not submitted: Essay"


def test_settings_are_per_person_and_checked(client, world, phones):
    client.put(f"{API}/me/notification-settings", json={"grades": False}, headers=phones["S001"])
    assert client.get(f"{API}/me/notification-settings", headers=phones["S002"]).json()["grades"] is True
    for bad in ({"grades": "maybe"}, {"chat": False}):
        assert client.put(f"{API}/me/notification-settings", json=bad, headers=phones["S001"]).status_code == 422


def test_the_bell_needs_a_login(client, world):
    for method, path in [("GET", "/me/notifications"), ("GET", "/me/notifications/unread"),
                         ("POST", "/me/notifications/read-all"), ("GET", "/me/notification-settings")]:
        assert client.request(method, f"{API}{path}").status_code == 401


# ---------- a teacher marks work ----------
def mark(client, headers, sub_id, marks, feedback=None):
    r = client.put(f"{API}/submissions/{sub_id}/grade", json={"marks": marks, "feedback": feedback}, headers=headers)
    assert r.status_code == 200, r.text


def test_the_student_is_told_when_work_is_marked(client, world, phones, sender, clock):
    t1, s1 = phones["T001"], phones["S001"]
    a = new(client, t1, world.it_n, title="Week 3 essay").json()
    sub = hand_in(client, s1, a["id"]).json()
    sender.sent.clear()
    mark(client, t1, sub["id"], 85, "Good")
    assert sender.to() == ["S001"]  # only that student, as a pop-up...
    p = sender.last()
    assert p.title == "Your work was marked: Week 3 essay"
    assert "85" not in p.title + p.body  # never the mark itself
    assert p.data == {"type": "marked", "offering_id": str(world.it_n.id), "assignment_id": str(a["id"])}
    items = bell(client, s1)["items"]  # ...and in the bell
    assert (items[0]["kind"], items[0]["title"]) == ("grades", "Your work was marked: Week 3 essay")

    sender.sent.clear()
    mark(client, t1, sub["id"], 85, "Good")  # saved again, nothing changed: no new message
    assert sender.sent == []
    mark(client, t1, sub["id"], 90, "Good")  # the mark changed: told again
    assert sender.to() == ["S001"]
    assert len([n for n in bell(client, s1)["items"] if n["title"].startswith("Your work was marked")]) == 2


def test_marking_work_handed_in_outside_the_app_tells_the_student(client, world, phones, sender, clock):
    t1 = phones["T001"]
    a = new(client, t1, world.it_n, kind="discussion", title="DQ 2.1", questions=["Why?"]).json()
    sender.sent.clear()
    r = client.put(f"{API}/assignments/{a['id']}/students/{world.student1.id}/grade", json={"marks": 7}, headers=t1)
    assert r.status_code == 200, r.text
    assert sender.to() == ["S001"] and sender.last().body == "IT101 · N DQ · open it to see your mark and feedback"


def test_the_grades_switch_stops_the_marked_pop_up_not_the_bell(client, world, phones, sender, clock):
    t1, s1 = phones["T001"], phones["S001"]
    client.put(f"{API}/me/notification-settings", json={"grades": False}, headers=s1)
    a = new(client, t1, world.it_n, title="Essay").json()
    sub = hand_in(client, s1, a["id"]).json()
    sender.sent.clear()
    mark(client, t1, sub["id"], 50)
    assert sender.sent == []
    assert bell(client, s1)["items"][0]["title"] == "Your work was marked: Essay"


# ---------- reading the chat itself ----------
def read_chat(client, headers, offering, message_id: int) -> None:
    r = client.post(f"{API}/offerings/{offering.id}/messages/read", json={"last_message_id": message_id}, headers=headers)
    assert r.status_code == 204, r.text


def test_reading_a_chat_clears_its_notifications_only_for_me(client, db, world, phones, sender, s3_in_it_n, admin_headers):
    t1, s1, s3 = phones["T001"], phones["S001"], phones["S003"]
    first = send(client, t1, world.it_n, "One").json()["id"]
    second = send(client, t1, world.it_n, "Two").json()["id"]
    new(client, t1, world.it_n, title="Essay")
    send(client, phones["T002"], world.py_m, "Another class")
    assert (unread(client, s1), unread(client, admin_headers)) == (3, 3)

    read_chat(client, s1, world.it_n, first)
    assert [(n["title"], n["read"]) for n in bell(client, s1)["items"]] == [
        ("New assignment in IT101", False), ("IT101 · N", False), ("IT101 · N", True)]  # "Two" was not seen yet
    read_chat(client, s1, world.it_n, second)
    assert unread(client, s1) == 1  # the assignment stays
    assert unread(client, s3) == 3  # a classmate keeps their own
    read_chat(client, admin_headers, world.it_n, second)
    assert unread(client, admin_headers) == 1  # the other class stays


def test_a_notification_from_before_this_change_is_cleared_too(client, db, world, phones, sender):
    m = send(client, phones["T001"], world.it_n, "Old").json()["id"]
    db.query(Notification).update({"data": f'{{"type": "chat", "offering_id": "{world.it_n.id}"}}'})
    db.commit()
    read_chat(client, phones["S001"], world.it_n, m)
    assert unread(client, phones["S001"]) == 0


def test_a_message_read_before_the_bell_got_it_does_not_stay_new(client, db, world, phones, sender):
    m = send(client, phones["T001"], world.it_n, "Quick").json()["id"]
    db.add(ChatRead(user_id=world.student1.id, class_offering_id=world.it_n.id, last_read_message_id=m + 1))
    db.commit()
    assert send(client, phones["T001"], world.it_n, "Quicker").json()["id"] == m + 1
    assert [n["read"] for n in bell(client, phones["S001"])["items"]] == [True, True]


# ---------- opening the page itself ----------
def opened(client, headers, page: str, *ids: int) -> int:
    r = client.post(f"{API}/me/notifications/opened", json={"page": page, "ids": list(ids) or None}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["unread"] == unread(client, headers)
    return r.json()["unread"]


def put(db, user, *data: dict) -> None:
    for d in data:
        db.add(Notification(user_id=user.id, kind=notify.KIND_FOR_TYPE[d["type"]], title="x", body="x", data=json.dumps(d)))
    db.commit()


def test_every_page_clears_the_notifications_that_lead_to_it(client, db, world):
    s1, s2 = auth(client, "S001", "student"), auth(client, "S002", "student")
    work = [{"type": t, "offering_id": "7", "assignment_id": "30"} for t in ("assignment", "marked", "given_back", "submitted")]
    rest = [{"type": "assignment", "offering_id": "7", "assignment_id": "31"}, {"type": "grades", "offering_id": "7"},
            {"type": "resource", "offering_id": "7"}, {"type": "my_request", "request_id": "5"},
            {"type": "request", "request_id": "6"}, {"type": "approval", "request_id": "5"},
            {"type": "break_ends", "student_id": "7"}, {"type": "chat", "offering_id": "7", "message_id": "1"}]
    for person in (world.student1, world.student2):
        put(db, person, *work, *rest)
    assert opened(client, s1, "work", 30) == 8  # all four of this work, not the other work
    assert opened(client, s1, "work", 7) == 8  # 7 is a class here, not a work
    assert opened(client, s1, "grades", 8) == 8  # another class
    assert opened(client, s1, "grades", 8, 7) == 7
    assert opened(client, s1, "resources", 7) == 6
    assert opened(client, s1, "requests", 6) == 5  # one request
    assert opened(client, s1, "requests") == 4  # the list shows all of them
    assert opened(client, s1, "approvals", 5) == 3
    assert opened(client, s1, "student", 7) == 2  # left: the other work and the message
    assert unread(client, s2) == 12  # somebody else's stay new


def test_every_kind_of_notification_has_a_page(client):
    """A new kind without a page would stay new for ever when its page is opened directly.
    Chats and notices know by themselves what was opened."""
    assert {t for types, _ in inbox.PAGES.values() for t in types} | {"chat", "notice", "class_notice"} == set(notify.KIND_FOR_TYPE)


def test_only_known_pages(client, world):
    s1 = auth(client, "S001", "student")
    assert client.post(f"{API}/me/notifications/opened", json={"page": "chat"}, headers=s1).status_code == 422
    assert client.post(f"{API}/me/notifications/opened", json={"page": "work"}).status_code == 401


def test_real_work_opened_directly(client, db, world, phones, sender):
    """The real data of a notification fits the page: new work, and a hand-in for the teacher."""
    t1, s1 = phones["T001"], phones["S001"]
    a = new(client, t1, world.it_n, title="Essay").json()
    assert unread(client, s1) == 1 and opened(client, s1, "work", a["id"]) == 0
    assert hand_in(client, s1, a["id"], "Done").status_code == 200
    assert unread(client, t1) == 1 and opened(client, t1, "work", a["id"]) == 0
