# Emulator test checklist

Try these on the emulator before a release (or after a big change). Tick each box.
Logins used below: admin, teacher **T001** (teaches IT101 section N), a student of IT101 N.

## Everyone
- [ ] Log in with ID + password. Wrong password → "Wrong login ID or password".
- [ ] Type a wrong password 10 times → "Too many wrong passwords… locked". The admin's password
      reset unlocks it.
- [ ] Theme toggle (light/dark) in the header.
- [ ] Avatar → profile → change password → log out → log in again with the new password.
- [ ] Close the app, turn off Wi-Fi, open it: the saved profile shows with an "Offline" notice.
      Other screens say they need internet (there is no offline attendance anymore).

## Admin
- [ ] Course: create a session (dates, class weekdays, a holiday), see the class-day count.
- [ ] Course: add a subject, a section, a class; set the class's attendance marks (e.g. 50).
- [ ] Teachers / Students: add one, reset a password, deactivate and reactivate.
- [ ] Students: mark one as dropped out (last day, reason) → the login page says "Your account is closed", the student is gone
      from the sheet of today, and the history says "Dropped out". Bring back → the login works again.
- [ ] Students (website): mark two as passed out together → they can log in, but not hand in, reply or vote. Revert it in the
      change history → they are back in their classes.
- [ ] Import (menu → Import): choose an Excel (.xlsx) file, and once paste rows copied from Excel.
      The preview shows the columns read (e.g. "Roll No → student_no") and who will be added; Cancel
      saves nothing, Import adds them and offers the passwords file.
- [ ] Course → menu → Import timetable: the counts are shown first, then imported.
- [ ] Assign a teacher to a class and enroll a whole section.
- [ ] Students → tap a student: profile with private details, session picker, Edit button.
- [ ] Session status: Mark completed, Reopen, Back to planned (each asks first).
- [ ] Grade: set the mark parts of a subject; publish / unpublish grades after the session ends.
- [ ] Course → Programs → a program → Edit: set the credits to finish (e.g. 120). Set each subject's credits.
- [ ] Students → tap a student → Academic history: the same page the student sees, with the PDF.
- [ ] Announcement: open any subject → section → chat; remove a message.

## Teacher (T001)
- [ ] Attendances: today opens directly; tap boxes P → LP → A; Save. Long-press → choose or
      "Student details".
- [ ] Menu: Pick a date (a holiday or weekend is refused), See all, Summary & marks, Export CSV.
- [ ] Assignments: create an assignment and a DQ, publish, mark a submission, waive a late cut.
- [ ] Grade: gradebook with the total so far, type class-activity marks, person icon → student details.
- [ ] Grade → Extra parts: add Class participation 10, type marks, rename it (marks stay), remove it (asks first).
- [ ] Course: the subjects and shortcuts.
- [ ] Announcement: subject → section → send text, a photo, a file, a poll; see who voted;
      remove a student's message.
- [ ] Open a student of another teacher's class (not possible from the app; the server refuses).

