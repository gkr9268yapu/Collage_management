"""Admin: programs, subjects, sections and academic sessions."""
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import commit_or_409, delete_or_409, get_or_404
from app.models import AcademicSession, AttendanceSheet, ClassOffering, Program, Section, SessionHoliday, Subject
from app.schemas.academics import (
    AcademicSessionIn,
    AcademicSessionOut,
    AcademicSessionUpdate,
    HolidayOut,
    ProgramIn,
    ProgramOut,
    ProgramUpdate,
    SectionIn,
    SectionOut,
    SectionUpdate,
    SessionImportResult,
    StatusIn,
    SubjectImportResult,
    SubjectIn,
    SubjectOut,
    SubjectUpdate,
    session_out,
)
from app.services.calendar import not_a_class_day, weekdays_text
from app.services.session_import import import_sessions
from app.services.subjects import import_subjects
from app.services.table_import import MAX_IMPORT_BYTES

router = APIRouter()
NO_CONTENT = status.HTTP_204_NO_CONTENT


def _apply(obj, changes: dict, required: tuple[str, ...] = ()) -> None:
    for key, value in changes.items():
        if value is None and key in required:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{key} cannot be empty")
        setattr(obj, key, value)


# ---------- programs ----------
@router.get("/programs", response_model=list[ProgramOut], tags=["admin: programs"])
def list_programs(db: Session = Depends(get_db)):
    return db.scalars(select(Program).order_by(Program.code)).all()


@router.post("/programs", response_model=ProgramOut, status_code=201, tags=["admin: programs"])
def create_program(body: ProgramIn, db: Session = Depends(get_db)):
    program = Program(**body.model_dump())
    db.add(program)
    commit_or_409(db, f"Program code {body.code} already exists")
    db.refresh(program)
    return program


@router.get("/programs/{program_id}", response_model=ProgramOut, tags=["admin: programs"])
def get_program(program_id: int, db: Session = Depends(get_db)):
    return get_or_404(db, Program, program_id, "Program")


@router.put("/programs/{program_id}", response_model=ProgramOut, tags=["admin: programs"])
def update_program(program_id: int, body: ProgramUpdate, db: Session = Depends(get_db)):
    program = get_or_404(db, Program, program_id, "Program")
    _apply(program, body.model_dump(exclude_unset=True), ("code", "name", "is_active"))
    commit_or_409(db, "Program code already exists")
    db.refresh(program)
    return program


@router.delete("/programs/{program_id}", status_code=NO_CONTENT, tags=["admin: programs"])
def delete_program(program_id: int, db: Session = Depends(get_db)):
    program = get_or_404(db, Program, program_id, "Program")
    delete_or_409(db, program, "Program is in use (subjects, sections or people). Deactivate it instead.")
    return Response(status_code=NO_CONTENT)


# ---------- subjects ----------
@router.get("/programs/{program_id}/subjects", response_model=list[SubjectOut], tags=["admin: subjects"])
def list_subjects(program_id: int, db: Session = Depends(get_db)):
    get_or_404(db, Program, program_id, "Program")
    return db.scalars(select(Subject).where(Subject.program_id == program_id).order_by(Subject.code)).all()


