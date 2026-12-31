"""The college config file (colleges/<code>/college.json): everything that makes one college's copy
of the app different. Read by scripts/setup_college.py (server) and scripts/college_app_config.py
(app build). The server itself reads the values from its database after setup.

Errors are explained in plain words, e.g.  rules.lp_weight: must be between 0 and 1.
"""
import json
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.core.student_fields import IMPORT_NAMES
from app.services.settings import RULES

# The columns our imports know, and names colleges often use for them (matched without case,
# spaces, dots, dashes and underscores). A college adds its own names under "import_columns".
IMPORT_FIELDS: dict[str, list[str]] = {
    **IMPORT_NAMES,  # the details of a student
    "student_no": ["student no", "student number", "roll no", "roll number", "roll", "registration no",
                   "reg no", "symbol no", "student id"],
    "employee_no": ["employee no", "employee number", "staff no", "staff id", "teacher id", "emp no"],
    "full_name": ["full name", "name", "student name", "teacher name", "staff name"],
    "email": ["email", "e-mail", "email address", "mail"],
    "phone": ["phone", "mobile", "mobile no", "phone no", "contact", "contact no"],
    "program_code": ["program code", "program", "programme", "programme code", "faculty"],
    "section_name": ["section name", "section", "group", "class section"],
    "batch_year": ["batch year", "batch", "intake", "intake year", "year"],
    "designation": ["designation", "position", "title", "post"],
    # employees (Stage 16)
    "kind": ["type", "employee type", "teacher or other", "category"],
    "position": ["position", "designation", "job title", "title", "post"],
    "department": ["department", "dept", "department name"],
    "work_time": ["full or part time", "full/part time", "work time", "employment", "full time or part time"],
    "first_day": ["first day at the college", "first day", "joined", "joined on", "joining date", "date of joining", "start date"],
    "pan": ["pan", "pan no", "pan number"],
    "contact_name": ["emergency contact: name", "emergency contact name", "emergency contact"],
    "contact_relationship": ["emergency contact: relationship", "emergency contact relationship", "relationship"],
    "contact_phone": ["emergency contact: phone", "emergency contact phone", "emergency phone"],
    "subject_name": ["subject name", "course name", "module name", "subject title", "course title", "name", "title"],
    "credits": ["credits", "credit", "credit hours", "credit hour", "cr"],
    "start_date": ["start date", "start", "first day", "starts", "from"],
    "end_date": ["end date", "end", "last day", "ends", "to"],
    "weeks": ["weeks", "week", "number of weeks", "no of weeks"],
    "class_days": ["class days", "class weekdays", "weekdays", "days"],
    "holidays": ["holidays", "holiday"],
    "session": ["session", "session name", "academic session", "term", "semester"],
    "hour": ["hour", "class hour", "period", "class no", "class number"],
    "start_time": ["start time", "class start", "time from", "from time"],
    "end_time": ["end time", "class end", "time to", "to time"],
    "room": ["room", "room no", "room number", "classroom", "class room"],
    "on_days": ["on days", "days", "weekdays", "class days", "day"],
    "subject_code": ["subject code", "subject", "course code", "module code", "code"],
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CollegeInfo(_Strict):
    name: str = Field(min_length=2, max_length=150)  # "MIT College"
    short_name: str = Field(min_length=1, max_length=10)  # "MIT", shown big in the app's header
    app_id: str  # the app's ID on the Play Store, e.g. np.edu.mit.app (one per college)
    color: str = "#1F3A5F"  # main colour, #RRGGBB
    logo: str | None = None  # a square PNG next to this file (at least 512x512), used for the app icon
    # the logo at the top of the home screen (any shape, e.g. a wide wordmark); none = short_name as text
    header_logo: str | None = None
    # The college's email for privacy questions (shown on the privacy page). Needed for a release app.
    privacy_email: str | None = Field(default=None, max_length=254)

    @field_validator("app_id")
    @classmethod
    def _app_id(cls, v: str) -> str:
        if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){2,}", v):
            raise ValueError("must look like np.edu.mit.app (lowercase words separated by dots, at least 3)")
        return v

    @field_validator("color")
    @classmethod
    def _color(cls, v: str) -> str:
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", v):
            raise ValueError("must be a colour like #1F3A5F")
        return v.upper()

    @field_validator("privacy_email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v is not None and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("must be an email address like office@college.edu")
        return v

    @field_validator("logo", "header_logo")
    @classmethod
    def _logo(cls, v: str | None) -> str | None:
        if v is not None and not v.lower().endswith(".png"):
            raise ValueError("must be a .png file")
        return v


class PortalInfo(_Strict):
    """The website (portal/). Everything is optional; the name, colour and logo come from "college"."""

    full_name: str | None = Field(default=None, max_length=150)  # "Model Institute of Technology"
    motto: str | None = Field(default=None, max_length=80)  # "Learn · Innovate · Excel", under Welcome Back!
    tagline: str | None = Field(default=None, max_length=120)  # at the bottom of the login page
    photo: str | None = None  # the campus, next to this file; none = a plain background in the college colour
    logo_light: str | None = None  # the logo for dark backgrounds (over the photo); none = the name as text

    @field_validator("photo", "logo_light")
    @classmethod
    def _picture(cls, v: str | None) -> str | None:
        if v is not None and not re.fullmatch(r"[A-Za-z0-9_\-.]+\.(png|jpe?g|webp)", v, re.IGNORECASE):
            raise ValueError("must be a .png, .jpg or .webp file next to college.json")
        return v


class ServerInfo(_Strict):
    # The address the app uses. https for real colleges; http only for this PC / the emulator.
    api_address: str = "http://10.0.2.2:8000"
    database: str = Field(default="mit_college", pattern=r"^[A-Za-z0-9_]{1,64}$")

    @field_validator("api_address")
    @classmethod
    def _address(cls, v: str) -> str:
        v = v.rstrip("/")
        if v.startswith("https://"):
            return v
        if re.match(r"^http://(10\.0\.2\.2|localhost|127\.0\.0\.1|192\.168\.\d+\.\d+)(:\d+)?$", v):
            return v  # development only (a release app refuses it)
        raise ValueError("must start with https:// (http:// is only for testing on this PC)")


class Letter(_Strict):
    letter: str = Field(min_length=1, max_length=5)
    min_percent: float = Field(ge=0, le=100)
    points: float = Field(ge=0, le=10)
    description: str | None = Field(default=None, max_length=255)


class SubjectInfo(_Strict):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=150)
    credits: float | None = Field(default=None, ge=0, le=100)


