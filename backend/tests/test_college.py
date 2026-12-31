"""Stage 8b: the college config file, the setup that puts it in the database, and GET /college."""
import json

import pytest
from sqlalchemy import select

from app.core.college import ConfigError, load_config
from app.models import CollegeInfo, GradeScale, Program, Section, Setting, Subject
from app.services.college_setup import apply_config

GOOD = {
    "college": {"name": "Sunrise College", "short_name": "SRC", "app_id": "np.edu.sunrise.app", "color": "#aa3300",
                "privacy_email": "office@sunrise.edu.np"},
    "server": {"api_address": "https://api.sunrise.edu.np", "database": "sunrise"},
    "rules": {"attendance_max_marks": 50, "lp_weight": 0.5, "dq_per_week_min": 1, "dq_per_week_max": 2},
    "letter_grades": [{"letter": "P", "min_percent": 50, "points": 1}, {"letter": "F", "min_percent": 0, "points": 0}],
    "programs": [{"code": "bca", "name": "Bachelor of Computer Applications", "sections": ["a", "B"],
                  "subjects": [{"code": "ca101", "name": "Programming", "credits": 3}]}],
    "import_columns": {"student_no": ["Symbol Number"]},
}


def write(tmp_path, data) -> str:
    p = tmp_path / "college.json"
    p.write_text(json.dumps(data) if isinstance(data, dict) else data, encoding="utf-8")
    return str(p)


def with_change(path: str, value):
    """A copy of GOOD with one value changed, e.g. with_change('college.color', 'red')."""
    data = json.loads(json.dumps(GOOD))
    *parents, last = path.split(".")
    node = data
    for key in parents:
        node = node[key]
    node[last] = value
    return data


def test_good_file_is_read(tmp_path):
    config, folder = load_config(write(tmp_path, GOOD))
    assert config.college.color == "#AA3300"
    assert [x.letter for x in config.letter_grades] == ["P", "F"]  # highest first
    assert folder == tmp_path


def test_only_the_college_part_is_needed(tmp_path):
    config, _ = load_config(write(tmp_path, {"college": GOOD["college"]}))
    assert [x.letter for x in config.letter_grades] == ["A", "B", "C", "D", "F"]
    assert config.rules == {} and config.server.api_address == "http://10.0.2.2:8000"


@pytest.mark.parametrize(("data", "message"), [
    ('{"college": {', "is not valid JSON (line 1"),
    ({"college": {"name": "X College"}}, "college.short_name: is missing"),
    (with_change("college.colour", "#000000"), "college.colour: is not a known setting"),
    (with_change("college.color", "red"), "college.color: must be a colour like #1F3A5F"),
    (with_change("college.app_id", "Sunrise App"), "college.app_id: must look like np.edu.mit.app"),
    (with_change("college.logo", "logo.jpg"), "college.logo: must be a .png file"),
    (with_change("college.privacy_email", "office at sunrise"), "college.privacy_email: must be an email address"),
    (with_change("college.logo", "logo.png"), "college.logo: logo.png not found"),
    (with_change("server.api_address", "http://api.sunrise.edu.np"), "must start with https://"),
    (with_change("rules.lp_weight", 2), "lp_weight must be between 0 and 1"),
    (with_change("rules.late_days", 2.5), "late_days must be a whole number"),
    (with_change("rules.holidays", 3), "unknown rule 'holidays'"),
    (with_change("rules.dq_per_week_min", 5), "dq_per_week_min cannot be more than dq_per_week_max"),
    (with_change("letter_grades", [{"letter": "P", "min_percent": 50, "points": 1}]), "must start at 0"),
    (with_change("import_columns", {"roll": ["Roll"]}), "unknown column 'roll'"),
    (with_change("programs", [GOOD["programs"][0], GOOD["programs"][0]]), "program code is listed twice"),
])
def test_mistakes_are_explained(tmp_path, data, message):
    with pytest.raises(ConfigError) as e:
        load_config(write(tmp_path, data))
    assert message in str(e.value)


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.json")


