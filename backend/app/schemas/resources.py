"""Resources: the documents and links of a class."""
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.academics import OfferingOut
from app.schemas.assignments import FileOut, PersonOut
from app.schemas.common import InModel, OutModel


Emoji = Literal["like", "heart", "idea", "thanks", "wow", "think"]  # the pages draw them


class Reaction(OutModel):
    counts: dict[Emoji, int]
    mine: Emoji | None


class ReactIn(InModel):
    emoji: Emoji | None  # None = take it away


class ResourceOut(OutModel):
    id: int
    offering_id: int
    title: str
    description: str | None
    file: FileOut | None  # a document...
    url: str | None  # ...or a link
    created_at: datetime
    i_opened: bool | None = None  # only for a student
    opened: int | None = None  # how many students opened it; only for the teachers of the class and the admin
    students: int | None = None  # ...of so many
    reactions: Reaction = Reaction(counts={}, mine=None)
    questions: int = 0
    open_questions: int = 0  # without an answer of the teacher


class OtherClass(OutModel):
    id: int
    section: str


class ResourcesOut(OutModel):
    documents: list[ResourceOut]
    links: list[ResourceOut]
    can_edit: bool
    can_react: bool  # a student, while the session runs
    other_classes: list[OtherClass]  # my other sections of this subject: "add it there too"
    max_file_mb: int


class ResourceEdit(InModel):
    title: str = Field(max_length=200)
    description: str | None = Field(None, max_length=500)
    url: str | None = Field(None, max_length=2000)  # only for a link


# ---------- who opened it ----------
class OpenedBy(OutModel):
    student: PersonOut
    first_at: datetime | None
    last_at: datetime | None
    emoji: Emoji | None


class OpenedOut(OutModel):
    id: int
    title: str
    opened: list[OpenedBy]
    not_opened: list[OpenedBy]
    can_remind: bool
    reminded_at: datetime | None


# ---------- questions ----------
class PostIn(InModel):
    body: str = Field(max_length=1000)


class RightIn(InModel):
    right: bool


class PostOut(OutModel):
    id: int
    author: PersonOut
    body: str | None  # None = the student removed the own question, but it has answers
    created_at: datetime
    changed_at: datetime | None
    from_teacher: bool  # or from the admin
    is_right: bool
    removed: bool
    can_change: bool
    can_remove: bool


class QuestionOut(OutModel):
    question: PostOut
    answers: list[PostOut]  # the right one first, then the teacher's, then the classmates'
    answered: bool


class QuestionsOut(OutModel):
    resource_id: int
    title: str
    questions: list[QuestionOut]  # newest first
    can_ask: bool
    can_answer: bool
    can_mark: bool


class OpenQuestion(OutModel):
    """On Home of a teacher."""

    id: int
    resource_id: int
    offering_id: int
    title: str  # of the document
    body: str
    author: str
    subject_code: str
    section_name: str
    created_at: datetime


# ---------- Reports, the tab Study material ----------
class MaterialClass(OutModel):
    offering: OfferingOut
    documents: int
    links: int
    students: int
    opened: int  # all openings that are possible: documents and links x students
    possible: int
    opened_percent: int | None
    questions: int
    open_questions: int


class MaterialGroup(OutModel):
    """A teacher or a course."""

    id: int
    name: str
    documents: int
    links: int
    opened_percent: int | None
    questions: int
    open_questions: int
    classes: list[MaterialClass]


class MaterialReport(OutModel):
    session_id: int | None
    session: str | None
    teachers: list[MaterialGroup]
    subjects: list[MaterialGroup]


class ResourceNumbers(OutModel):
    id: int
    title: str
    is_link: bool
    created_at: datetime
    opened: int
    students: int
    questions: int
    open_questions: int