## Student
- [ ] Attendances: % bar, "X of N class days", all weeks with holidays (no marks shown).
- [ ] Assignments: hand in text + a file; see the late cut; DQ forum after posting.
- [ ] Grade: every week with its DQs and assignment, "–" without a mark, and the total so far; the letter only after the session ends and is published.
- [ ] Assignments: every week of the session is listed, an empty one says "Not added yet".
- [ ] Grade → Academic history: GPA and credits at the top, every session with its total; Download PDF saves a file that opens.
- [ ] Course: subjects and marks.
- [ ] Announcement: unread badge, reply, vote, change the vote, remove own message.
- [ ] A completed session's chat is read-only.
- [ ] A new message: open the class chat directly, not from the bell → the red number on the bell goes away too. The same for an assignment, marked work, published grades, a new document and a request.
- [ ] Send a PDF in a chat: its first page, pages and size show in the message (website and app); a click opens it. A Word file shows a card without a picture.
- [ ] Home (student): the blue card shows DQs and Assignments not handed in; swipe between them; SUBMIT opens the work; due within 24 h is red. After handing in, it disappears.
- [ ] Home (teacher): today's classes with TAKE ATTENDANCE; after saving attendance it shows a green TAKEN.
- [ ] Home (admin): "Attendance today · X of Y classes taken" and "Work due this week".
- [ ] Nothing upcoming: the card is one line and the tiles move up. Dark mode looks right.
- [ ] ☰ menu: every feature opens; Dark mode switch; Log out asks first. Bottom bar: Search, 🔔, Profile open.
- [ ] 🔔 (no Firebase needed): a teacher publishes work → the student's bell shows a red 1; the list shows it bold with a dot; opening the bell makes the number go away by itself; tapping opens the work; on the next visit nothing is bold.
- [ ] 🔔 teacher: a student hands in → "<name> submitted <title>" in the bell (no phone pop-up); changing the answer adds nothing.
- [ ] 🔔 admin: class messages appear in the bell.
- [ ] 🔔 student: a teacher marks your work → "Your work was marked: …" (no mark in the text); tapping opens it. Changing the mark tells you again.
- [ ] Open Assignments, Grade, Course...: the top bar and the bottom bar stay, only the content between them scrolls.
      Profile, posting an answer, chat, forms and taking attendance have no bottom bar.
- [ ] Search (bottom bar): student finds own subjects/assignments/DQs only; teacher also finds own students; admin finds students, teachers, subjects, classes. Each result opens its page. One letter shows nothing.
- [ ] Student → Teachers tile: the teachers of this session's subjects with designation and email (no phone); tap → the class chat; ✉ opens the mail app.
- [ ] ☰ → Edit profile (teacher; a student only changes the photo): change email and phone → saved, still there after closing the app. Someone else's email → "already used".
- [ ] Add a photo (also a sideways phone photo and a PNG) → it shows upright and square in the header, menu, profile, chat (beside your messages for others), lists. Remove it → initials again.
- [ ] A student in another class can't see the photo (initials only). Admin → the student's page → Remove photo works.
- [ ] ☰ → Notification settings: student sees 3 switches, teacher 1, admin none. Turn "Class messages" off → no pop-up for a new message, but it is still in the bell.
- [ ] Profile → Privacy policy opens the college's page in the browser.
- [ ] Import docs\samples\students.csv → "Save passwords as Excel" → the .xlsx opens on the phone with Name, Login ID, Temporary password, Valid until.
- [ ] A temporary password older than 7 days is refused ("has expired"); Reset password gives a working one.

## Push notifications (needs the Firebase files, see DEPLOYMENT.md 5b)
- [ ] After login the phone asks to allow notifications (Android 13+).
- [ ] A teacher's chat message reaches the class's students (lock screen shows a short preview);
      the sender gets nothing.
- [ ] A new published assignment reaches the class; a draft doesn't.
- [ ] Tapping a notification opens that chat / assignment.
- [ ] After logout the phone gets nothing more.

## Answers like Word
- [ ] Copy a page from Word (title in the centre, bullets, numbers, double spacing, a reference with a hanging
      indent) and paste it with Ctrl+V in the web app, then on a phone: the format stays.
- [ ] "Word file": pick a .docx on a phone → the box shows it with its fonts, spacing and hanging references.
- [ ] A new answer starts in Times New Roman 12, double spacing, first line moved in; the font menu has Word's names.
- [ ] APA 7 menu → "Make the whole answer APA 7": headings bold, references hanging; undo brings it back.
- [ ] The eye shows how others will see it; the hanging reference has its first line at the edge.
- [ ] Pull the bar under the box: it gets taller. Full screen → write → Done: the text is still there.
- [ ] Post it: a classmate (after posting) and the teacher see the format; an old answer still shows.
- [ ] Change the answer: the box opens with the format.