@router.post("/subjects", response_model=SubjectOut, status_code=201, tags=["admin: subjects"])
def create_subject(body: SubjectIn, db: Session = Depends(get_db)):
    if db.get(Program, body.program_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Program not found")
    subject = Subject(**body.model_dump())
    db.add(subject)
    commit_or_409(db, f"Subject code {body.code} already exists in this program")
    db.refresh(subject)
    return subject


@router.post("/programs/{program_id}/subjects/import", response_model=SubjectImportResult, status_code=201,
             tags=["admin: subjects"])
def import_program_subjects(program_id: int, file: UploadFile = File(...), preview: bool = Query(False),
                            db: Session = Depends(get_db)):
    """Columns: subject_code, subject_name (needed); credits. For this one program.
    CSV, Excel (.xlsx/.xls), .ods or pasted rows. preview=true checks only and saves nothing."""
    program = get_or_404(db, Program, program_id, "Program")
    return import_subjects(db, program, file.file.read(MAX_IMPORT_BYTES + 1), preview)


@router.put("/subjects/{subject_id}", response_model=SubjectOut, tags=["admin: subjects"])
def update_subject(subject_id: int, body: SubjectUpdate, db: Session = Depends(get_db)):
    subject = get_or_404(db, Subject, subject_id, "Subject")
    _apply(subject, body.model_dump(exclude_unset=True), ("code", "name", "is_active"))
    commit_or_409(db, "Subject code already exists in this program")
    db.refresh(subject)
    return subject


@router.delete("/subjects/{subject_id}", status_code=NO_CONTENT, tags=["admin: subjects"])
def delete_subject(subject_id: int, db: Session = Depends(get_db)):
    subject = get_or_404(db, Subject, subject_id, "Subject")
    delete_or_409(db, subject, "Subject is used by classes. Deactivate it instead.")
    return Response(status_code=NO_CONTENT)


# ---------- sections ----------
@router.get("/programs/{program_id}/sections", response_model=list[SectionOut], tags=["admin: sections"])
def list_sections(program_id: int, db: Session = Depends(get_db)):
    get_or_404(db, Program, program_id, "Program")
    return db.scalars(select(Section).where(Section.program_id == program_id).order_by(Section.name)).all()


def _check_section_unique(db: Session, program_id: int, name: str, batch_year: int | None, skip_id=None):
    """The database allows several (program, name, NULL batch) rows, so check here."""
    stmt = select(Section).where(
        Section.program_id == program_id, Section.name == name,
        Section.batch_year.is_(None) if batch_year is None else Section.batch_year == batch_year,
    )
    if skip_id is not None:
        stmt = stmt.where(Section.id != skip_id)
    if db.scalar(stmt) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Section {name} already exists in this program")


@router.post("/sections", response_model=SectionOut, status_code=201, tags=["admin: sections"])
def create_section(body: SectionIn, db: Session = Depends(get_db)):
    if db.get(Program, body.program_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Program not found")
    _check_section_unique(db, body.program_id, body.name, body.batch_year)
    section = Section(**body.model_dump())
    db.add(section)
    commit_or_409(db, f"Section {body.name} already exists in this program")
    db.refresh(section)
    return section


@router.put("/sections/{section_id}", response_model=SectionOut, tags=["admin: sections"])
def update_section(section_id: int, body: SectionUpdate, db: Session = Depends(get_db)):
    section = get_or_404(db, Section, section_id, "Section")
    changes = body.model_dump(exclude_unset=True)
    _check_section_unique(
        db, section.program_id, changes.get("name", section.name),
        changes.get("batch_year", section.batch_year), skip_id=section.id,
    )
    _apply(section, changes, ("name", "is_active"))
    commit_or_409(db, "Section already exists in this program")
    db.refresh(section)
    return section


@router.delete("/sections/{section_id}", status_code=NO_CONTENT, tags=["admin: sections"])
def delete_section(section_id: int, db: Session = Depends(get_db)):
    section = get_or_404(db, Section, section_id, "Section")
    delete_or_409(db, section, "Section has students or classes. Deactivate it instead.")
    return Response(status_code=NO_CONTENT)


# ---------- academic sessions ----------
def _holidays_in_range(holidays, start, end) -> None:
    outside = [h.date for h in holidays if not start <= h.date <= end]
    if outside:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"Holidays must be inside the session ({start} to {end}): "
                            + ", ".join(map(str, outside)))


def _attendance_still_fits(db: Session, session: AcademicSession) -> None:
    """Attendance already taken must stay on class days (else % could go above 100)."""
    dates = db.scalars(
        select(AttendanceSheet.sheet_date).distinct()
        .join(ClassOffering, ClassOffering.id == AttendanceSheet.class_offering_id)
        .where(ClassOffering.academic_session_id == session.id)
        .order_by(AttendanceSheet.sheet_date)
    ).all()
    problems = [d for d in dates if not session.start_date <= d <= session.end_date or not_a_class_day(session, d)]
    if problems:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Attendance was already taken on " + ", ".join(map(str, problems))
                            + ". Those days must stay class days inside the session.")


def _set_holidays(session: AcademicSession, holidays) -> None:
    """Makes the session's holidays match the list. A date that is already saved keeps its row (only
    the name changes): replacing every row would add the new copy before removing the old one, and the
    database allows one holiday per date. (The same date twice in one list is refused by the schema.)"""
    wanted = {h.date: h.name.strip() for h in holidays}
    kept = []
    for row in session.holidays:
        if row.holiday_date in wanted:
            row.name = wanted.pop(row.holiday_date)
            kept.append(row)
    session.holidays = kept + [SessionHoliday(holiday_date=d, name=n) for d, n in wanted.items()]