def test_setup_on_a_new_college_then_again(db, tmp_path):
    config, _ = load_config(write(tmp_path, GOOD))
    done = apply_config(db, config)
    assert "College set to Sunrise College (SRC)" in done
    assert "Subject CA101 (Programming) added to BCA" in done

    info = db.get(CollegeInfo, 1)
    assert (info.short_name, info.import_columns) == ("SRC", {"student_no": ["Symbol Number"]})
    rules = {s.setting_key: s.setting_value for s in db.scalars(select(Setting))}
    assert (rules["attendance_max_marks"], rules["lp_weight"], rules["dq_per_week_max"]) == ("50", "0.5", "2")
    assert [g.letter for g in db.scalars(select(GradeScale).order_by(GradeScale.min_percent.desc()))] == ["P", "F"]
    bca = db.scalar(select(Program).where(Program.code == "BCA"))
    assert sorted(s.name for s in db.scalars(select(Section).where(Section.program_id == bca.id))) == ["A", "B"]

    # the admin changes a rule in the app; running setup again keeps it, adds only what is new
    db.scalar(select(Setting).where(Setting.setting_key == "attendance_max_marks")).setting_value = "60"
    db.commit()
    data = with_change("programs", GOOD["programs"] + [{"code": "BBS", "name": "Business"}])
    data["programs"][0]["sections"].append("C")
    config, _ = load_config(write(tmp_path, data))
    assert apply_config(db, config) == ["Section BCA-C added", "Program BBS added"]
    assert db.scalar(select(Setting.setting_value).where(Setting.setting_key == "attendance_max_marks")) == "60"
    assert apply_config(db, config) == []  # nothing new

    # --reset-rules writes the file's values again
    assert "Rule attendance_max_marks: 60 -> 50" in apply_config(db, config, reset_rules=True)


def test_setup_never_deletes_or_renames(db, world, tmp_path):
    data = {"college": GOOD["college"], "programs": [{"code": "BIT", "name": "Other name", "subjects": [
        {"code": "IT101", "name": "Other name"}]}]}
    apply_config(db, load_config(write(tmp_path, data))[0])
    db.expire_all()
    assert (db.get(Program, world.bit.id).name, db.get(Subject, world.it.id).name) == (
        "Bachelor of IT", "Information Technology")
    assert db.scalar(select(Subject.id).where(Subject.code == "PY101")) == world.py.id


def test_college_is_public(client, db, tmp_path):
    assert client.get("/api/v1/college").json() == {"name": None, "short_name": None}
    apply_config(db, load_config(write(tmp_path, GOOD))[0])
    assert client.get("/api/v1/college").json() == {"name": "Sunrise College", "short_name": "SRC"}


# ---------- preparing the app for a college (scripts/college_app.py, used by build_college.ps1) ----------
@pytest.fixture(autouse=True)
def signing_key(tmp_path, monkeypatch):
    """A pretend key.properties outside the college folder (the real one lives in %USERPROFILE%\\college-keys)."""
    from scripts import college_app
    keys = tmp_path / "keys"
    monkeypatch.setattr(college_app, "KEYS_DIR", keys)
    key = keys / tmp_path.name / "key.properties"
    key.parent.mkdir(parents=True)
    key.write_text("storeFile=x\n", "utf-8")
    return key


def fake_mobile(tmp_path):
    mobile = tmp_path / "mobile"
    for density in ("mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi"):
        folder = mobile / "android" / "app" / "src" / "main" / "res" / f"mipmap-{density}"
        folder.mkdir(parents=True)
        (folder / "ic_launcher.png").write_bytes(b"standard")
    return mobile


