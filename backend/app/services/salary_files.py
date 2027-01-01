"""The salary slip as a PDF, and the list for the bank and the accountant as an Excel file (Stage 18)."""
import io
from datetime import date

from fpdf.enums import XPos, YPos
from PIL import Image
from sqlalchemy.orm import Session

from app.models import CollegeInfo, SalarySlip
from app.portal import logo_file
from app.services import employees
from app.services.attendance import today
from app.services.history_pdf import BLUE, FONTS, GREY, LINE, _Pdf, day
from app.services.salary_calc import money, month_name

STATE = {"sent": "Waits for an answer. Not paid yet", "agreed": "Agreed. Not paid yet"}


def slip_pdf(db: Session, s: SalarySlip) -> bytes:
    info, u = db.get(CollegeInfo, 1), s.user
    pdf = _Pdf(format="A4")
    pdf.printed = f"Printed from the college app on {day(today())}."
    pdf.add_font("Arimo", "", FONTS / "Arimo-Regular.ttf")
    pdf.add_font("Arimo", "B", FONTS / "Arimo-Bold.ttf")
    pdf.set_title(f"Salary slip – {month_name(s.month)}")
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_page()

    def line(text: str, size: float = 10, style: str = "", color=(0, 0, 0), height: float = 5.5) -> None:
        pdf.set_font("Arimo", style, size)
        pdf.set_text_color(*color)
        pdf.multi_cell(0, height, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def pair(name: str, value: str) -> None:
        pdf.set_font("Arimo", size=10)
        pdf.set_text_color(*GREY)
        pdf.cell(45, 6, name)
        pdf.set_text_color(0, 0, 0)
        pdf.multi_cell(0, 6, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def rule() -> None:
        pdf.set_draw_color(*LINE)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())

    if logo := logo_file():
        picture = Image.open(logo)
        picture.thumbnail((700, 300))  # sharp on paper, and the file stays small
        pdf.image(picture, x=pdf.w - pdf.r_margin - 50, y=pdf.t_margin, w=50, h=18, keep_aspect_ratio=True)
    line(info.name if info else "College", 12, "B", GREY, 6)
    line("Salary slip", 18, "B", BLUE, 10)
    line(month_name(s.month), 12, "B")
    pdf.ln(4)
    pair("Name", f"{u.full_name}  ·  {u.login_id}")
    if position := employees.position_of(u):
        pair("Position", position)
    if u.employee and u.employee.pan:
        pair("PAN", u.employee.pan)
    if s.account:
        pair("Bank account", f"{s.account['bank']}, {s.account['account_number']}, {s.account['account_name']}")
    pair("Paid on", day(s.paid_on) if s.paid_on else STATE[s.status])
    pdf.ln(5)
    rule()
    for x in s.lines:
        pdf.set_font("Arimo", size=10)
        pdf.set_text_color(0, 0, 0)
        text = x["name"] + (f"  ({x['note']})" if x["note"] else "")
        pdf.set_y(pdf.get_y() + 1.3)
        # the amount first: a long name may need more lines
        pdf.cell(0, 5.5, money(x["amount"]), align="R", new_x=XPos.LMARGIN, new_y=YPos.TOP)
        pdf.multi_cell(140, 5.5, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_y(pdf.get_y() + 1.3)
        rule()
    if s.carry < 0:
        line(f"Rs {money(-s.carry)} could not be taken from this month and goes to a later month.", 9, "", GREY, 7)
    pdf.ln(1)
    pdf.set_font("Arimo", "B", 12)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(120, 9, "Paid out" if s.status == "paid" else "To be paid out")
    pdf.cell(0, 9, f"Rs {money(s.total)}", align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    return bytes(pdf.output())


HEAD = ("Employee no.", "Name", "Bank", "Name of the account", "Account number", "PAN", "Tax (Rs)", "To pay (Rs)", "State")


def excel(slips: list[SalarySlip], month: date) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = f"{month:%B %Y}"
    sheet.append(HEAD)
    for s in slips:
        account, pan = s.account or {}, s.user.employee.pan if s.user.employee else None
        sheet.append([s.user.login_id, s.user.full_name, account.get("bank"), account.get("account_name"), account.get("account_number"), pan,
                      float(s.tax), float(s.total), "Paid" if s.status == "paid" else "Agreed"])
        for cell in sheet[sheet.max_row][:6]:
            if cell.value is not None:
                cell.data_type = "s"  # Excel must never read a name as a formula
    last = len(slips) + 1
    sheet.append([None, "Together", None, None, None, None, f"=SUM(G2:G{last})", f"=SUM(H2:H{last})"])
    for cell in (*sheet[1], *sheet[last + 1]):
        cell.font = Font(bold=True)
    for i, width in enumerate((14, 28, 24, 28, 22, 14, 14, 16, 10), 1):
        sheet.column_dimensions[get_column_letter(i)].width = width
    for column in "GH":
        for cell in sheet[column][1:]:
            cell.number_format = "#,##0.00"
    for column in "AEF":  # numbers with a zero at the front stay as they are
        for cell in sheet[column]:
            cell.number_format = "@"
    sheet.freeze_panes = "A2"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
