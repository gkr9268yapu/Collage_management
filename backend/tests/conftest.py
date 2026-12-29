"""Test setup.

- Uses the separate database from MIT_TEST_DB_NAME (mit_college_test), never the real one.
- At the start: drops every table there and rebuilds it with the Alembic migration
  (so the migration itself is tested too).
- Before each test: empties all tables and restores the default settings and letter grades.
"""
from collections.abc import Iterator
from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core import levels, mail
from app.core.config import BACKEND_DIR, get_settings
from app.core.database import get_db, make_engine
from app.core.security import hash_password
from app.main import app
from app.models import (
    AcademicSession,
    ClassOffering,
    DocumentKind,
    Enrollment,
    Program,
    Section,
    Setting,
    StudentProfile,
    Subject,
    TeacherAssignment,
    TeacherProfile,
    User,
    UserLevel,
)

PASSWORD = "Test-pass-123"  # test-only password for users made by the fixtures
PASSWORD_HASH = hash_password(PASSWORD)  # slow on purpose (0.1 s), so once for all tests


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    settings = get_settings()
    assert settings.test_db_name != settings.db_name, "tests must not use the real database"
    eng = make_engine(settings.test_db_name)
    with eng.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for (table,) in conn.execute(text("SHOW TABLES")).all():
            conn.execute(text(f"DROP TABLE `{table}`"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["engine"] = eng
    command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def session_factory(engine) -> sessionmaker:
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture(scope="session")
def default_settings(engine) -> list[dict]:
    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(select(Setting.__table__)).all()]


@pytest.fixture(scope="session")
def default_grade_scale(engine) -> list[dict]:
    """The letter grades the migration inserts (A 90 ... F 0)."""
    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(text("SELECT * FROM grade_scale")).all()]


@pytest.fixture(scope="session")
def default_papers(engine) -> list[dict]:
    """The papers of an application that the migration inserts."""
    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(select(DocumentKind.__table__)).all()]


@pytest.fixture(autouse=True)
def clean_db(engine, default_settings, default_grade_scale, default_papers):
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        tables = [t for (t,) in conn.execute(text("SHOW TABLES")).all() if t != "alembic_version"]
        for table in tables:
            conn.execute(text(f"DELETE FROM `{table}`"))
        conn.execute(insert(Setting.__table__), default_settings)
        conn.execute(insert(DocumentKind.__table__), default_papers)
        conn.execute(
            text("INSERT INTO grade_scale (id, letter, min_percent, points, description, created_at, updated_at) "
                 "VALUES (:id, :letter, :min_percent, :points, :description, :created_at, :updated_at)"),
            default_grade_scale,
        )
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))


@pytest.fixture(autouse=True)
def outbox(monkeypatch) -> list[dict]:
    """Tests never send a real email: this list gets them. (backend/.env may have a real account.)"""
    sent: list[dict] = []
    monkeypatch.setattr(mail, "send", lambda to, subject, text, sender_name: sent.append(
        {"to": to, "subject": subject, "text": text, "from": sender_name}))
    return sent


@pytest.fixture(autouse=True)
def code_step(request, monkeypatch):
    """The code on a new device (Stage 11d) is off in the tests of everything else, so the founder and the admin of
    a test log in with one step. The tests with the mark `code_step` (test_safe_login.py) have it on."""
    if request.node.get_closest_marker("code_step") is None:
        monkeypatch.setattr(levels, "CODE_LEVELS", frozenset())


@pytest.fixture
def db(session_factory) -> Iterator[Session]:
    with session_factory() as session:
        yield session


@pytest.fixture
def client(session_factory) -> Iterator[TestClient]:
    def override_get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# ---------- helpers ----------
def make_user(db: Session, role: str, login_id: str, *, must_change: bool = False, levels: tuple[str, ...] = (),
              program: Program | None = None, section: Section | None = None, **extra) -> User:
    user = User(role=role, login_id=login_id, full_name=extra.pop("full_name", f"{role} {login_id}"),
                password_hash=PASSWORD_HASH, must_change_password=must_change,
                is_active=extra.pop("is_active", True), email=extra.pop("email", None))
    if role == "student":
        user.student_profile = StudentProfile(
            student_no=login_id, program_id=program.id, section_id=section.id if section else None
        )
    elif role == "teacher":
        user.teacher_profile = TeacherProfile(employee_no=login_id, program_id=program.id if program else None)
    # like in the real college: a login with the role admin always has the level admin
    user.level_rows = [UserLevel(level=x) for x in {*levels, *(("admin",) if role == "admin" else ())}]
    db.add(user)
    db.commit()
    return user


