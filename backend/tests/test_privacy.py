"""Stage 8d: the public privacy policy page (https://<college domain>/privacy) and its contact."""
import json

from app.core.college import load_config
from app.models import CollegeInfo
from app.services.college_setup import apply_config
from tests.test_college import GOOD, write


def test_privacy_page_is_public_and_names_the_college_and_its_email(client, db, tmp_path):
    done = apply_config(db, load_config(write(tmp_path, GOOD))[0])
    db.commit()
    assert "Privacy contact set to office@sunrise.edu.np" in done

    r = client.get("/privacy")  # no login
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = r.text
    assert "Sunrise College is responsible for your data" in page
    assert '<a href="mailto:office@sunrise.edu.np">office@sunrise.edu.np</a>' in page
    assert "not sold" in page and "marks are never included" in page
    assert "<script" not in page  # a plain page: no scripts or trackers


def test_privacy_contact_can_change_later(db, tmp_path):
    apply_config(db, load_config(write(tmp_path, GOOD))[0])
    data = json.loads(json.dumps(GOOD))
    data["college"]["privacy_email"] = "privacy@sunrise.edu.np"
    assert "Privacy contact set to privacy@sunrise.edu.np" in apply_config(db, load_config(write(tmp_path, data))[0])
    assert db.get(CollegeInfo, 1).privacy_email == "privacy@sunrise.edu.np"


def test_names_are_escaped_and_a_missing_email_says_ask_the_office(client, db, tmp_path):
    data = json.loads(json.dumps(GOOD))
    data["college"]["name"] = "Sun <b>rise</b> College"
    del data["college"]["privacy_email"]
    apply_config(db, load_config(write(tmp_path, data))[0])
    db.commit()
    page = client.get("/privacy").text
    assert "Sun &lt;b&gt;rise&lt;/b&gt; College" in page and "<b>rise</b>" not in page
    assert "please ask the college office" in page


def test_privacy_page_before_setup(client):
    assert "the college is responsible for your data" in client.get("/privacy").text
