"""FastAPI dependencies: find the logged-in user and check their role.

Use in a route like:  user: User = Depends(require_admin)
"""
import re

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.levels import (
    ADMIN,
    ADMISSION,
    ENROLLMENT,
    FOUNDER,
    HR,
    INQUIRY,
    MANAGEMENT,
    RECEPTION,
    is_admin,
    is_founder,
    is_hr,
    may_call,
    may_decide_leave,
    may_decide_salaries,
    may_decide_section,
    may_manage_access,
    may_see_applications,
    may_see_class_control,
    may_see_employees,
    may_see_inquiries,
    may_see_logins,
    may_see_new_students,
    may_see_records,
    may_see_reports,
    may_see_salaries,
    may_see_times,
    may_see_timetable,
)
from app.core.security import decode_access_token
from app.core.student_fields import ON_BREAK, PASSED_OUT
from app.models import User
from app.services import logins
from app.services.change_log import acting

_bearer = HTTPBearer(auto_error=False)

# A student who passed out only reads (3.6), and so does a student on a study break. This is all they may still change:
# their photo, password, devices and notifications, and that a chat, a notice or a document was opened. Somebody on a break may also ask to come
# back (9.7). A new endpoint is closed for them until it is added here.
_MAY = r"me/(photo|password|devices|logins/\d+|notification-settings|notifications/.+)|auth/web/password|offerings/\d+/messages/read|notices/opened|resources/\d+/opened"
_ONLY_READS = {
    PASSED_OUT: ("You have passed out, so you can only read here", re.compile(rf"/api/v1/({_MAY})")),
    ON_BREAK: ("You are on a study break, so you can only read here",
               re.compile(rf"/api/v1/({_MAY}|me/requests/come-back|me/requests/\d+/take-back)")),
}


def _unauthorized(detail: str = "Not logged in or session expired") -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


