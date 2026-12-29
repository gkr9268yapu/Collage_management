"""The student records of Level 2 (Stage 13): a list to search in. The page of one student is StudentDetail."""
from app.schemas.common import OutModel, ProgramBrief, SectionBrief, StudyStatus
from app.schemas.reports import SessionName


class RecordRow(OutModel):
    id: int
    student_no: str
    full_name: str
    photo_id: int | None
    program: ProgramBrief
    section: SectionBrief | None
    batch_year: int | None
    study_status: StudyStatus
    place: str | None  # the province of the permanent address, or the other country; None = not filled in
    attendance: float | None  # percent of the days taken so far in the running session, as on the student's page


class RecordProgram(ProgramBrief):
    sections: list[SectionBrief]


class RecordChoices(OutModel):
    """What the filters of the list offer."""

    programs: list[RecordProgram]
    sessions: list[SessionName]  # the newest first
    provinces: list[str]