def login(client: TestClient, login_id: str, role: str, password: str = PASSWORD) -> dict:
    """Log in with ID + password only; `role` is what we expect the server to find."""
    r = client.post("/api/v1/auth/login", json={"login_id": login_id, "password": password})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["role"] == role
    return r.json()


def auth(client: TestClient, login_id: str, role: str, password: str = PASSWORD) -> dict:
    """Headers for a logged-in user."""
    return {"Authorization": f"Bearer {login(client, login_id, role, password)['access_token']}"}


class World:
    """A small college used by many tests:

    BIT: sections N and M, subjects IT101 and PY101.   MBA: section X, subject MB101.
    Academic sessions: 'current', 'planned', 'completed'.
    Offerings: it_n (IT101, N, current)   py_m (PY101, M, current)
               it_n_planned (planned)     it_n_old (completed)
    teacher1 teaches it_n, it_n_planned, it_n_old.  teacher2 teaches py_m.
    student1 (BIT-N) enrolled in it_n, it_n_planned, it_n_old.  student2 (BIT-M) in py_m.
    student3 (BIT-N) not enrolled anywhere.  mba1 (MBA-X).
    """


@pytest.fixture
def world(db) -> World:
    w = World()
    w.bit = Program(code="BIT", name="Bachelor of IT")
    w.mba = Program(code="MBA", name="Master of Business")
    db.add_all([w.bit, w.mba])
    db.flush()
    w.sec_n = Section(program_id=w.bit.id, name="N")
    w.sec_m = Section(program_id=w.bit.id, name="M")
    w.sec_x = Section(program_id=w.mba.id, name="X")
    w.it = Subject(program_id=w.bit.id, code="IT101", name="Information Technology")
    w.py = Subject(program_id=w.bit.id, code="PY101", name="Basic of Python")
    w.mb = Subject(program_id=w.mba.id, code="MB101", name="Management")
    w.current = AcademicSession(name="Jan-Feb 2027", start_date=date(2027, 1, 4), end_date=date(2027, 2, 26), weeks=8, status="current")
    w.planned = AcademicSession(name="Mar-Apr 2027", start_date=date(2027, 3, 1), end_date=date(2027, 4, 23), weeks=8, status="planned")
    w.completed = AcademicSession(name="Nov-Dec 2026", start_date=date(2026, 11, 2), end_date=date(2026, 12, 18), weeks=8, status="completed")
    db.add_all([w.sec_n, w.sec_m, w.sec_x, w.it, w.py, w.mb, w.current, w.planned, w.completed])
    db.flush()
    w.it_n = ClassOffering(subject_id=w.it.id, section_id=w.sec_n.id, academic_session_id=w.current.id)
    w.py_m = ClassOffering(subject_id=w.py.id, section_id=w.sec_m.id, academic_session_id=w.current.id)
    w.it_n_planned = ClassOffering(subject_id=w.it.id, section_id=w.sec_n.id, academic_session_id=w.planned.id)
    w.it_n_old = ClassOffering(subject_id=w.it.id, section_id=w.sec_n.id, academic_session_id=w.completed.id)
    db.add_all([w.it_n, w.py_m, w.it_n_planned, w.it_n_old])
    db.commit()

    w.admin = make_user(db, "admin", "admin1")
    w.teacher1 = make_user(db, "teacher", "T001", program=w.bit)
    w.teacher2 = make_user(db, "teacher", "T002", program=w.bit)
    w.student1 = make_user(db, "student", "S001", program=w.bit, section=w.sec_n)
    w.student2 = make_user(db, "student", "S002", program=w.bit, section=w.sec_m)
    w.student3 = make_user(db, "student", "S003", program=w.bit, section=w.sec_n)
    w.mba1 = make_user(db, "student", "M001", program=w.mba, section=w.sec_x)

    for offering in (w.it_n, w.it_n_planned, w.it_n_old):
        db.add(TeacherAssignment(class_offering_id=offering.id, teacher_id=w.teacher1.id))
        db.add(Enrollment(class_offering_id=offering.id, student_id=w.student1.id))
    db.add(TeacherAssignment(class_offering_id=w.py_m.id, teacher_id=w.teacher2.id))
    db.add(Enrollment(class_offering_id=w.py_m.id, student_id=w.student2.id))
    db.commit()
    return w


@pytest.fixture
def admin_headers(client, world) -> dict:
    return auth(client, "admin1", "admin")
