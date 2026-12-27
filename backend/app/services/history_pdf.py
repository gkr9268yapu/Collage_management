"""The academic history as a PDF (A4)."""
from datetime import date

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from app.core.config import BACKEND_DIR
from app.core.student_fields import STUDY_STATUS
from app.schemas.history import HistoryOut

FONTS = BACKEND_DIR / "app" / "assets" / "fonts"
WIDTHS = (24, 82, 18, 16, 18, 32)  # code, course, credits, mark, GPA, status = 190 mm
STATUS = {"enrolled": "Enrolled", "waiting": "Waiting for grade", "completed": "Completed", "dropped_out": "Dropped out", "not_finished": "Not finished"}
BLUE, GREY, LINE = (20, 90, 140), (110, 110, 110), (205, 205, 205)


def _n(value: float | None, digits: int = 2) -> str:
    return "–" if value is None else f"{value:.{digits}f}"


def _gpa(gpa: float | None, letter: str | None) -> str:
    return "–" if gpa is None else f"{gpa:.2f} GPA" + (f" ({letter})" if letter else "")


def day(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


class _Pdf(FPDF):
    printed = ""

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Arimo", size=8)
        self.set_text_color(*GREY)
        self.cell(130, 5, self.printed)
        self.cell(0, 5, f"Page {self.page_no()} of {{nb}}", align="R")


def make(h: HistoryOut, college: str, today: date) -> bytes:
    pdf = _Pdf(format="A4")
    pdf.printed = f"Printed from the college app on {day(today)}. Not an official transcript."
    pdf.add_font("Arimo", "", FONTS / "Arimo-Regular.ttf")
    pdf.add_font("Arimo", "B", FONTS / "Arimo-Bold.ttf")
    pdf.set_title(f"Academic History – {h.student.full_name}")
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_page()

    def line(text: str, size: float = 10, style: str = "", color=(0, 0, 0), height: float = 5.5) -> None:
        pdf.set_font("Arimo", style, size)
        pdf.set_text_color(*color)
        pdf.multi_cell(0, height, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def row(cells: list[str], style: str = "", color=(0, 0, 0)) -> None:
        pdf.set_font("Arimo", style, 9)
        pdf.set_text_color(*color)
        for i, (text, width) in enumerate(zip(cells, WIDTHS)):
            while pdf.get_string_width(text) > width - 2 and len(text) > 2:  # a long name must not run into the next
                text = text[:-2].rstrip() + "…"
            pdf.cell(width, 6, text, align="R" if i in (2, 4) else "C" if i == 3 else "L")
        pdf.ln(6)
        pdf.set_draw_color(*LINE)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())

    line(college, 12, "B", GREY, 6)
    line("Academic History", 18, "B", BLUE, 10)
    line(f"{h.student.full_name}  ·  {h.student.student_no}", 11, "B")
    line(f"{h.program.code}  {h.program.name}" + (f"  ·  started {day(h.program.started)}" if h.program.started else ""))
    if h.program.status_on:
        line(f"{STUDY_STATUS[h.program.status]}, {day(h.program.status_on)}")
    pdf.ln(2)
    total = f" / {_n(h.program.total_credits)}" if h.program.total_credits else ""
    line(f"Overall average: {_gpa(h.gpa, h.letter)}        Credits earned: {_n(h.credits)}{total}", 11, "B")
    if h.credits_missing:
        line("Courses without credits are not in the average.", 9, "", GREY)
    if not h.sessions:
        pdf.ln(4)
        line("No sessions yet.", 10, "", GREY)

    for s in h.sessions:
        if pdf.will_page_break(17 + 6 * (len(s.courses) + 1)):  # keep a session together
            pdf.add_page()
        pdf.ln(4)
        line(s.name, 11, "B", BLUE, 7)
        row(["Code", "Course", "Credits", "Mark", "GPA", "    Status"], "B", GREY)
        for c in s.courses:
            row([c.code, c.name, _n(c.credits, 1), c.letter or "–", _n(c.points), "    " + STATUS[c.status]])
        row(["TOTAL", "credits earned", _n(s.credits), "", _n(s.gpa), f"    {s.letter or ''}"], "B")
    return bytes(pdf.output())
