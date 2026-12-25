"""Grades: the gradebook (teachers/admin), typing marks, and a student's own grades.
The rules are in app.services.grades; every route finds the class through app.core.access."""
from fastapi import APIRouter, BackgroundTasks, Body, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.access import CORRECT, SEE, get_offering_for_user, in_academic_session, visible_offerings_stmt
from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import User
from app.schemas.grades import ClassPartsIn, Gradebook, MarksIn, MyGradeSummary, PartsOut, ScaleOut, StudentGrades
from app.services import grades as svc
from app.services import notify

router = APIRouter(tags=["grades"])

staff = require_role("admin", "teacher")
student_only = require_role("student")


@router.get("/grade-scale", response_model=list[ScaleOut])
def grade_scale(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The letter grades (highest first). Anyone logged in."""
    return svc.scale_out(db)


@router.get("/offerings/{offering_id}/grade-parts", response_model=PartsOut)
def class_parts(offering_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The parts of this class's total (attendance first)."""
    offering = get_offering_for_user(db, user, offering_id, SEE)
    return svc.parts_out(db, offering.subject_id, offering)


# ---------- teachers / admin ----------
@router.put("/offerings/{offering_id}/grade-parts", response_model=PartsOut)
def save_class_parts(offering_id: int, body: ClassPartsIn, user: User = Depends(staff), db: Session = Depends(get_db)):
    """The extra parts of THIS class only (e.g. Class participation 10). Send all of them; one that is
    left out is removed. The class's teacher while the session is current; the admin always."""
    return svc.save_class_parts(db, user, get_offering_for_user(db, user, offering_id), body)


@router.get("/offerings/{offering_id}/grades", response_model=Gradebook)
def gradebook(offering_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    """One row per student: each part, total, percent and letter."""
    return svc.gradebook(db, user, get_offering_for_user(db, user, offering_id, SEE))


@router.put("/offerings/{offering_id}/grades", response_model=Gradebook)
def save_marks(offering_id: int, body: MarksIn, user: User = Depends(staff), db: Session = Depends(get_db)):
    """Type the marks of one part (e.g. Class activity) for many students. marks=null clears one."""
    return svc.save_marks(db, user, get_offering_for_user(db, user, offering_id, CORRECT), body)


@router.post("/offerings/{offering_id}/grades/publish", response_model=Gradebook)
def publish(offering_id: int, background: BackgroundTasks, publish: bool = Body(True, embed=True),
            user: User = Depends(staff), db: Session = Depends(get_db)):
    """After the session is completed: show students their final total and letter (publish=true),
    or hide them again to fix a mistake (publish=false)."""
    offering = get_offering_for_user(db, user, offering_id)
    was_hidden = not svc.is_published(offering)
    svc.set_published(db, user, offering, publish)
    if was_hidden and svc.is_published(offering):
        notify.on_grades_published(background, db, offering)
    return svc.gradebook(db, user, offering)


@router.get("/offerings/{offering_id}/grades/export")
def export(offering_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    offering = get_offering_for_user(db, user, offering_id, SEE)
    name = f"grades_{offering.subject.code}_{offering.section.name}.csv".replace(" ", "_")
    return Response(svc.export_csv(db, user, offering), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/offerings/{offering_id}/grades/students/{student_id}", response_model=StudentGrades)
def student_grades(offering_id: int, student_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    """Everything behind one student's total in this class."""
    offering = get_offering_for_user(db, user, offering_id, SEE)
    return svc.student_grades(db, offering, svc.student_in_class(db, offering, student_id))


# ---------- students ----------
@router.get("/me/grades", response_model=list[MyGradeSummary])
def my_grades(
    academic_session: str = Query("current", description='"current" or an academic session id'),
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    """My classes with my total so far, and the final total and letter once published."""
    offerings = db.scalars(in_academic_session(visible_offerings_stmt(user), academic_session)).unique().all()
    offerings = sorted(offerings, key=lambda o: (o.subject.name, o.section.name))
    grades = [svc.student_grades(db, o, user, for_student=True) for o in offerings]
    return [MyGradeSummary(offering=g.offering, so_far=g.so_far, grade=g.grade) for g in grades]


@router.get("/me/grades/{offering_id}", response_model=StudentGrades)
def my_class_grades(offering_id: int, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """Every DQ and assignment mark, the typed parts, attendance and my total."""
    return svc.student_grades(db, get_offering_for_user(db, user, offering_id), user, for_student=True)