@router.get("/academic-sessions", response_model=list[AcademicSessionOut], tags=["admin: academic sessions"])
def list_academic_sessions(db: Session = Depends(get_db)):
    return [session_out(s) for s in db.scalars(select(AcademicSession).order_by(AcademicSession.start_date.desc()))]


@router.post("/academic-sessions", response_model=AcademicSessionOut, status_code=201,
             tags=["admin: academic sessions"])
def create_academic_session(body: AcademicSessionIn, db: Session = Depends(get_db)):
    """The class days = every chosen weekday from start to end, minus the holidays."""
    _holidays_in_range(body.holidays, body.start_date, body.end_date)
    session = AcademicSession(**body.model_dump(exclude={"class_weekdays", "holidays"}),
                              class_weekdays=weekdays_text(body.class_weekdays))
    _set_holidays(session, body.holidays)
    db.add(session)
    commit_or_409(db, f"Academic session {body.name} already exists")
    db.refresh(session)
    return session_out(session)


@router.post("/academic-sessions/import", response_model=SessionImportResult, status_code=201,
             tags=["admin: academic sessions"])
def import_academic_sessions(file: UploadFile = File(...), preview: bool = Query(False),
                             db: Session = Depends(get_db)):
    """Columns: session, start_date, end_date (needed); weeks, class_days, holidays. All start as planned.
    CSV, Excel (.xlsx/.xls), .ods or pasted rows. preview=true checks only and saves nothing."""
    return import_sessions(db, file.file.read(MAX_IMPORT_BYTES + 1), preview)


@router.put("/academic-sessions/{session_id}", response_model=AcademicSessionOut,
            tags=["admin: academic sessions"])
def update_academic_session(session_id: int, body: AcademicSessionUpdate, db: Session = Depends(get_db)):
    """Changing the dates, weekdays or holidays changes the class days (and every %) at once."""
    session = get_or_404(db, AcademicSession, session_id, "Academic session")
    changes = body.model_dump(exclude_unset=True, exclude={"class_weekdays", "holidays"})
    start = changes.get("start_date", session.start_date)
    end = changes.get("end_date", session.end_date)
    if start is None or end is None or end < start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "end_date must be on or after start_date")
    if "class_weekdays" in body.model_fields_set:
        if body.class_weekdays is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "class_weekdays can't be empty")
        session.class_weekdays = weekdays_text(body.class_weekdays)
    if body.holidays is not None:
        _holidays_in_range(body.holidays, start, end)
        _set_holidays(session, body.holidays)
    else:
        _holidays_in_range([HolidayOut(date=h.holiday_date, name=h.name) for h in session.holidays], start, end)
    _apply(session, changes, ("name", "start_date", "end_date", "weeks"))
    db.flush()
    _attendance_still_fits(db, session)
    commit_or_409(db, "Academic session name already exists")
    db.refresh(session)
    return session_out(session)


@router.patch("/academic-sessions/{session_id}/status", response_model=AcademicSessionOut,
              tags=["admin: academic sessions"])
def set_academic_session_status(session_id: int, body: StatusIn, db: Session = Depends(get_db)):
    """planned = only admin sees it; current/completed = teachers and students see it too.
    Any direction is allowed (the admin can fix a mistake). Reopening a completed session
    unpublishes its classes' grades: the teacher checks the new totals and publishes again."""
    session = get_or_404(db, AcademicSession, session_id, "Academic session")
    if session.status == "completed" and body.status != "completed":
        db.execute(update(ClassOffering).where(ClassOffering.academic_session_id == session.id)
                   .values(grades_published_at=None, grades_published_by=None))
    session.status = body.status
    db.commit()
    db.refresh(session)
    return session_out(session)


@router.delete("/academic-sessions/{session_id}", status_code=NO_CONTENT, tags=["admin: academic sessions"])
def delete_academic_session(session_id: int, db: Session = Depends(get_db)):
    session = get_or_404(db, AcademicSession, session_id, "Academic session")
    delete_or_409(db, session, "Academic session has classes. Remove them first.")
    return Response(status_code=NO_CONTENT)
