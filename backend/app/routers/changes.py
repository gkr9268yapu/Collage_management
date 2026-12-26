"""Change history: who changed what, and reverting it (Stage 11b). The rules are in app.services.changes."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_changes
from app.models import User
from app.schemas.changes import ChangeDetail, ChangeKind, ChangeOut, RevertIn
from app.services import changes as svc

router = APIRouter(prefix="/changes", tags=["change history"])


@router.get("", response_model=list[ChangeOut])
def list_changes(
    response: Response,
    search: str | None = Query(None, max_length=100),
    kind: ChangeKind | None = None,
    first: date | None = None,
    last: date | None = None,
    area: Literal["office", "classes"] | None = None,
    offering_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    actor: User = Depends(require_changes),
    db: Session = Depends(get_db),
):
    """The newest first. The founder sees everything, the admin all classes and what admins changed, a teacher
    their own classes. `area`: only the work of the office, or only the work in classes."""
    found, total = svc.find_changes(db, actor, search and search.strip(), kind, first, last, area, offering_id,
                                    limit, offset)
    response.headers["X-Total-Count"] = str(total)
    return found


@router.get("/{change_id}", response_model=ChangeDetail)
def one_change(change_id: int, actor: User = Depends(require_changes), db: Session = Depends(get_db)):
    """The old and the new values, and what a revert would do."""
    return svc.detail(db, actor, change_id)


@router.post("/{change_id}/revert", response_model=ChangeDetail)
def revert(change_id: int, body: RevertIn, background: BackgroundTasks, actor: User = Depends(require_changes), db: Session = Depends(get_db)):
    """Puts the old values back. The revert is a new line in the history, with its reason."""
    new_id = svc.revert(db, actor, change_id, body.reason)
    svc.tell_students(background, db, new_id)
    return svc.detail(db, actor, new_id)
