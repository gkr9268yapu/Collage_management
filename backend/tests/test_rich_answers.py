"""Answers with formatting (like Word): what is kept, what is refused, who gets it back."""
import json

import pytest

from app.services.rich_text import BadFormat, clean
from tests.conftest import auth
from tests.test_assignments import API, clock, new, two_students  # noqa: F401 (fixtures)


def post(client, headers, aid, pieces, text="ignored"):
    return client.post(f"{API}/assignments/{aid}/submission", headers=headers,
                       data={"answer_text": text, "answer_format": pieces if isinstance(pieces, str) else json.dumps(pieces)})


ESSAY = [
    {"insert": "My view", "attributes": {"bold": True, "size": 14, "font": "Serif"}},
    {"insert": "\n", "attributes": {"align": "center"}},
    {"insert": "नेपाल point"},
    {"insert": "\n", "attributes": {"list": "bullet", "indent": 1}},
    {"insert": "Smith, J. (2020)."},
    {"insert": "\n", "attributes": {"hanging": True, "line-height": 2.0}},
]


def test_a_formatted_dq_answer_is_seen_by_the_class_and_the_teacher(client, two_students):
    w = two_students
    t1, s1, s2 = auth(client, "T001", "teacher"), auth(client, "S001", "student"), auth(client, "S003", "student")
    dq = new(client, t1, w.it_n, kind="discussion", title="DQ 1").json()
    r = post(client, s1, dq["id"], ESSAY)
    assert r.status_code == 200, r.text
    assert r.json()["answer_format"] == ESSAY
    assert r.json()["answer_text"] == "My view\nनेपाल point\nSmith, J. (2020)."  # made from the format, not the text sent
    url = f"{API}/assignments/{dq['id']}/discussion"
    assert client.get(url, headers=s2).status_code == 403  # still: post your own answer first
    r = client.post(f"{API}/assignments/{dq['id']}/submission", headers=s2, data={"answer_text": "Plain words"})
    assert (r.json()["answer_text"], r.json()["answer_format"]) == ("Plain words", None)
    for headers in (s2, t1):
        assert [p["answer_format"] for p in client.get(url, headers=headers).json()] == [ESSAY, None]
    # changed to plain text later: the old formatting is gone too
    r = client.post(f"{API}/assignments/{dq['id']}/submission", headers=s1, data={"answer_text": "Shorter"})
    assert (r.json()["answer_text"], r.json()["answer_format"]) == ("Shorter", None)


def test_bad_or_empty_formatting_is_refused(client, two_students):
    w = two_students
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    dq = new(client, t1, w.it_n, kind="discussion", title="DQ 1").json()
    for bad in ("not json", '{"insert": "x"}', '[{"insert": {"image": "http://x"}}]', '["x"]', '[{"insert": "  \\n"}]'):
        assert post(client, s1, dq["id"], bad).status_code == 422, bad
    assert post(client, s1, dq["id"], [{"insert": "x" * 50001}]).status_code == 422


def test_a_long_nepali_answer_fits(client, two_students):
    w = two_students
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    dq = new(client, t1, w.it_n, kind="discussion", title="DQ 1").json()
    r = post(client, s1, dq["id"], [{"insert": "क" * 49000, "attributes": {"bold": True}}, {"insert": "\n"}])
    assert r.status_code == 200 and len(r.json()["answer_text"]) == 49000


def test_only_known_settings_are_kept():
    plain, kept = clean(json.dumps([
        {"insert": "a", "attributes": {"bold": "yes", "color": "#fff", "size": 500, "font": "Evil", "italic": True}},
        {"insert": "link", "attributes": {"link": "javascript:alert(1)"}},
        {"insert": "ok", "attributes": {"link": "https://example.com", "list": "bullet"}},
        {"insert": "\n", "attributes": {"list": "checked", "indent": 99, "align": "right", "size": 12}},
    ]))
    assert plain == "alinkok"
    assert json.loads(kept) == [
        {"insert": "a", "attributes": {"italic": True}}, {"insert": "link"},
        {"insert": "ok", "attributes": {"link": "https://example.com"}},
        {"insert": "\n", "attributes": {"align": "right"}},
    ]


def test_line_breaks_and_plain_text():
    assert clean('[{"insert": "a\\r\\nb"}]') == ("a\nb", None)  # nothing formatted: saved as plain
    assert json.loads(clean('[{"insert": "a", "attributes": {"bold": true}}]')[1])[-1] == {"insert": "\n"}
    with pytest.raises(BadFormat):
        clean("[" * 100000)