def get_current_user_allow_temp_password(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Logged-in user, even if they still have to change their temporary password.
    Only used by /me, /me/password."""
    if creds is None:
        raise _unauthorized()
    try:
        payload = decode_access_token(creds.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, ValueError):
        raise _unauthorized() from None
    user = db.get(User, user_id)
    # Checked on every request, so deactivating a user takes effect immediately.
    if user is None or not user.may_log_in or user.role != payload.get("role"):
        raise _unauthorized()
    device = logins.device_of(db, user, payload.get("did"))
    if device is None:  # logged out from another device, or a level was given that needs a code
        raise _unauthorized()
    only_reads = _ONLY_READS.get(user.student_profile.study_status) if user.student_profile is not None else None
    if only_reads and request.method not in ("GET", "HEAD") and not only_reads[1].fullmatch(request.url.path):
        raise HTTPException(status.HTTP_403_FORBIDDEN, only_reads[0])
    db.info["device_id"] = device.id
    acting(db, user)  # what this person saves goes into the change history
    return user


def get_current_user(user: User = Depends(get_current_user_allow_temp_password)) -> User:
    """Logged-in user who has already replaced their temporary password."""
    if user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password change required")
    return user


def require_role(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
        return user

    return dependency


def require_admin(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """The level Admin (a teacher or the founder can have it too, 1.23)."""
    if not is_admin(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    acting(db, user, FOUNDER if is_founder(user) else ADMIN)
    return user


def require_access(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """The page People and access: the founder, or management with this right."""
    if not may_manage_access(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    acting(db, user, FOUNDER if is_founder(user) else MANAGEMENT)
    return user


def require_approvals(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """The page Approvals: the founder, or management with the right "Section change and study break" (1.2, 9.6)."""
    if not may_decide_section(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    acting(db, user, FOUNDER if is_founder(user) else MANAGEMENT)
    return user


def require_reports(user: User = Depends(get_current_user)) -> User:
    """The page Reports: only counts, and only to look."""
    if not may_see_reports(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_records(user: User = Depends(get_current_user)) -> User:
    """The student records of Level 2: every student, only to look."""
    if not may_see_records(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_calls(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """The page Absent today: Reception and the admin (9.4, 9.10)."""
    if not may_call(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    acting(db, user, RECEPTION if not is_admin(user) else FOUNDER if is_founder(user) else ADMIN)
    return user


def require_inquiries(user: User = Depends(get_current_user)) -> User:
    """To look at the page Inquiries: the Inquiry department and the founder."""
    if not may_see_inquiries(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_applications(user: User = Depends(get_current_user)) -> User:
    """To look at the page Applications and to open its documents: the Admission department and the founder."""
    if not may_see_applications(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_applicants(user: User = Depends(get_current_user)) -> User:
    """What the forms of both pages need: programs, sessions and places."""
    if not (may_see_inquiries(user) or may_see_applications(user)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def _department(level: str):
    def dependency(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if level not in user.levels:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only look here" if is_founder(user) else "You do not have access to this")
        acting(db, user, FOUNDER if is_founder(user) else level)
        return user

    return dependency


work_inquiry = _department(INQUIRY)  # to change something on the page Inquiries
work_admission = _department(ADMISSION)  # to change something on the page Applications
work_enrollment = _department(ENROLLMENT)  # to change something on the pages Login waiting and Has a login
work_hr = _department(HR)  # to change employees, and to check their leave


def require_logins(user: User = Depends(get_current_user)) -> User:
    """To look at the pages of Enrollment: that department and the founder."""
    if not may_see_logins(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_new_students(user: User = Depends(get_current_user)) -> User:
    """To look at the page New students: the admin and the founder. Only the admin chooses a section (require_admin)."""
    if not may_see_new_students(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_timetable(user: User = Depends(get_current_user)) -> User:
    """To look at the timetable of the college: the admin, the founder, and a head of program (the own program)."""
    if not may_see_timetable(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_class_control(user: User = Depends(get_current_user)) -> User:
    """To look at the page Class control: the admin and the founder. Only the admin decides there (require_admin)."""
    if not may_see_class_control(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_employee(user: User = Depends(get_current_user)) -> User:
    """The own pages of everybody who works at the college: details and leave."""
    if user.role == "student":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_employees(user: User = Depends(get_current_user)) -> User:
    """To look at the page Employees: HR, the founder, management with this tick, and the admin (only teachers)."""
    if not may_see_employees(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_leave(user: User = Depends(get_current_user)) -> User:
    """To look at the page Leave: HR and the founder."""
    if not (is_hr(user) or is_founder(user)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_times(user: User = Depends(get_current_user)) -> User:
    """The arrival times of employees. Who may correct whose times is in services/staff_times.py."""
    if not may_see_times(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_screens(user: User = Depends(get_current_user)) -> User:
    """To look at the page QR screen: HR and the founder. Only HR changes something there (work_hr)."""
    if not (is_hr(user) or is_founder(user)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_departments(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """The short list of departments: HR, and the admin with the other settings of the college."""
    if not (is_hr(user) or is_admin(user)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    acting(db, user, FOUNDER if is_founder(user) else HR if is_hr(user) else ADMIN)
    return user


def require_leave_answers(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """Leave on the page Approvals: the founder, or management with the tick "Leave" (6.8)."""
    if not may_decide_leave(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    acting(db, user, FOUNDER if is_founder(user) else MANAGEMENT)
    return user


def require_salaries(user: User = Depends(get_current_user)) -> User:
    """To look at salaries: HR, the founder, and management with this tick."""
    if not may_see_salaries(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user


def require_salary_work(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """Writes amounts and bank accounts: HR, or the founder for the only person in HR (services/salary.py)."""
    if not (is_hr(user) or is_founder(user)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    acting(db, user, FOUNDER if is_founder(user) else HR)
    return user


def require_salary_answers(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """Agrees to salaries: the founder, or management with the tick "Salaries" (8.3)."""
    if not may_decide_salaries(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    acting(db, user, FOUNDER if is_founder(user) else MANAGEMENT)
    return user


def require_changes(user: User = Depends(get_current_user)) -> User:
    """The page Change history: the founder, management that may give access or answers requests, HR and the admin. A
    teacher finds the changes of their own classes (app.services.changes decides which)."""
    if not (is_admin(user) or is_hr(user) or may_manage_access(user) or may_decide_section(user) or may_decide_leave(user)
            or may_decide_salaries(user)
            or user.role == "teacher"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user
