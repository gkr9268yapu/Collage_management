"""The page Reports (Stage 13). Only counts: nothing here may ever carry a name, an ID or a mark."""
from app.schemas.applicants import LeftWhy
from app.schemas.common import OutModel


class SessionName(OutModel):
    id: int
    name: str
    running: bool


class Studying(OutModel):
    """Today, whatever session is chosen."""

    total: int
    women: int
    men: int
    other: int
    unknown: int  # the gender is not filled in
    on_break: int  # not in the total
    no_class: int  # in the total, but not in a class until now, so not "added" in any session


class SessionCounts(OutModel):
    id: int
    name: str
    studying: int  # at the end of the session; for the newest one: now. Only students with a class until then
    added: int
    dropped_out: int
    passed_out: int


class PlaceCount(OutModel):
    name: str
    count: int


class Province(PlaceCount):
    kind: str  # nepal / abroad (its places are countries) / unknown (not filled in)
    places: list[PlaceCount]  # the districts, the largest first


class SectionCounts(OutModel):
    id: int | None
    name: str | None  # None = no section yet
    studying: int
    added: int
    dropped_out: int
    passed_out: int


class ProgramCounts(OutModel):
    id: int
    code: str
    name: str
    sections: list[SectionCounts]


class ReportOut(OutModel):
    sessions: list[SessionName]  # to choose from, the newest first
    programs: list["ProgramName"]
    session_id: int | None  # the chosen one; None = the college has no session yet
    program_id: int | None  # None = all programs
    studying: Studying
    by_session: list[SessionCounts]  # up to five, the chosen one is the last
    provinces: list[Province]
    by_program: list[ProgramCounts]


class ProgramName(OutModel):
    id: int
    code: str
    name: str


ReportOut.model_rebuild()


# ---------- the tab Admission (Stage 14) ----------
class Steps(OutModel):
    asked: int  # everybody
    applied: int
    accepted: int
    enrolled: int  # has a login


class SessionSteps(Steps):
    id: int
    name: str


class ProgramSteps(Steps):
    id: int
    code: str
    name: str


class AskedGenders(OutModel):
    women: int
    men: int
    other: int
    unknown: int


class WhyNot(OutModel):
    why: LeftWhy
    count: int


class WaitingNow(OutModel):
    """Today, for all sessions together."""

    calls: int
    applications: int
    sections: int
    logins: int


class AdmissionReport(OutModel):
    sessions: list[SessionName]  # also planned ones, the newest first
    programs: list[ProgramName]
    session_id: int | None
    program_id: int | None
    by_session: list[SessionSteps]  # up to five, the chosen one is the last
    by_program: list[ProgramSteps]
    genders: AskedGenders  # everybody who asked for the chosen session
    provinces: list[Province]
    not_coming: list[WhyNot]
    waiting: WaitingNow
    no_session: int  # people who did not say when they want to start: in no session above
