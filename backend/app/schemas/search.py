"""Search and the student's My teachers list (Stage 10c)."""
from app.schemas.common import OutModel


class SearchHit(OutModel):
    # class: a subject + section I study / teach (admin: any class) · subject: admin only
    # assignment / dq · student: teacher (their students) and admin · teacher: admin only
    kind: str
    id: int  # the class / subject / assignment / user id
    title: str
    subtitle: str
    offering_id: int | None = None  # assignments and DQs: their class
    program_id: int | None = None  # subjects: their program (the admin's program page lists them)


class SearchOut(OutModel):
    query: str
    hits: list[SearchHit]  # grouped by kind, at most SearchLimit of each


class MyTeacherOut(OutModel):
    teacher_id: int
    full_name: str
    designation: str | None
    email: str | None  # no phone numbers
    photo_id: int | None = None
    offering_id: int  # tap: that class's announcement chat
    subject_code: str
    subject_name: str
    section_name: str | None