## Requests and leave (website and app)
- [ ] Student: ask for one day, for several days, and for some classes of one day, with and without a photo or PDF; it shows "Waiting"
- [ ] A second request for the same day is refused; a waiting request can be taken back
- [ ] A day that has passed, or a class whose attendance was taken today, is marked "Sent late"
- [ ] Admin: the number of waiting requests shows in the menu; approve one, refuse one with a reason; the student gets the answer
- [ ] Teacher: the sheet shows "Approved leave" and starts with A; "Mark the others present" leaves it; P can still be chosen
- [ ] Teacher: the reason and the file are nowhere to be seen
- [ ] Student: the attendance page shows the missed day as leave, and the marks count it as absent
- [ ] Admin: revert an answer in Change history; the request waits again and the student is told

## Section change and study break (website and app)
- [ ] Student: ask for a section change and for a study break; the same kind can't be asked for twice while it is open
- [ ] Admin: "Check and send on" shows what happens with every class; the student reads what to do; the admin has no "Agree" button
- [ ] Founder and management with this right: "Approvals" shows the number; agree to one, refuse one with a reason
- [ ] Home of the founder (website and app): a new request is under "New, still with the admin", without its reason; after "send on" it is under "Waiting for your approval"; after the answer under "Answered lately"
- [ ] Somebody who sent a request on sees why they can't answer it; management without this right has no such page
- [ ] Section change from the next session: this session stays in the old section, planned classes change
- [ ] Section change now, matched by week: attendance and marks are in the new class (7.5 of 10 becomes 15 of 20)
- [ ] The section in the student's form is locked; an import with another section says so
- [ ] Study break: running classes show "Study break" without a grade, the GPA is the same, the login only reads
- [ ] The student asks to come back; the admin approves with a section; the student's page shows the break and its days
- [ ] Revert an approved section change: section, classes, attendance and marks are as before, and the request waits again

## Absent today (website: Reception and admin)
- [ ] Give somebody the level Reception: their menu has only Home, Absent today and Settings; the phone app sends them to the website
- [ ] Teacher marks A, LP and P: only the A is on the list, one line also when two classes are missed; there are no marks
- [ ] A student with a waiting leave is under "Leave waits"; refuse it: "To call"; approve it: not on the list any more
- [ ] Write a reason, and "No answer" for another; correct one: the old text is under "Written before"
- [ ] "Written for the wrong student": the student is on the list again
- [ ] Open an earlier day; the next day Reception can't correct the old result, the admin can
- [ ] Founder: Change history, "Calls of Reception", revert one

## Reports (website: founder, management with the tick, admin, Level 1)
- [ ] Give somebody Level 1: their menu has only Home, Reports and Settings, and no name of a student is anywhere
- [ ] Women, men, other and not filled in together are the number of students studying now
- [ ] Write a student as dropped out: Studying now goes down by 1, Dropped out goes up by 1. Revert it: both are as before
- [ ] Choose a program and an older session: the numbers and the last bar change
- [ ] Students over time: last number + who is not in a class yet = Studying now. Write a student as dropped out with a day of the last session: only the numbers from that session on go down
- [ ] Fill in the province of one student: Address filled in goes up by 1
- [ ] Look at it on a big screen, zoomed out, on a laptop and on a phone, light and dark: no empty half, nothing cut
- [ ] Dark mode: open a list (Program, Session, a list in a form). It is dark with light text
- [ ] Click a province: its districts. Click a program: its sections. The last line adds everything up
- [ ] Download Excel: the same numbers, without names
- [ ] App, founder: Reports shows the same numbers as the website, in light and dark mode. Choose a program, touch a province and a program
- [ ] App, Level 1: no Reports in the app, only on the website
- [ ] Student form (website and app): choose a province, then only its districts can be chosen. Write India as country: both can be typed
- [ ] Import a file with a wrong district: nobody is added, and you see the row

