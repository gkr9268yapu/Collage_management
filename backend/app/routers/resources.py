"""Resources: the documents and links of a class. The rules are in app.services.resources."""
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.access import SEE, get_offering_for_user
from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import User
from app.schemas.resources import (
    OpenedOut,
    PostIn,
    QuestionsOut,
    ReactIn,
    Reaction,
    ResourceEdit,
    ResourceOut,
    ResourcesOut,
    RightIn,
)
from app.services import notify, resource_people, resource_questions
from app.services import resources as svc

router = APIRouter(tags=["resources"])
staff = require_role("admin", "teacher")
student_only = require_role("student")
DONE = status.HTTP_204_NO_CONTENT


@router.get("/offerings/{offering_id}/resources", response_model=ResourcesOut)
def class_resources(offering_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.resources_of(db, user, get_offering_for_user(db, user, offering_id, SEE))


@router.post("/offerings/{offering_id}/resources", response_model=ResourceOut, status_code=201)
def add_resource(
    offering_id: int,
    background: BackgroundTasks,
    title: str = Form(""),
    description: str | None = Form(None),
    url: str | None = Form(None, description="a web address, or send a file"),
    file: UploadFile | None = File(None),
    also_in: str = Form("", description="my other sections of this subject: class ids, comma separated"),
    user: User = Depends(staff),
    db: Session = Depends(get_db),
):
    """One document (up to 50 MB) or one link. The students of the class get a notification."""
    offering = get_offering_for_user(db, user, offering_id)
    try:
        others = [int(x) for x in also_in.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "also_in must be class ids") from None
    made = svc.add(db, user, offering, title, description, url, file, others)
    for resource, of in made:
        notify.on_resource(background, db, resource, of)
    return svc.resource_out(made[0][0])


@router.put("/resources/{resource_id}", response_model=ResourceOut)
def change_resource(resource_id: int, body: ResourceEdit, user: User = Depends(staff), db: Session = Depends(get_db)):
    """The name, the description and (for a link) the address, in this class only."""
    return svc.resource_out(svc.change(db, user, resource_id, body))


@router.delete("/resources/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_resource(resource_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    svc.remove(db, user, resource_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- who opened it, and the emojis (Stage 19) ----------
@router.post("/resources/{resource_id}/opened", status_code=DONE)
def was_opened(resource_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """A link was tapped. For a file the server knows it itself (GET /files/{id}). Only a student counts."""
    resource_people.was_opened(db, user, resource_id)
    return Response(status_code=DONE)


@router.get("/resources/{resource_id}/opened", response_model=OpenedOut)
def who_opened(resource_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The teachers of the class, the admin and the founder."""
    return resource_people.who_opened(db, user, resource_id)


@router.post("/resources/{resource_id}/remind", response_model=OpenedOut)
def remind(resource_id: int, background: BackgroundTasks, user: User = Depends(staff), db: Session = Depends(get_db)):
    """One notification to those who have not opened it, at most once in 24 hours."""
    resource, offering, people = resource_people.remind(db, user, resource_id)
    notify.on_not_opened(background, db, resource, offering, people)
    return resource_people.who_opened(db, user, resource_id)


@router.put("/resources/{resource_id}/reaction", response_model=Reaction)
def react(resource_id: int, body: ReactIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    return resource_people.react(db, user, resource_id, body.emoji)


# ---------- questions and answers ----------
@router.get("/resources/{resource_id}/questions", response_model=QuestionsOut)
def questions(resource_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return resource_questions.questions_of(db, user, resource_id)


@router.post("/resources/{resource_id}/questions", response_model=QuestionsOut, status_code=201)
def ask(resource_id: int, body: PostIn, background: BackgroundTasks, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """The teachers of the class get a notification."""
    q, resource, offering = resource_questions.ask(db, user, resource_id, body.body)
    notify.on_question(background, db, q, resource, offering, None)
    return resource_questions.questions_of(db, user, resource_id)


@router.post("/questions/{post_id}/answers", response_model=QuestionsOut, status_code=201)
def answer(post_id: int, body: PostIn, background: BackgroundTasks, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    """The teachers of the class, the admin and classmates. Who asked gets a notification."""
    a, resource, offering, asked_by = resource_questions.answer(db, user, post_id, body.body)
    notify.on_question(background, db, a, resource, offering, asked_by)
    return resource_questions.questions_of(db, user, resource.id)


@router.put("/questions/{post_id}", status_code=DONE)
def change_post(post_id: int, body: PostIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """My own question or answer."""
    resource_questions.change(db, user, post_id, body.body)
    return Response(status_code=DONE)


@router.delete("/questions/{post_id}", status_code=DONE)
def remove_post(post_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """My own one; the teachers of the class and the admin any (the Change history can bring that back)."""
    resource_questions.remove(db, user, post_id)
    return Response(status_code=DONE)


@router.put("/questions/{post_id}/right", status_code=DONE)
def mark_right(post_id: int, body: RightIn, user: User = Depends(staff), db: Session = Depends(get_db)):
    """The teacher says that this answer is right, or takes that back."""
    resource_questions.mark_right(db, user, post_id, body.right)
    return Response(status_code=DONE)
