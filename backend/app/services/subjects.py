"""Many subjects of one program at once, from a file or pasted rows (see services/table_import.py)."""
from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import commit_or_409
from app.models import Program, Subject
from app.schemas.academics import SubjectImportResult, SubjectImportRow, SubjectIn
from app.services.table_import import read_table


def import_subjects(db: Session, program: Program, content: bytes, preview: bool = False) -> SubjectImportResult:
    """All-or-nothing: if any row has a problem, nothing is saved and every problem is listed."""
    table = read_table(db, content, ["subject_code", "subject_name"], ["credits"])
    known = {c.upper() for c in db.scalars(select(Subject.code).where(Subject.program_id == program.id))}
    seen: dict[str, int] = {}
    new: list[SubjectIn] = []
    errors: list[dict] = []
    for line, row in table.rows:
        try:
            subject = SubjectIn(program_id=program.id, code=row["subject_code"], name=row["subject_name"],
                                credits=row.get("credits") or None)
        except ValidationError as e:
            errors.append({"line": line, "error": "; ".join(f"{x['loc'][0]}: {x['msg']}" for x in e.errors())})
            continue
        if subject.code in seen:
            errors.append({"line": line, "error": f"subject_code {subject.code} repeated (line {seen[subject.code]})"})
        elif subject.code in known:
            errors.append({"line": line, "error": f"subject_code {subject.code} already exists in {program.code}"})
        seen.setdefault(subject.code, line)
        new.append(subject)
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {"message": "Nothing was imported", "errors": errors})
    if not preview:
        db.add_all(Subject(**s.model_dump()) for s in new)
        commit_or_409(db, "A subject code already exists in this program")
    return SubjectImportResult(created=[SubjectImportRow(code=s.code, name=s.name, credits=s.credits) for s in new],
                               preview=preview, columns=table.columns)
