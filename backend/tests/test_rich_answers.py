"""Answers with formatting (like Word): what is kept, what is refused, who gets it back."""
import io
import json
import zipfile
from pathlib import Path

import pytest

from app.services.rich_text import BadFormat, clean
from app.services.word_file import NotWord, read_docx
from tests.conftest import auth
from tests.test_assignments import API, clock, new, two_students  # noqa: F401 (fixtures)


def post(client, headers, aid, pieces, text="ignored"):
    return client.post(f"{API}/assignments/{aid}/submission", headers=headers,
                       data={"answer_text": text, "answer_format": pieces if isinstance(pieces, str) else json.dumps(pieces)})


ESSAY = [
    {"insert": "My view", "attributes": {"bold": True, "size": 14, "font": "Times New Roman"}},
    {"insert": "\n", "attributes": {"align": "center"}},
    {"insert": "नेपाल point"},
    {"insert": "\n", "attributes": {"list": "bullet", "indent": 1}},
    {"insert": "Smith, J. (2020)."},
    {"insert": "\n", "attributes": {"line-height": 2.0, "hanging": True}},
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


def test_colours_and_small_letters():
    plain, kept = clean(json.dumps([
        {"insert": "2", "attributes": {"script": "sub", "color": "#FF0000", "background": "red", "size": 10.5}},
        {"insert": "\n", "attributes": {"first-line": True, "line-height": 1.08}}]))
    assert json.loads(kept) == [{"insert": "2", "attributes": {"script": "sub", "color": "#FF0000", "size": 10.5}},
                                {"insert": "\n", "attributes": {"first-line": True, "line-height": 1.08}}]


# ---------- "Open Word file" ----------
WORD = Path(__file__).parent / "data" / "word_apa.docx"  # made with Microsoft Word
TNR = "Times New Roman"


def test_a_real_word_file_keeps_its_format():
    pieces = json.loads(clean(json.dumps(read_docx(WORD.read_bytes())))[1])
    lines, words = [], []
    for p in pieces:
        if p["insert"] == "\n":
            lines.append((words, p.get("attributes", {})))
            words = []
        else:
            words.append((p["insert"], p.get("attributes", {})))
    got = [("".join(w for w, _ in ws), a) for ws, a in lines]
    double = {"line-height": 2.0}
    assert [(t[:14], a) for t, a in got] == [
        ("Impact of ICT ", double | {"align": "center"}),
        ("Technology cha", double | {"first-line": True}),
        ("First point", double | {"list": "bullet"}), ("Second point", double | {"list": "bullet"}),
        ("Number one", double | {"list": "ordered"}), ("Number two", double | {"list": "ordered"}),
        ("Red Calibri 11", {}), ("H2O is water", double), ("A Word heading", double),
        ("Smith, J. (202", double | {"hanging": True}),
    ]
    assert lines[0][0] == [("Impact of ICT in Nepal", {"bold": True, "font": TNR})]
    assert ("Smith", {"italic": True, "font": TNR}) in lines[1][0]
    assert lines[6][0] == [("Red Calibri 11 single", {"size": 11, "font": "Calibri", "color": "#FF0000"})]
    assert ("2", {"font": TNR, "script": "sub"}) in lines[7][0]
    assert lines[8][0][0][1]["size"] == 20  # the heading's own style


def docx(body: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/'
                   f'2006/main"><w:body>{body}</w:body></w:document>')
    return out.getvalue()


def test_tab_table_deleted_text_and_line_break():
    r = "<w:r><w:t>{}</w:t></w:r>"
    pieces = read_docx(docx(
        "<w:p><w:r><w:tab/><w:t>Typed</w:t><w:br/><w:t>next</w:t></w:r><w:del><w:r><w:delText>no</w:delText></w:r>"
        "</w:del></w:p><w:tbl><w:tr><w:tc><w:p>" + r.format("a") + "</w:p></w:tc><w:tc><w:p>" + r.format("b")
        + "</w:p></w:tc></w:tr></w:tbl><w:p/>"))
    assert clean(json.dumps(pieces))[0] == "Typed\nnext\na   b"
    assert [p["attributes"] for p in pieces if p["insert"] == "\n" and p.get("attributes")] == [{"first-line": True}] * 2


def test_files_that_are_not_word():
    for bad in (b"hello", docx("")[:50], WORD.read_bytes()[:3000]):
        with pytest.raises(NotWord):
            read_docx(bad)
    with pytest.raises(NotWord):
        read_docx(docx("<!DOCTYPE x>"))


def test_open_word_file_in_the_answer_box(client, two_students):
    w = two_students
    t1, s1, s2 = auth(client, "T001", "teacher"), auth(client, "S001", "student"), auth(client, "S002", "student")
    dq = new(client, t1, w.it_n, kind="discussion", title="DQ 1").json()

    def send(headers, name="essay.docx", data=WORD.read_bytes()):
        return client.post(f"{API}/assignments/{dq['id']}/word-text", headers=headers, files={"file": (name, data)})

    r = send(s1)
    assert r.status_code == 200 and r.json()[0]["insert"] == "Impact of ICT in Nepal"
    assert client.get(f"{API}/assignments/{dq['id']}/submission/mine", headers=s1).json() is None  # nothing saved
    assert post(client, s1, dq["id"], r.json()).json()["answer_format"] == r.json()  # and it can be handed in
    assert send(s2).status_code == 403 and send(t1).status_code == 403
    assert send(s1, "old.doc", b"\xd0\xcf").json()["detail"].startswith("This is an old .doc file")
    assert send(s1, data=b"nope").status_code == 422
    assert send(s1, data=docx("<w:p/>")).status_code == 422
    assert send(s1, data=b"x" * (10 * 1024 * 1024 + 1)).status_code == 413