def test_app_is_prepared_for_a_college(tmp_path):
    from PIL import Image

    from scripts.college_app import prepare
    data = with_change("college.name", "Sūrya College")
    data["college"]["logo"] = "logo.png"
    Image.new("RGB", (800, 600), "red").save(tmp_path / "logo.png")
    config, folder = load_config(write(tmp_path, data))
    mobile = fake_mobile(tmp_path)

    done = prepare(config, folder, mobile, release=True)
    assert done[3] == "icon made from logo.png"
    assert json.loads((mobile / "college" / "defines.json").read_text("utf-8")) == {
        "API_BASE_URL": "https://api.sunrise.edu.np", "COLLEGE_NAME": "Sūrya College",
        "COLLEGE_SHORT_NAME": "SRC", "COLLEGE_COLOR": "#AA3300", "HAS_HEADER_LOGO": "false",
        "COLLEGE_FULL_NAME": "Sūrya College", "COLLEGE_MOTTO": "", "HAS_LOGIN_PHOTO": "false", "HAS_LOGIN_LOGO": "false"}
    props = (mobile / "android" / "college.properties").read_text("ascii")
    assert "appId=np.edu.sunrise.app\n" in props and "appName=S\\u016brya College\n" in props
    assert f"keyProperties={(tmp_path / 'keys' / tmp_path.name / 'key.properties').as_posix()}\n" in props
    assert done[6].startswith("signed with the college's key")
    prepare(config, folder, mobile, release=False)  # a test build: no college key (debug key)
    assert "keyProperties" not in (mobile / "android" / "college.properties").read_text("ascii")
    res = mobile / "android" / "app" / "src" / "main" / "res"
    assert Image.open(res / "mipmap-xxxhdpi" / "ic_launcher.png").size == (192, 192)
    assert Image.open(res / "mipmap-mdpi" / "ic_launcher.png").size == (48, 48)

    # a college without a logo gets the standard icon back
    config, folder = load_config(write(tmp_path, GOOD))
    assert prepare(config, folder, mobile, release=True)[3].startswith("standard icon")
    assert (res / "mipmap-mdpi" / "ic_launcher.png").read_bytes() == b"standard"


def test_header_logo_goes_into_the_app_and_is_removed_for_a_college_without_one(tmp_path):
    from PIL import Image

    from scripts.college_app import BuildError, prepare
    data = with_change("college.name", "Sunrise College")
    data["college"]["header_logo"] = "wordmark.png"
    Image.new("RGBA", (600, 160), "blue").save(tmp_path / "wordmark.png")  # wide is fine
    config, folder = load_config(write(tmp_path, data))
    mobile = fake_mobile(tmp_path)
    target = mobile / "assets" / "college" / "header_logo.png"

    assert prepare(config, folder, mobile, release=False)[4] == "header logo wordmark.png"
    assert target.read_bytes() == (tmp_path / "wordmark.png").read_bytes()
    assert json.loads((mobile / "college" / "defines.json").read_text("utf-8"))["HAS_HEADER_LOGO"] == "true"

    config, folder = load_config(write(tmp_path, GOOD))
    assert prepare(config, folder, mobile, release=False)[4].startswith("header: short name as text")
    assert not target.exists()
    assert json.loads((mobile / "college" / "defines.json").read_text("utf-8"))["HAS_HEADER_LOGO"] == "false"

    Image.new("RGBA", (600, 40), "blue").save(tmp_path / "wordmark.png")  # too small to read
    config, folder = load_config(write(tmp_path, data))
    with pytest.raises(BuildError, match="at least 64 pixels high"):
        prepare(config, folder, mobile, release=False)
    data["college"]["header_logo"] = "missing.png"
    with pytest.raises(ConfigError, match="college.header_logo: missing.png not found"):
        load_config(write(tmp_path, data))


