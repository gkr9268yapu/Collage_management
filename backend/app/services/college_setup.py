"""Put a college config file (app/core/college.py) into the database. Used by scripts/setup_college.py.

Safe to run again:
- First run: saves the college's name, rules, letter grades and programs.
- Later runs: update the name and import column names, and ADD programs, sections and subjects that
  are new in the file. Rules and letter grades are only the starting values, because the admin may have
  changed them in the app since; pass reset_rules=True to write the file's values again.
- Nothing is ever deleted or renamed in the database.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.college import CollegeConfig
from app.models import CollegeInfo, GradeScale, Program, Section, Setting, Subject
from app.services.settings import RULES


def _rule_text(key: str, value: float) -> str:
    return str(int(value)) if RULES[key][0] is int else format(value, "g")


def apply_config(db: Session, config: CollegeConfig, reset_rules: bool = False) -> list[str]:
    """Returns what was done, one line per change, in plain words."""
    done: list[str] = []
    info = db.get(CollegeInfo, 1)
    first_time = info is None
    c = config.college
    if first_time:
        info = CollegeInfo(id=1, name=c.name, short_name=c.short_name, app_id=c.app_id)
        db.add(info)
        done.append(f"College set to {c.name} ({c.short_name})")
    elif (info.name, info.short_name, info.app_id) != (c.name, c.short_name, c.app_id):
        done.append(f"College renamed from {info.name} to {c.name} ({c.short_name})")
        info.name, info.short_name, info.app_id = c.name, c.short_name, c.app_id
    if info.privacy_email != c.privacy_email:
        done.append(f"Privacy contact set to {c.privacy_email}" if c.privacy_email else "Privacy contact removed")
        info.privacy_email = c.privacy_email
    info.import_columns = config.import_columns or None

    if first_time or reset_rules:
        current = {s.setting_key: s for s in db.scalars(select(Setting))}
        for key, value in config.rules.items():
            text = _rule_text(key, value)
            if key in current:
                if current[key].setting_value != text:
                    done.append(f"Rule {key}: {current[key].setting_value} -> {text}")
                    current[key].setting_value = text
            else:
                db.add(Setting(setting_key=key, setting_value=text))
                done.append(f"Rule {key} = {text}")
        old = list(db.scalars(select(GradeScale)))
        new = [(x.letter.upper(), x.min_percent, x.points, x.description) for x in config.letter_grades]
        if sorted((g.letter, float(g.min_percent), float(g.points), g.description) for g in old) != sorted(new):
            for g in old:
                db.delete(g)
            db.flush()
            for letter, minimum, points, description in new:
                db.add(GradeScale(letter=letter, min_percent=minimum, points=points, description=description))
            done.append("Letter grades: " + ", ".join(f"{x[0]} from {x[1]:g}%" for x in new))

    programs = {p.code.upper(): p for p in db.scalars(select(Program))}
    for p in config.programs:
        program = programs.get(p.code.upper())
        if program is None:
            program = Program(code=p.code.upper(), name=p.name, total_credits=p.total_credits)
            db.add(program)
            db.flush()
            done.append(f"Program {program.code} added")
        sections = {s.name.upper() for s in db.scalars(select(Section).where(Section.program_id == program.id))}
        for name in p.sections:
            if name.upper() not in sections:
                db.add(Section(program_id=program.id, name=name.upper()))
                done.append(f"Section {program.code}-{name.upper()} added")
        subjects = {s.code.upper() for s in db.scalars(select(Subject).where(Subject.program_id == program.id))}
        for s in p.subjects:
            if s.code.upper() not in subjects:
                db.add(Subject(program_id=program.id, code=s.code.upper(), name=s.name, credits=s.credits))
                done.append(f"Subject {s.code.upper()} ({s.name}) added to {program.code}")
    db.commit()
    return done


def has_admin(db: Session) -> bool:
    from app.models import User
    return bool(db.scalar(select(func.count()).select_from(User).where(User.role == "admin")))
