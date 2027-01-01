"""The privacy policy page: https://<college domain>/privacy (public; the Play Store needs its address).

Filled with the college's name and privacy email from the college_info table (scripts/setup_college.py).
The college is responsible for the data and answers privacy questions; the text says so.
Plain HTML, no scripts, no outside fonts or trackers.
"""
from html import escape

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import CollegeInfo
from app.services import files

router = APIRouter(tags=["privacy"])

LAST_UPDATED = "2 January 2027"  # change when the text below changes

_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Privacy policy · {name}</title>
<style>
body{{font:16px/1.6 system-ui,sans-serif;max-width:44rem;margin:0 auto;padding:1.5rem;color:#1b1b1b}}
h1{{font-size:1.6rem;margin-bottom:.2rem}} h2{{font-size:1.15rem;margin-top:1.8rem}}
.small{{color:#555;font-size:.9rem}} li{{margin:.25rem 0}}
</style></head><body>
<h1>Privacy policy</h1>
<p class="small">{name} app · last updated {updated}</p>

<p>This app is used by <b>{name}</b> for attendance, assignments, marks and class announcements.
<b>{name} is responsible for your data</b> and decides who has an account. This page explains what is
stored, who can see it and what you can ask for.</p>

<h2>What is stored</h2>
<ul>
<li><b>Your account:</b> name, login ID (student or employee number), program and section, and any
contact details the college entered (email, phone). For students also the details of the college's
enrollment form: date of birth, gender, ethnic group, ID numbers, addresses, emergency contacts and how
the student came to the college. Only the office and the student see them, never the teachers. When a student drops out, passes out or comes back,
the date and the reason are kept too; the teachers see the status and the date, not the reason. Your password is stored only in a protected (hashed) form that nobody can read back.</li>
<li><b>If you asked about the college or applied:</b> your name, phone number, the program you want, notes of the
calls, and the documents you gave (for example a copy of the citizenship card and a marksheet). When you become a
student, these details become your record. Only the admission office and the founder can open the documents.</li>
<li><b>If you work at the college:</b> the details that HR or you wrote (date of birth, gender, address, emergency contact,
position, working days, national ID and PAN) and your leave with its reason. Only HR, the founder and you see the national
ID and the PAN. The reason of a leave is seen by HR and by the people who approve it.</li>
<li><b>If you work at the college, when you arrive and leave:</b> the time of each scan of the QR code at the door, the kind of
phone (for example "App on Android") and a number that stands for this phone, so that one phone does not scan for two people.
You, HR, the founder and those of the management who are allowed to see your times, and any correction with its reason. The
server compares the network of your phone with the network of the college. It does not save where you are.</li>
<li><b>If you work at the college, your salary:</b> the amount, allowances, deductions and tax, each month that was paid, and your
questions about it. You, HR, the founder and those of the management who are allowed to see salaries. Your bank account is seen
only by you, HR and the founder. The app never sends money.</li>
<li><b>Your study records:</b> attendance, assignment and discussion answers and the files you hand
in, marks, feedback and grades.</li>
<li><b>Documents and links of your classes:</b> for students, when you opened each one for the first and the last time, the emoji
you gave, and your questions and answers. Your class reads your questions and answers with your name. Your teachers, the admin and
the founder see which documents you have opened. It never changes your marks.</li>
<li><b>Announcements:</b> chat messages, files and photos sent in your classes, and poll votes. For notices, whether you have
opened them: the writer and the admin see that.</li>
<li><b>Your phone:</b> if you allow notifications, a notification address for your phone (a push
token). The app keeps you logged in on your phone for up to 30 days.</li>
<li><b>Your logins:</b> for each phone or browser its kind (for example "Chrome on Windows"), the first and last
time, and the network address. You see this list yourself and can log out each one. It does not contain your
place. A device that is logged out and not known any more is deleted from the list.</li>
<li><b>Security logs:</b> the time and network address of requests and failed logins, to protect
accounts.</li>
</ul>
<p>The app uses the <b>camera</b> only on the page Scan of employees, to read the QR code at the door. No picture is saved
or sent. The code is read on the phone by a part of Google (ML Kit), which can send Google technical data about how this
part works, not the picture.</p>
<p>The app does <b>not</b> use your location, contacts, camera roll (except files you pick to send),
advertising, or tracking and analytics tools.</p>

<h2>Who can see it</h2>
<ul>
<li><b>Students</b> see only their own records, and the announcements of their own classes.</li>
<li><b>Teachers</b> see only the students and records of the classes they teach.</li>
<li><b>College administrators</b> can see and manage all records of students and classes, to run the college. Of a teacher they
also see the days of a leave, not the reason.</li>
<li><b>People of the office</b> see only what the founder of the college allows them, for their work. The founder, and
those who are allowed to, can read the records of all students without changing them. The reception sees the names,
phone numbers and missed classes of students who are absent.</li>
</ul>
<p>Your data is <b>not sold</b> and not shared for advertising. It is stored on the college's server.
Notifications are delivered by Google Firebase Cloud Messaging, which receives the notification text
(at most a short preview; marks are never included) and your phone's notification address.
People who manage the college (for example administrators) get a code by email when they log in on a new device;
these emails are delivered by the email provider of the college.</p>

<h2>How long it is kept</h2>
<p>Records are kept while the college uses the app, so past sessions and marks stay available.
Files and photos that were deleted or replaced, and earlier versions of the work you handed in, are kept for
{days} days, so a mistake can be put right. Then they are deleted for good. The documents of
a person who was not accepted are deleted after the same time. A chat message that was removed
can't be brought back.
When you leave, the college can deactivate your account; it can then no longer be used to log in.
Backup copies of the server are kept for a limited number of days and then deleted.</p>

<h2>How it is protected</h2>
<p>All traffic between the app and the server is encrypted (https). Logins are locked for a while after
repeated wrong passwords, and the server checks every request against your role.</p>

<h2>Your choices and questions</h2>
<p>You can turn notifications off in your phone's settings at any time. To see, correct or delete your
data, or for any privacy question, contact {name}: {contact}</p>
</body></html>
"""


@router.get("/privacy", response_class=HTMLResponse)
def privacy(db: Session = Depends(get_db)):
    """No login needed."""
    info = db.get(CollegeInfo, 1)
    name = escape(info.name) if info else "the college"
    if info and info.privacy_email:
        email = escape(info.privacy_email)
        contact = f'<a href="mailto:{email}">{email}</a>.'
    else:
        contact = "please ask the college office."
    return HTMLResponse(_PAGE.format(name=name, updated=LAST_UPDATED, contact=contact, days=files.keep_days(db)))