## Student records (website: Level 2, founder, management with the tick)
- [ ] Give somebody Level 2: their menu has Home, Students and Settings. Students shows everybody who studies, ten on a page
- [ ] Try the search and each filter, also "Added in" with a session. "Clear all" brings everybody back
- [ ] Open a student: details, GPA, history, days and marks are there, "Save as PDF" works, and there is no button to change anything
- [ ] Back: the list is as you left it
- [ ] Founder: Reports, click some numbers (Women, a province, a district, Added, a section): the list has exactly that many students
- [ ] Management with only the tick for reports, and Level 1: the numbers in Reports can't be clicked, and /portal/records says the page does not exist
- [ ] A student with an approved leave: Level 2 sees "approved leave" on the day, not the reason

## From the first question to the login (website: Inquiry, Admission, admin, Enrollment)
- [ ] People and access: give three made-up people the levels Inquiry, Admission and Enrollment. Each sees only Home, the own page (and Results), Settings
- [ ] Inquiry: Add inquiry with name, phone, program. The same phone again: a question with the first name
- [ ] Write a call with a next day: the person moves to "Later". "Not coming" with a reason, then open again
- [ ] Send to admission, then "Take it back", then send again
- [ ] Admission: the person is there with the notes. "Accept student" is closed until all documents are added and ticked
- [ ] Remove a file and bring it back. Refuse with a reason, then Undo. Accept
- [ ] Admin: Courses, Programs and subjects, a program: give a section 1 seat. New students: tick two people and choose it: "The section is full"
- [ ] The teacher of that section sees the new student with "No ID yet" and can take attendance
- [ ] Before attendance: "Put back in the list" works. After attendance it says that a section change is needed
- [ ] Enrollment: tick the student without "Confirmed": a warning with the name. Make the login, print or save it
- [ ] The student logs in with the ID and the first password, chooses a password, and sees the classes and the attendance
- [ ] Before the first login: correct the ID, make a new password, close the login (the student waits again with the same ID)
- [ ] A student who dropped out: "Bring back" with a reason. The student is in New students, keeps the ID, and Enrollment opens the login
- [ ] College settings, Documents for admission: add one and take it away again
- [ ] Founder: sees Inquiries, Applications, New students and Logins, without a button to change something
- [ ] Reports, tab Admission (website and app): the numbers are the same as in Results; Download Excel has no names
- [ ] App, admin: New students: tick, choose the section, put back

## Timetable, class control, substitute (website and app)
- [ ] Admin, College settings: write the class hours. Change one: the classes that use it follow
- [ ] Admin, Timetable: give a class an hour and a room; give Friday another room; two classes in one room show a warning
- [ ] Teacher and student: Timetable shows the own week, and Home shows the time and room of today
- [ ] Class control: move one class to Saturday. The student gets one notification and one message, sees the class on both days, and the total of class days stays the same
- [ ] The teacher takes the attendance of the moved class on Saturday; it counts
- [ ] Cancel a class without a new day: the warning says one class less; the total goes down by one, full attendance is still 68 marks
- [ ] A whole day for everybody ("All classes"), with "Choose the day later": the classes wait in the record until a day is chosen
- [ ] Another teacher takes a class of today: they can take the attendance today, and open nothing else of the class
- [ ] Take back: the class is as before, and everybody is told
- [ ] The founder sees Timetable and Class control and has no buttons there

## Employees and leave (website and app)
- [ ] Founder, Access: give one person the level HR, and one person Management with the ticks "Leave" and "Employees"
- [ ] HR, Employees: add a guard with a login ID; the first password is shown once, and the guard can log in to website and app
- [ ] HR: open a teacher: details, classes and timetable. "Details missing" lists who is not complete
- [ ] HR: Departments: add one, change its name; the employees follow
- [ ] HR: import `docs/samples/employees.csv`: the check shows wrong rows before anything is saved
- [ ] Admin: opens a teacher and sees no national ID and no PAN; other employees are not there
- [ ] Teacher, My details: change the phone number; the position can't be changed
- [ ] Teacher, My leave: ask from Friday to Monday; Saturday and Sunday are not counted. Half a day uses 0.5
- [ ] HR, Leave: change the kind, write a note, send for approval. There is no button to refuse
- [ ] More days than are left: the first are paid, the rest with deduction; with a reason all are paid
- [ ] Management: Approvals, Leave of employees: approve one, refuse one with a reason. The employee gets a notification
- [ ] The leave of the HR person goes directly to Approvals
- [ ] Admin: a notification says which classes need a teacher; one click in Class control chooses them. A teacher on leave is not offered
- [ ] Leave for tomorrow that nobody answered: Class control shows "Leave not confirmed"
- [ ] Refuse a leave whose class has a substitute: the class goes back to the first teacher, and both are told
- [ ] The employee takes an approved leave back before its first day: the paid days are free again
- [ ] HR: Left the college, with yesterday as the last day: the login is closed. Bring the person back: the login works again

