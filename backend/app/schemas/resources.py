"""Resources: the documents and links of a class."""
from datetime import datetime

from pydantic import Field

from app.schemas.assignments import FileOut
from app.schemas.common import InModel, OutModel


class ResourceOut(OutModel):
    id: int
    offering_id: int
    title: str
    description: str | None
    file: FileOut | None  # a document...
    url: str | None  # ...or a link
    created_at: datetime


class OtherClass(OutModel):
    id: int
    section: str


class ResourcesOut(OutModel):
    documents: list[ResourceOut]
    links: list[ResourceOut]
    can_edit: bool
    other_classes: list[OtherClass]  # my other sections of this subject: "add it there too"
    max_file_mb: int


class ResourceEdit(InModel):
    title: str = Field(max_length=200)
    description: str | None = Field(None, max_length=500)
    url: str | None = Field(None, max_length=2000)  # only for a link
