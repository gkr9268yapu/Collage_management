"""Resources: the documents and links of a class. The rules are in app.services.resources."""
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.access import SEE, get_offering_for_user
from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import User
from app.schemas.resources import ResourceEdit, ResourceOut, ResourcesOut
from app.services import notify
from app.services import resources as svc

router = APIRouter(tags=["resources"])
staff = require_role("admin", "teacher")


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