## Arrival times (website and app)
The scan needs the installed app on a phone with a camera. Everything else can be tried on the website.
- [ ] HR, QR screen: add "Main door", open the link on a tablet or another computer: the code changes every 2 seconds
- [ ] Open the same link a second time: "used already". A new link stops the old tablet
- [ ] App, Scan: "Good morning, arrived 9:52". A second scan in the evening: "Left 17:04"
- [ ] A photo of the code, sent to somebody: refused after some seconds
- [ ] Mobile data instead of the college Wi-Fi: "not on the network of the college"
- [ ] Two people with one phone on the same day: the second one is refused
- [ ] Another phone than usual: the scan counts, and HR sees "Other phone"
- [ ] 10 minutes after the start is on time, 11 minutes is late. A part-time teacher is never late
- [ ] HR, Today: here, late, not here yet, on leave, left. The search finds a person
- [ ] Employee, My times: "I forgot to scan" with a time and a reason; take it back; send it again
- [ ] HR, Missing records: confirm one, refuse one with a reason, write another time. The employee gets a notification
- [ ] HR writes a time alone: the employee sees who wrote it and why. "Take back" shows the scans again
- [ ] HR can't correct the own times; the founder can. Management with only the tick "Employees" sees no buttons
- [ ] HR gives one person other work hours; old days stay as they were
- [ ] A class without attendance for more than 7 days: HR confirms that it was taught, then the admin adds the attendance
- [ ] 10 minutes after the start of the first class without a scan: the teacher gets a reminder (the reminder job must run)

## Salary (website and app)
Needs HR, a founder and two employees with arrival times. The list of a month can be sent when the month is over.
- [ ] HR, one employee, tab Salary: write the amount, a travel allowance for every month, tax, and the bank account. The person gets a notification about the account
- [ ] A part-time teacher: an amount for each class, and another one for one subject. A part-time cleaner: an amount for each day
- [ ] HR, Salary: everybody is in the list, with "Ready" or "Open question". A click on a line shows the days behind it
- [ ] Check one full-time salary by hand: amount / 30 for a day, 3 late days = half a day, allowance not reduced
- [ ] An open question leads to the place where it is answered; after that the person is ready
- [ ] Add a line for many: a festival allowance for everybody in one month
- [ ] HR sends the list; HR takes one person back, corrects, sends again
- [ ] Founder, Approvals, Salaries: special cases first. Agree to all; ask HR about one person. HR answers and sends that person again
- [ ] Founder takes the yes back before it is paid. After "paid" this is not possible
- [ ] HR marks as paid: the employee gets a notification without an amount, and sees the month in My salary
- [ ] My salary: lines, PDF slip with the logo, a question to HR, the answer. Another employee can't see it
- [ ] HR: "It was not paid" with a reason: the founder gets a notification, and the month is gone from My salary
- [ ] Correct an arrival time of a month that is paid: the next month has a line "Correction of ..."
- [ ] Excel list (website): opens in Excel, and the download is in the change history
- [ ] HR can't agree and can't change the own amount; management with only "See salaries" has no buttons and no bank account; the admin sees nothing but the own salary

