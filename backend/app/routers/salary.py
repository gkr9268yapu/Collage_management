"""Salary (Stage 18). The rules: app/services/salary.py and salary_calc.py.

/salaries: HR prepares, sends and writes that it was paid; the founder and management with the tick "Salaries" look.
/salary-approvals: the founder, and management with the tick "Salaries" under Decide. /employees/{id}/salary: one person.
/me/salary: the own salary, when it is paid."""
import re
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_employee, require_salaries, require_salary_answers, require_salary_work, work_hr
from app.models import SalarySlip, User
from app.schemas.salary import (
    AccountIn,
    AgreeIn,
    AnswerIn,
    AskIn,
    ChooseTeacherIn,
    EmployeeSalaryOut,
    FixedIn,
    FixedUpdate,
    MySalaryOut,
    PaidIn,
    SalaryApprovalMonth,
    SalaryAsked,
    SalaryMonthOut,
    SendIn,
    SlipsIn,
    TermIn,
    UndoPaidIn,
)
from app.services import salary as svc
from app.services import salary_files as files
from app.services.salary_calc import first_of

router = APIRouter(tags=["salary"])
LIMIT, OFFSET = Query(50, ge=1, le=200), Query(0, ge=0)
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _pdf(db: Session, s: SalarySlip) -> Response:
    number = re.sub(r"[^A-Za-z0-9_-]+", "_", s.user.login_id)
    return Response(files.slip_pdf(db, s), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="salary_{s.month:%Y_%m}_{number}.pdf"', "Cache-Control": "no-store"})


# ---------- the list of a month ----------
@router.get("/salaries", response_model=SalaryMonthOut)
def month(month: date | None = None, user: User = Depends(require_salaries), db: Session = Depends(get_db)):
    """Without a month: the last one that is over."""
    return svc.month(db, user, first_of(month) if month else None)


@router.get("/salaries/excel")
def excel(month: date, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    """What is agreed or paid. Each download is in the change history."""
    m = first_of(month)
    return Response(files.excel(svc.for_excel(db, m), m), media_type=EXCEL,
                    headers={"Content-Disposition": f'attachment; filename="salaries_{m:%Y_%m}.xlsx"', "Cache-Control": "no-store"})


@router.post("/salaries/send", status_code=204)
def send(body: SendIn, background: BackgroundTasks, hr: User = Depends(work_hr), db: Session = Depends(get_db)):
    svc.send(background, db, hr, body)


@router.post("/salaries/take-back", status_code=204)
def take_back(body: SlipsIn, hr: User = Depends(work_hr), db: Session = Depends(get_db)):
    svc.take_back(db, hr, body.slip_ids)


@router.post("/salaries/paid", status_code=204)
def paid(body: PaidIn, background: BackgroundTasks, hr: User = Depends(work_hr), db: Session = Depends(get_db)):
    """Only written down: the college pays with its own bank."""
    svc.pay(background, db, hr, body)


@router.post("/salaries/paid/undo", status_code=204)
def undo_paid(body: UndoPaidIn, background: BackgroundTasks, hr: User = Depends(work_hr), db: Session = Depends(get_db)):
    svc.undo_paid(background, db, hr, body.slip_ids, body.reason)


@router.post("/salaries/teacher", status_code=204)
def choose_teacher(body: ChooseTeacherIn, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    """A class of two teachers, whose attendance the admin took."""
    svc.choose_teacher(db, user, body)


@router.get("/salaries/questions", response_model=list[SalaryAsked])
def questions(response: Response, answered: bool = False, limit: int = LIMIT, offset: int = OFFSET,
              user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    """What employees ask about their own salary."""
    found, total = svc.asked(db, user, answered, limit, offset)
    response.headers["X-Total-Count"] = str(total)
    return found


@router.post("/salaries/questions/{question_id}/answer", status_code=204)
def answer(question_id: int, body: AnswerIn, background: BackgroundTasks, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    svc.answer(background, db, user, question_id, body.answer)


@router.get("/salaries/{slip_id}/pdf")
def slip_pdf(slip_id: int, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    """With the bank account, so not for management."""
    return _pdf(db, svc.one_slip(db, slip_id))


# ---------- amounts and lines ----------
@router.post("/salaries/lines", status_code=204)
def add_lines(body: FixedIn, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    """An allowance, a deduction or the tax, for one person or for many at once."""
    svc.add_lines(db, user, body)


@router.patch("/salaries/lines/{line_id}", status_code=204)
def change_line(line_id: int, body: FixedUpdate, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    svc.change_line(db, user, line_id, body)


@router.delete("/salaries/lines/{line_id}", status_code=204)
def delete_line(line_id: int, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    svc.delete_line(db, user, line_id)


@router.get("/employees/{user_id}/salary", response_model=EmployeeSalaryOut)
def of_employee(user_id: int, user: User = Depends(require_salaries), db: Session = Depends(get_db)):
    return svc.of_employee(db, user, user_id)


@router.put("/employees/{user_id}/salary", response_model=EmployeeSalaryOut)
def write_term(user_id: int, body: TermIn, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    """A new amount from a month on. The old one stays for the months before."""
    svc.write_term(db, user, user_id, body)
    return svc.of_employee(db, user, user_id)


@router.delete("/employees/{user_id}/salary/{term_id}", response_model=EmployeeSalaryOut)
def delete_term(user_id: int, term_id: int, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    svc.delete_term(db, user, user_id, term_id)
    return svc.of_employee(db, user, user_id)


@router.put("/employees/{user_id}/bank-account", response_model=EmployeeSalaryOut)
def write_account(user_id: int, body: AccountIn, background: BackgroundTasks, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    svc.write_account(background, db, user, user_id, body)
    return svc.of_employee(db, user, user_id)


@router.delete("/employees/{user_id}/bank-account", response_model=EmployeeSalaryOut)
def delete_account(user_id: int, background: BackgroundTasks, user: User = Depends(require_salary_work), db: Session = Depends(get_db)):
    svc.write_account(background, db, user, user_id, None)
    return svc.of_employee(db, user, user_id)


# ---------- agreeing ----------
@router.get("/salary-approvals", response_model=list[SalaryApprovalMonth])
def approvals(answered: bool = False, user: User = Depends(require_salary_answers), db: Session = Depends(get_db)):
    return svc.approvals(db, user, answered)


@router.post("/salary-approvals/agree", status_code=204)
def agree(body: AgreeIn, background: BackgroundTasks, user: User = Depends(require_salary_answers), db: Session = Depends(get_db)):
    svc.agree(background, db, user, body)


@router.post("/salary-approvals/undo", status_code=204)
def undo_agree(body: SlipsIn, background: BackgroundTasks, user: User = Depends(require_salary_answers), db: Session = Depends(get_db)):
    svc.undo_agree(background, db, user, body.slip_ids)


@router.post("/salary-approvals/{slip_id}/ask", status_code=204)
def ask_hr(slip_id: int, body: AskIn, background: BackgroundTasks, user: User = Depends(require_salary_answers), db: Session = Depends(get_db)):
    svc.ask_hr(background, db, user, slip_id, body.question)


# ---------- the own salary ----------
@router.get("/me/salary", response_model=MySalaryOut)
def mine(user: User = Depends(require_employee), db: Session = Depends(get_db)):
    return svc.mine(db, user)


@router.get("/me/salary/{slip_id}/pdf")
def my_pdf(slip_id: int, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    return _pdf(db, svc.own_slip(db, user, slip_id))


@router.post("/me/salary/{slip_id}/questions", response_model=MySalaryOut, status_code=201)
def ask(slip_id: int, body: AskIn, background: BackgroundTasks, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    svc.ask(background, db, user, slip_id, body.question)
    return svc.mine(db, user)


@router.delete("/me/salary/questions/{question_id}", response_model=MySalaryOut)
def take_back_question(question_id: int, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    """Only until it is answered."""
    svc.take_back_question(db, user, question_id)
    return svc.mine(db, user)