def test_login_page_gets_the_photo_name_and_motto_and_loses_them_for_another_college(tmp_path):
    from PIL import Image

    from scripts.college_app import BuildError, prepare
    data = with_change("college.name", "Sunrise College")
    data["portal"] = {"full_name": "Sunrise Institute", "motto": "Learn · Grow", "photo": "campus.jpg", "logo_light": "light.png"}
    camera = Image.Exif()
    camera[0x010F] = "Camera maker"
    Image.new("RGB", (4000, 3000), "green").save(tmp_path / "campus.jpg", exif=camera)
    Image.new("RGBA", (2000, 700), (255, 255, 255, 90)).save(tmp_path / "light.png")
    config, folder = load_config(write(tmp_path, data))
    mobile = fake_mobile(tmp_path)
    photo, logo = (mobile / "assets" / "college" / name for name in ("login_photo.jpg", "login_logo.png"))
    defines = lambda: json.loads((mobile / "college" / "defines.json").read_text("utf-8"))  # noqa: E731

    assert prepare(config, folder, mobile, release=False)[-1] == "login page: photo campus.jpg"
    with Image.open(photo) as image:
        assert image.size == (1300, 975) and not image.getexif()  # smaller, and nothing about the camera or the place
    with Image.open(logo) as image:
        assert image.height == 300 and image.getpixel((5, 5))[3] == 90  # still see-through
    assert (defines()["COLLEGE_FULL_NAME"], defines()["COLLEGE_MOTTO"]) == ("Sunrise Institute", "Learn · Grow")
    assert defines()["HAS_LOGIN_PHOTO"] == defines()["HAS_LOGIN_LOGO"] == "true"

    config, folder = load_config(write(tmp_path, GOOD))
    assert "the college colour" in prepare(config, folder, mobile, release=False)[-1]
    assert not photo.exists() and not logo.exists() and defines()["HAS_LOGIN_PHOTO"] == "false"

    (tmp_path / "campus.jpg").write_bytes(b"not a picture")
    config, folder = load_config(write(tmp_path, data))
    with pytest.raises(BuildError, match="campus.jpg is not a readable picture"):
        prepare(config, folder, mobile, release=False)


def test_release_needs_https_and_a_big_logo(tmp_path):
    from PIL import Image

    from scripts.college_app import BuildError, prepare
    config, folder = load_config(write(tmp_path, with_change("server.api_address", "http://10.0.2.2:8000")))
    mobile = fake_mobile(tmp_path)
    assert prepare(config, folder, mobile, release=False)[2] == "server http://10.0.2.2:8000"  # fine for testing
    with pytest.raises(BuildError, match="needs an https:// server address"):
        prepare(config, folder, mobile, release=True)

    Image.new("RGB", (100, 100), "red").save(tmp_path / "small.png")
    config, folder = load_config(write(tmp_path, with_change("college.logo", "small.png")))
    with pytest.raises(BuildError, match="at least 512x512"):
        prepare(config, folder, mobile, release=True)


def test_release_needs_the_privacy_email_and_the_signing_key(tmp_path, signing_key):
    from scripts.college_app import BuildError, prepare
    mobile = fake_mobile(tmp_path)
    data = json.loads(json.dumps(GOOD))
    del data["college"]["privacy_email"]
    config, folder = load_config(write(tmp_path, data))
    prepare(config, folder, mobile, release=False)  # fine while testing
    with pytest.raises(BuildError, match="needs the college's privacy contact"):
        prepare(config, folder, mobile, release=True)

    config, folder = load_config(write(tmp_path, GOOD))
    signing_key.unlink()
    with pytest.raises(BuildError, match="No signing key for this college yet"):
        prepare(config, folder, mobile, release=True)


def test_the_mit_config_file_is_valid():
    config, _ = load_config("../colleges/mit/college.json")
    assert (config.college.short_name, config.college.color) == ("MIT", "#1F3A6E")