class ProgramInfo(_Strict):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=150)
    total_credits: float | None = Field(default=None, gt=0, le=999)
    sections: list[str] = []
    subjects: list[SubjectInfo] = []

    @model_validator(mode="after")
    def _unique(self):
        if len({s.upper() for s in self.sections}) != len(self.sections):
            raise ValueError(f"{self.code}: a section is listed twice")
        if len({s.code.upper() for s in self.subjects}) != len(self.subjects):
            raise ValueError(f"{self.code}: a subject code is listed twice")
        return self


DEFAULT_LETTERS = [
    Letter(letter="A", min_percent=90, points=4.0, description="Excellent"),
    Letter(letter="B", min_percent=80, points=3.0, description="Very good"),
    Letter(letter="C", min_percent=70, points=2.0, description="Good"),
    Letter(letter="D", min_percent=60, points=1.0, description="Pass"),
    Letter(letter="F", min_percent=0, points=0.0, description="Fail"),
]


class CollegeConfig(_Strict):
    college: CollegeInfo
    portal: PortalInfo = PortalInfo()
    server: ServerInfo = ServerInfo()
    rules: dict[str, float] = {}  # starting values; the admin can change them later in the app
    letter_grades: list[Letter] = Field(default_factory=lambda: list(DEFAULT_LETTERS))
    programs: list[ProgramInfo] = []
    import_columns: dict[str, list[str]] = {}  # our column -> this college's names for it

    @field_validator("rules")
    @classmethod
    def _rules(cls, v: dict[str, float]) -> dict[str, float]:
        for key, value in v.items():
            if key not in RULES:
                raise ValueError(f"unknown rule {key!r}; known rules: {', '.join(sorted(RULES))}")
            kind, lo, hi = RULES[key]
            if not lo <= value <= hi:
                raise ValueError(f"{key} must be between {lo:g} and {hi:g}")
            if kind is int and value != int(value):
                raise ValueError(f"{key} must be a whole number")
        if v.get("dq_per_week_min", 0) > v.get("dq_per_week_max", 20):
            raise ValueError("dq_per_week_min cannot be more than dq_per_week_max")
        return v

    @field_validator("letter_grades")
    @classmethod
    def _letters(cls, v: list[Letter]) -> list[Letter]:
        if not v:
            raise ValueError("give at least one letter")
        if len({x.letter.upper() for x in v}) != len(v):
            raise ValueError("each letter only once")
        if len({x.min_percent for x in v}) != len(v):
            raise ValueError("two letters start at the same percent")
        if 0 not in [x.min_percent for x in v]:
            raise ValueError("one letter must start at 0 (the lowest grade)")
        return sorted(v, key=lambda x: -x.min_percent)

    @field_validator("programs")
    @classmethod
    def _programs(cls, v: list[ProgramInfo]) -> list[ProgramInfo]:
        if len({p.code.upper() for p in v}) != len(v):
            raise ValueError("a program code is listed twice")
        return v

    @field_validator("import_columns")
    @classmethod
    def _columns(cls, v: dict[str, list[str]]) -> dict[str, list[str]]:
        for field in v:
            if field not in IMPORT_FIELDS:
                raise ValueError(f"unknown column {field!r}; known: {', '.join(IMPORT_FIELDS)}")
        return v


class ConfigError(Exception):
    """The config file has a problem; str(error) explains it in plain words."""


def _plain(e: ValidationError) -> str:
    lines = []
    for err in e.errors():
        where = ".".join(str(p) for p in err["loc"]) or "(file)"
        msg = err["msg"].removeprefix("Value error, ")
        if err["type"] == "extra_forbidden":
            msg = "is not a known setting (check the spelling)"
        elif err["type"] == "missing":
            msg = "is missing"
        lines.append(f"  - {where}: {msg}")
    return "\n".join(lines)


def load_config(path: str | Path) -> tuple[CollegeConfig, Path]:
    """Read and check the config file. Returns (config, the folder it is in)."""
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"{path.name} is not valid JSON (line {e.lineno}, column {e.colno}): {e.msg}") from None
    try:
        config = CollegeConfig.model_validate(data)
    except ValidationError as e:
        raise ConfigError(f"{path.name} has problems:\n{_plain(e)}") from None
    folder = path.parent
    for key in ("logo", "header_logo"):
        name = getattr(config.college, key)
        if name and not (folder / name).is_file():
            raise ConfigError(f"{path.name} has problems:\n  - college.{key}: {name} not found in {folder}")
    for key in ("photo", "logo_light"):
        name = getattr(config.portal, key)
        if name and not (folder / name).is_file():
            raise ConfigError(f"{path.name} has problems:\n  - portal.{key}: {name} not found in {folder}")
    return config, folder
