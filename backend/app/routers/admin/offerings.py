"""Admin: class offerings, assigning teachers, enrolling students."""
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import commit_or_409, delete_or_409, get_or_404
from app.models import (
    AcademicSession,
    ClassOffering,
    Enrollment,
    StudentProfile,
    Subject,
)
from app.schemas.academics import OfferingIn, OfferingOut, TeacherAssignIn, TimetableResultOut, offering_out
from app.schemas.people import EnrollIdsIn, EnrollImportResult, EnrollmentOut, EnrollResult
from app.schemas.timetable import ClassTimesIn, ClassTimesOut
from app.services import class_teachers, class_times, resource_people
from app.services import enrollments as svc
from app.services.timetable import import_timetable
from app.services.table_import import MAX_IMPORT_BYTES, read_table

router = APIRouter(tags=["admin: classes"])
NO_CONTENT = status.HTTP_204_NO_CONTENT


def _get_offering(db: Session, offering_id: int) -> ClassOffering:
    return get_or_404(db, ClassOffering, offering_id, "Class")


# ---------- offerings ----------
@router.get("/offerings", response_model=list[OfferingOut])
def list_offerings(
    program_id: int | None = None,
    section_id: int | None = None,
    subject_id: int | None = None,
    academic_session_id: int | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(ClassOffering).join(Subject, ClassOffering.subject_id == Subject.id)
    if program_id is not None:
        stmt = stmt.where(Subject.program_id == program_id)
    if section_id is not None:
        stmt = stmt.where(ClassOffering.section_id == section_id)
    if subject_id is not None:
        stmt = stmt.where(ClassOffering.subject_id == subject_id)
    if academic_session_id is not None:
        stmt = stmt.where(ClassOffering.academic_session_id == academic_session_id)
    offerings = db.scalars(stmt.order_by(ClassOffering.id)).unique().all()
    return [offering_out(o) for o in offerings]


def _check_parts(db: Session, body: OfferingIn) -> None:
    if db.get(AcademicSession, body.academic_session_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Academic session not found")
    svc.check_offering_parts(db, body.subject_id, body.section_id)


@router.post("/offerings", response_model=OfferingOut, status_code=201)
def create_offering(body: OfferingIn, db: Session = Depends(get_db)):
    _check_parts(db, body)
    offering = ClassOffering(**body.model_dump())
    db.add(offering)
    commit_or_409(db, "This subject is already offered to this section in this academic session")
    db.refresh(offering)
    return offering_out(offering)


@router.put("/offerings/{offering_id}", response_model=OfferingOut)
def update_offering(offering_id: int, body: OfferingIn, db: Session = Depends(get_db)):
    offering = _get_offering(db, offering_id)
    _check_parts(db, body)
    for key, value in body.model_dump(exclude_unset=True).items():  # attendance_max_marks only if sent
        setattr(offering, key, value)
    commit_or_409(db, "This subject is already offered to this section in this academic session")
    db.refresh(offering)
    return offering_out(offering)


@router.delete("/offerings/{offering_id}", status_code=NO_CONTENT)
def delete_offering(offering_id: int, db: Session = Depends(get_db)):
    offering = _get_offering(db, offering_id)
    resource_people.forget_removed(db, offering_id)
    delete_or_409(db, offering, "Class has students, records or resources. Remove the enrollments and resources first.")
    return Response(status_code=NO_CONTENT)


# ---------- timetable CSV ----------
@router.post("/timetable/import", response_model=TimetableResultOut)
def import_timetable_csv(file: UploadFile = File(...), preview: bool = Query(False), db: Session = Depends(get_db)):
    """CSV columns: session, subject_code, section_name, employee_no (optional),
    program_code / batch_year (optional, only to tell apart same names), and when the class meets: hour ("Day 1") or
    start_time and end_time, room, on_days (all optional). `warnings`: clashes, they do not stop the import.
    Creates classes, assigns teachers and enrolls whole sections. All-or-nothing.
    CSV, Excel (.xlsx/.xls), .ods or pasted rows. preview=true checks and counts only, saves nothing."""
    r = import_timetable(db, file.file.read(MAX_IMPORT_BYTES + 1), preview)
    return TimetableResultOut(rows=r.rows, classes_created=r.classes_created, teachers_assigned=r.teachers_assigned,
                              students_enrolled=r.students_enrolled, times_set=r.times_set, warnings=r.warnings, preview=preview, columns=r.columns)


# ---------- when and where the class meets (Stage 15) ----------
@router.get("/offerings/{offering_id}/times", response_model=ClassTimesOut)
def get_times(offering_id: int, db: Session = Depends(get_db)):
    return class_times.times_out(db, _get_offering(db, offering_id))


@router.put("/offerings/{offering_id}/times", response_model=ClassTimesOut)
def set_times(offering_id: int, body: ClassTimesIn, db: Session = Depends(get_db)):
    """The usual time and the weekdays that are different. A clash answers 409 with `warnings`; send `anyway` to save it."""
    return class_times.save_times(db, _get_offering(db, offering_id), body)


# ---------- teachers on an offering ----------
@router.post("/offerings/{offering_id}/teachers", response_model=OfferingOut, status_code=201)
def assign_teacher(offering_id: int, body: TeacherAssignIn, db: Session = Depends(get_db)):
    offering = _get_offering(db, offering_id)
    return offering_out(class_teachers.add(db, offering, body.teacher_id))


@router.delete("/offerings/{offering_id}/teachers/{teacher_id}", status_code=NO_CONTENT)
def unassign_teacher(offering_id: int, teacher_id: int, db: Session = Depends(get_db)):
    _get_offering(db, offering_id)
    class_teachers.remove(db, offering_id, teacher_id)
    return Response(status_code=NO_CONTENT)


# ---------- enrollments ----------
@router.get("/offerings/{offering_id}/enrollments", response_model=list[EnrollmentOut])
def list_enrollments(
    offering_id: int,
    include_dropped: bool = Query(False),
    db: Session = Depends(get_db),
):
    _get_offering(db, offering_id)
    stmt = (
        select(Enrollment, StudentProfile.student_no)
        .join(StudentProfile, StudentProfile.user_id == Enrollment.student_id)
        .where(Enrollment.class_offering_id == offering_id)
        .order_by(StudentProfile.student_no)
    )
    if not include_dropped:
        stmt = stmt.where(Enrollment.status == "active")
    return [
        EnrollmentOut(student_id=e.student_id, student_no=no, full_name=e.student.full_name, status=e.status)
        for e, no in db.execute(stmt).unique().all()
    ]


@router.post("/offerings/{offering_id}/enrollments/whole-section", response_model=EnrollResult)
def enroll_whole_section(offering_id: int, db: Session = Depends(get_db)):
    """Enroll every active student of the class's section (the normal case)."""
    enrolled, already = svc.enroll_whole_section(db, _get_offering(db, offering_id))
    return EnrollResult(enrolled=enrolled, already_enrolled=already)


@router.post("/offerings/{offering_id}/enrollments", response_model=EnrollResult)
def enroll_students(offering_id: int, body: EnrollIdsIn, db: Session = Depends(get_db)):
    """Enroll chosen students (e.g. someone repeating the subject)."""
    enrolled, already = svc.enroll_students(db, _get_offering(db, offering_id), body.student_ids)
    return EnrollResult(enrolled=enrolled, already_enrolled=already)


@router.post("/offerings/{offering_id}/enrollments/import", response_model=EnrollImportResult)
def import_enrollments(
    offering_id: int, file: UploadFile = File(...), preview: bool = Query(False), db: Session = Depends(get_db)
):
    """One column: student_no (CSV, Excel, .ods or pasted rows). preview=true counts only, saves nothing."""
    offering = _get_offering(db, offering_id)
    table = read_table(db, file.file.read(MAX_IMPORT_BYTES + 1), ["student_no"])
    numbers = [r["student_no"] for _, r in table.rows if r.get("student_no")]
    ids = svc.student_ids_from_numbers(db, numbers)
    enrolled, already = svc.enroll_students(db, offering, ids, save=not preview)
    return EnrollImportResult(enrolled=enrolled, already_enrolled=already, preview=preview, columns=table.columns)


@router.delete("/offerings/{offering_id}/enrollments/{student_id}", status_code=NO_CONTENT)
def remove_enrollment(offering_id: int, student_id: int, db: Session = Depends(get_db)):
    _get_offering(db, offering_id)
    row = db.scalar(select(Enrollment).where(
        Enrollment.class_offering_id == offering_id, Enrollment.student_id == student_id))
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student is not enrolled in this class")
    db.delete(row)
    db.commit()
    return Response(status_code=NO_CONTENT)
