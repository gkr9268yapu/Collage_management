"""The picture of a document in a message: the first page of a PDF, made once, only for people who may open the file."""
import io
import subprocess
from datetime import datetime

import pytest
from fpdf import FPDF
from PIL import Image

from app.core.config import get_settings
from app.models import StoredFile
from app.services import announcements, assignments, files, previews
from tests.conftest import auth

API = "/api/v1"


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    for svc in (announcements, assignments):
        monkeypatch.setattr(svc, "now", lambda: datetime(2027, 1, 20, 10, 0))
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    return tmp_path


@pytest.fixture
def t1(client, world):
    return auth(client, "T001", "teacher")


def pdf(pages: int = 1, size=(210, 297), **secret) -> bytes:
    doc = FPDF(format=size)
    if secret:
        doc.set_encryption(owner_password="owner", **secret)
    for n in range(pages):
        doc.add_page()
        doc.set_font("Helvetica", size=30)
        doc.cell(text=f"Page {n + 1}")
    return bytes(doc.output())


def send(client, who, offering, name: str, data: bytes) -> str:
    r = client.post(f"{API}/offerings/{offering.id}/messages", headers=who, files={"file": (name, data)})
    assert r.status_code == 201, r.text
    return f"{API}/files/{r.json()['file']['id']}/preview"


def test_the_first_page_as_a_small_picture(client, world, t1):
    r = client.get(send(client, t1, world.it_n, "notes.pdf", pdf(3)), headers=t1)
    assert (r.status_code, r.headers["content-type"], r.headers["x-pages"]) == (200, "image/jpeg", "3")
    assert "private" in r.headers["cache-control"]
    picture = Image.open(io.BytesIO(r.content))
    assert 478 <= picture.width <= 481 and 670 <= picture.height <= 681
    assert picture.convert("L").getextrema()[0] < 100  # there is writing on it, not an empty sheet


@pytest.mark.parametrize(("size", "shape"), [((338, 190), (480, 270)), ((80, 1000), (54, 680))])  # a slide, a long receipt
def test_every_shape_of_page_stays_small(client, world, t1, size, shape):
    r = client.get(send(client, t1, world.it_n, "a.pdf", pdf(size=size)), headers=t1)
    found = Image.open(io.BytesIO(r.content)).size
    assert all(abs(a - b) <= 2 for a, b in zip(found, shape, strict=True)), found


def test_only_people_who_may_open_the_file(client, world, t1, admin_headers):
    url = send(client, t1, world.it_n, "notes.pdf", pdf())
    assert client.get(url, headers=auth(client, "S001", "student")).status_code == 200
    assert client.get(url, headers=admin_headers).status_code == 200
    assert client.get(url, headers=auth(client, "S002", "student")).status_code == 403
    assert client.get(url, headers=auth(client, "T002", "teacher")).status_code == 403
    assert client.get(url).status_code == 401
    assert client.get(f"{API}/files/999999/preview", headers=t1).status_code == 404


def test_it_is_made_only_once(client, world, t1, monkeypatch):
    url = send(client, t1, world.it_n, "notes.pdf", pdf())
    first = client.get(url, headers=t1).content
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("made again"))
    assert client.get(url, headers=t1).content == first


@pytest.mark.parametrize("data", [b"%PDF-1.7 not a real one", pdf(user_password="secret")])
def test_a_broken_or_locked_pdf_has_no_preview_but_still_opens(client, world, t1, monkeypatch, data):
    url = send(client, t1, world.it_n, "notes.pdf", data)
    assert client.get(url, headers=t1).status_code == 404
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("tried again"))
    assert client.get(url, headers=t1).status_code == 404
    assert client.get(url.removesuffix("/preview"), headers=t1).content == data


def test_a_pdf_that_takes_too_long_is_stopped(client, world, t1, monkeypatch):
    monkeypatch.setattr(previews, "SECONDS", 0.001)
    assert client.get(send(client, t1, world.it_n, "slow.pdf", pdf()), headers=t1).status_code == 404


def test_other_files_have_no_preview(client, world, t1):
    assert client.get(send(client, t1, world.it_n, "list.txt", b"one\ntwo"), headers=t1).status_code == 404


def test_the_picture_goes_with_the_file(client, db, world, t1, folder):
    url = send(client, t1, world.it_n, "notes.pdf", pdf())
    client.get(url, headers=t1)
    assert len([p for p in folder.rglob("*") if p.is_file()]) == 2
    message = client.get(f"{API}/offerings/{world.it_n.id}/messages", headers=t1).json()["messages"][-1]
    assert client.delete(f"{API}/messages/{message['id']}", headers=t1).status_code < 300
    db.query(StoredFile).update({"unused_since": datetime(2020, 1, 1)})
    db.commit()
    assert files.forget_old(db) == 1
    assert not [p for p in folder.rglob("*") if p.is_file()]