def test_server_package_settings():
    from scripts.make_deploy_env import env_text
    text = env_text("sunrise", "https://api.sunrise.edu.np", "sunrise")
    values = dict(line.split("=", 1) for line in text.splitlines() if "=" in line and not line.startswith("#"))
    assert (values["COLLEGE"], values["DOMAIN"], values["MIT_ENVIRONMENT"]) == ("sunrise", "api.sunrise.edu.np",
                                                                               "production")
    assert len(values["MIT_JWT_SECRET"]) >= 32 and len(values["MIT_DB_PASSWORD"]) >= 12
    assert values["MIT_DB_PASSWORD"] != values["MYSQL_ROOT_PASSWORD"]
    assert env_text("mit", "http://10.0.2.2:8000", "mit_college").count("DOMAIN=localhost") == 1
    # new random secrets each time
    assert env_text("a", "https://x.edu", "a").splitlines()[9] != env_text("a", "https://x.edu", "a").splitlines()[9]


def test_the_colleges_firebase_file_goes_into_its_app(tmp_path):
    from scripts.college_app import BuildError, prepare

    def firebase_file(package: str) -> str:
        return json.dumps({"project_info": {"project_id": "sunrise-push"},
                           "client": [{"client_info": {"android_client_info": {"package_name": package}}}]})
    config, folder = load_config(write(tmp_path, GOOD))
    mobile = fake_mobile(tmp_path)
    target = mobile / "android" / "app" / "google-services.json"

    assert prepare(config, folder, mobile, release=True)[5].startswith("no push notifications")
    (tmp_path / "google-services.json").write_text(firebase_file("np.edu.sunrise.app"), "utf-8")
    assert prepare(config, folder, mobile, release=True)[5] == "push notifications on (Firebase project sunrise-push)"
    assert json.loads(target.read_text("utf-8"))["project_info"]["project_id"] == "sunrise-push"

    (tmp_path / "google-services.json").write_text(firebase_file("com.other.app"), "utf-8")
    with pytest.raises(BuildError, match="is for com.other.app, not for this app"):
        prepare(config, folder, mobile, release=True)
    (tmp_path / "google-services.json").write_text("{}", "utf-8")
    with pytest.raises(BuildError, match="not a Firebase Android config file"):
        prepare(config, folder, mobile, release=True)

    (tmp_path / "google-services.json").unlink()  # another college without Firebase: the old file is removed
    prepare(config, folder, mobile, release=True)
    assert not target.exists()


def test_a_big_header_logo_is_made_smaller_and_stays_see_through(tmp_path):
    from PIL import Image
    from scripts.college_app import HEADER_LOGO_HEIGHT, copy_header_logo
    big = tmp_path / "big.png"
    Image.new("RGBA", (2100, 750), (0, 0, 0, 0)).save(big)  # fully see-through
    target = tmp_path / "out" / "header_logo.png"
    assert copy_header_logo(big, target) == ("header logo big.png", True)
    with Image.open(target) as small:
        assert small.size == (840, HEADER_LOGO_HEIGHT) and small.mode == "RGBA"
        assert small.getextrema()[-1] == (0, 0)


def test_web_icons_are_made_from_the_logo_and_put_back_without_one(tmp_path):
    from PIL import Image
    from scripts.college_app import WEB_ICON_SIZES, write_web_icons
    web, backup, logo = tmp_path / "web", tmp_path / "backup", tmp_path / "logo.png"
    (web / "icons").mkdir(parents=True)
    for name in WEB_ICON_SIZES:
        (web / name).write_bytes(b"standard")
    Image.new("RGBA", (1600, 600), (255, 0, 0, 255)).save(logo)
    write_web_icons(logo, web, backup)
    for name, size in WEB_ICON_SIZES.items():
        with Image.open(web / name) as icon:
            assert icon.size == (size, size) and icon.mode == "RGB"
            assert icon.getpixel((2, size // 2)) == (255, 255, 255)  # white margin beside the wide logo
            assert icon.getpixel((size // 2, size // 2)) == (255, 0, 0)
    write_web_icons(None, web, backup)
    assert all((web / name).read_bytes() == b"standard" for name in WEB_ICON_SIZES)