## Notices, opened documents and questions (website and app)
Needs an admin, two teachers, a founder and some students in two sections.
- [ ] Admin, Announcement, New notice: choose everybody, a program, a section, a subject, single classes. The number of people changes each time
- [ ] Tick "Also all other employees": Reception and HR get it too, without the tick they don't
- [ ] A student who is in two chosen classes gets the notice and the notification once
- [ ] Notice with a photo, a PDF, a web address, and a date: the date stands on Home until the day is over
- [ ] A teacher can choose only the own classes. Founder, HR and students have no button New notice
- [ ] "Opened by 1 of 9" grows when a student opens Notices; a click shows the names, not opened first
- [ ] Change a notice: it says "Changed" and is new again. Remove it: gone for everybody; bring it back in the change history
- [ ] Student opens a PDF, downloads another one, taps a link: the teacher sees all three with the time; the student sees only the own ticks
- [ ] Teacher: Remind; the button is gone for a day; only students who have not opened it get the notification
- [ ] Emoji: give one, change it, take it away. The teacher sees the names, classmates only the numbers
- [ ] Student asks a question: the teacher gets a notification and sees it on Home. Classmate answers, teacher answers, the asker gets both
- [ ] Teacher marks the answer of a classmate as right, and takes the mark away
- [ ] Teacher removes a question: bring it back in the change history. A student removes the own one: it is gone
- [ ] An old session and a student on a study break: everything can be read, nothing can be written
- [ ] Founder and admin, Reports, Study material: by teacher, by course, down to the names. Management doesn't have this tab

## Files inside the app
- [ ] Teacher and admin: a student's PDF opens inside the app, all pages scroll, pinch zooms; the page number shows.
- [ ] A JPG/PNG opens and zooms; a .txt shows as text; a Word/Excel file says it can't be shown and Save works.
- [ ] The same in the web app (needs internet for PDF.js) and for a student's own files and chat files.

## The portal (website, http://<this PC>:8000/portal/)
- [ ] The login page shows the college's photo, logo and motto; a wrong password says so
- [ ] Reload the page: still logged in. Log out: the Back button shows nothing. A second tab is logged out too
- [ ] Student: Dashboard with the upcoming activities on top ("No upcoming activity" when empty), course cards below, hand in an answer (paste from Word), attendance calendar, grades, academic history PDF, vote
- [ ] Teacher: take attendance, edit a day, publish an assignment, mark an answer, publish grades, send a file in the chat
- [ ] Admin: find a student, add one, import an Excel file, reset a password, add a class, change a setting
- [ ] A student who types the address of an admin page gets "not for your account"
- [ ] The moon/sun beside the bell: every page is readable in dark, also after a reload; a student's answer stays a white page
- [ ] Settings in the bottom-left corner (on a phone: tap your picture): look, profile, password, pop-ups, log out; admin: College settings
- [ ] Teacher and admin: choose another session at the top of Attendance, Assignments, Grades, Courses and Announcements
- [ ] Import sessions: the check shows the right dates, class days and holidays; they arrive as Planned
- [ ] Import subjects in a program: a wrong row adds nothing; the second try adds them all
- [ ] Passwords (Students and Teachers): the Excel has new passwords, the old ones stop working, people with their own password are not listed
- [ ] A class shows when each student joined and their class days; attendance before "Start session" shows a warning
- [ ] A new class shows all weeks of its session; a DQ added in week 3 appears for students under Week 3, a draft does not
- [ ] On a computer at 100% zoom: login and every page look compact, text is easy to read, nothing is cut off; also on a small laptop and a very wide screen
- [ ] In every list the numbers and words stand in the middle under their titles; the name is on the left
- [ ] Student: Attendance shows the days of each subject, Grades shows the parts of each total
- [ ] Marking: open the answer of a student, then click another page in the menu: the page opens (it was white before)
- [ ] On a phone: the menu opens, tables scroll sideways, nothing is cut off

## A new college (before handing it over)
- [ ] `college.json` checked: `python -m scripts.setup_college ...` shows no problems.
- [ ] `.\build_college.ps1 <code>`: the app shows the college's short name and colour.
- [ ] On the server: `https://<domain>/health` is ok, `/api/v1/college` shows the right name, `/docs` is off.
- [ ] A backup file appears in `deploy/backups/`, and a restore was tried once.
