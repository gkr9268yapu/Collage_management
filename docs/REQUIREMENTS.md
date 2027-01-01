# Project: MIT College Management App (Mobile)

## Your role
You are a senior mobile and backend engineer and mentor. I am building this app from scratch for learning and testing, and later want to sell it to a college. Explain briefly what each step does and why, then give complete, working code. Build ONE stage at a time (see "Build stages") and wait for my confirmation before moving on.

## What I'm building
A mobile app for a college with three separate roles: Student, Teacher and Admin. It handles attendance, assignments and marks, student details, subject-wise class announcements, and course/user management. The UI is a tile-based home screen under an "MIT" header (see screenshots).

## Tech and constraints
- Mobile: Flutter (Android first, iOS later). Recommend a better option only if you have a strong reason.
- Backend: REST API with a relational database (recommend PostgreSQL or MySQL), JWT auth, role-based access control enforced on the server.
- The app must be standalone first. Keep all college-specific data access behind an adapter/service layer so that a college portal (e.g. Moodle) can be connected later without rewriting the app.
- Design the data model so it works for a new college with no existing system and for one that already has a portal.

## Roles and access rules
| Role | Can do |
|---|---|
| Admin | Full control: courses, subjects, teachers, students, all records, announcements, grades |
| Teacher | Only sees students, attendance, assignments and details for the subjects/sections assigned to them |
| Student | Sees only their own attendance, assignments, marks, courses and announcements |

**More access levels (Stage 11a, added 2026-12-25, website only):** founder, management, admin, head of program, level 1 (numbers), level 2 (student records), inquiry, admission, enrollment, reception and HR. One person can have several. The founder gives them; the pages for each level come with the later parts of Stage 11 and after.

**Status of a student (Stage 12a, added 2026-12-27):** studying, dropped out or passed out; only the admin changes it. Dropped out closes the login, passed out can only read. Only the office changes the phone and email of a student.

**Requests of students (Stage 12b part 1, added 2026-12-28):** a student asks for leave for one day, several days or some classes of one day; the admin approves or refuses. Approved leave counts as absent and is shown as leave. Teachers see only "Approved leave", never the reason.

**Section change and study break (Stage 12b part 2, added 2026-12-28):** the student asks, the admin checks it and sends it on, the founder or management with this right agrees. Nobody answers their own request. A section normally changes from the next session on; for a change now the admin decides about the marks, and the attendance goes along. During a study break the student can only read and ask to come back. The longest break is a setting; every break stays on record.

**Absent today, for Reception (Stage 12b part 3, added 2026-12-28):** Reception calls students who are absent without an approved leave, once a day, also when all classes are missed. While a leave request waits nobody calls; when it is refused the student comes on the list. Reception sees the name, section, phone numbers and missed classes, no marks. It writes the reason or "No answer" and can correct it on the same day; old texts stay in the history. Reception and the admin can open earlier days. Website only.

**Reports (Stage 13 part 1, added 2026-12-29):** a page with numbers only, without names, for the founder, management with this right, the admin and Level 1: students studying now with women and men, added, dropped out and passed out for the last five sessions, provinces and districts (permanent address), and each program with its sections, students studying at the end of each session, and how many addresses are filled in. A student counts as added in the first session in which they are in a class. Province and district of a student are chosen from the list of Nepal; for another country they are typed. In the website, with an Excel download, and in the app for the founder, the admin and management with this right that also approves; Level 1 uses the website.

**Student records, Level 2 (Stage 13 part 2, added 2026-12-29):** Level 2, the founder, and management with the tick for student records read the record of every student: details, every session with days, marks and grades, GPA, status history and study breaks, and save the academic history as a PDF. They can change nothing. The list has a search and filters (program, section, status, province, and who was added, dropped out or passed out in a session), ten students on a page. In Reports a click on a number opens the list of these students, for who may see student records. Not shown: chats, the reason and the files of a leave, salaries, employees and ratings. Website only. The admin keeps the page Students.

**Dashboard on Home of the founder (added 2026-12-29):** the founder, and management with the right to decide them, see on Home, in the website and in the app, which section changes and study breaks wait for their approval, which new ones are still with the admin, and the last answers.

**Inquiry, admission, enrollment (Stage 14, added 2026-12-30):** one person goes from the first question to the login. Inquiry writes who asked, calls again and sends the person to admission. Admission collects the documents (the admin chooses which are needed) and accepts or refuses. The admin finds accepted students under New students and chooses the section; a section can have a number of seats, and a full section is a warning. Enrollment makes the student ID (the next free number, can be changed) and the login; "the accounts office confirmed" is only yes or no, and a missing yes is a warning. Before that the teacher sees "No ID yet" and can take attendance. A student who comes back after dropping out goes the same way and keeps the ID. Documents are open only for Admission and the founder. The founder looks at everything and changes nothing here. Reports has a second tab, Admission, with numbers only. Website; New students and Reports also in the app.

**Timetable, class control, substitute teacher (Stage 15, added 2026-12-30):** each class has a time and a room for the whole session, from the college's list of class hours or typed freely; a single weekday can be different. Teacher and student see their own week, the admin changes everything, the founder looks, and a head of program with the tick "see" looks at the own program. In Class control the admin moves or cancels one class, a section, a class time, a subject or a whole day, to any day and time until the end of the session, or lets another teacher take it. This is possible until the class starts; less than one day before is a warning; afterwards it is a correction with a reason. A moved class counts on its new day, so 100% attendance stays 68 marks. A cancelled class does not count. The substitute can only take the attendance, only on that day. The class gets a message and everybody a notification. Everything can be taken back. Website and app.

**Employees and leave (Stage 16, added 2026-12-31):** HR adds and changes everybody who works at the college; the admin can still add teachers as a backup. An employee has personal details, a position, a department, full or part time, working days and a first day. Only HR, the founder and the person see the national ID and the PAN. When somebody stops, HR writes the last day and the reason, and the login closes after it. Every employee may use the app, with only the own pages. An employee asks for leave: whole days or half a day, paid or with deduction. Only working days count. HR checks it and sends it on, then the founder, or management with the tick "Leave", approves or refuses it. Part-time employees have no paid days. The admin is told which classes then need another teacher; if a leave is still open one day before the class, the admin can already choose one. A refused leave gives the classes back. Paid days (12), sick days (0) and the first day of the leave year (1 January) are settings, because the college has not answered yet. No money before Stage 18. Website and app.

**Arrival times (Stage 17, added 2027-01-01):** every employee scans a QR code at the door of the college when arriving and leaving. The code changes every 2 seconds and works only on the network of the college. Late is counted from the work hours, which HR can change for one person; 10 minutes are allowed. The leaving time is only a record. Who forgot to scan sends the time with a reason, and HR confirms it. HR can also write a time or mark a day as absent, with a reason that stays visible. The times of HR people are corrected by the founder or management. The teacher gets a reminder after the class has started. A class without attendance can be confirmed by HR after 7 days. No GPS, no fingerprint, no money.

**Salary (Stage 18, added 2027-01-02):** HR writes the amount of each employee: for a month, for a part-time teacher for each class (one subject can have another amount), for other part-time people for each day worked. HR adds additions, deductions and tax, for one month or for every month, and the bank account. At the end of the English month the system calculates every salary. Leave with deduction and absence without leave reduce it; 3 late days cost half a day (a setting). HR sends the list, and the founder, or management with the tick "Salaries", agrees or asks HR about one person. Special cases such as a new amount come first. Then HR pays with the bank and marks it as paid. Every employee sees only the own paid months, with a slip as PDF, and can ask HR about them. A change after the list was sent comes as a correction into the next month. HR and the founder can download an Excel list on the website; each download is in the change history. Nobody agrees to the own salary. The system sends no money and calculates no tax. Website and app.

**Notices, opened documents and questions (Stage 19, added 2027-01-02):** the admin writes a notice to everybody, or to chosen programs, sections, subjects or classes; a teacher only to the own classes. It can have a photo or a file, and a date that stands on Home until that day is over. All notices are in one chat "Notices", where nobody answers. The writer and the admin see who has opened it. For each document and link the teacher sees which students have opened it, and can remind the others once a day; students are told so on the page. Students give one of six emojis, and ask questions that the whole class reads with the name; the teacher and classmates answer, and the teacher can mark one answer as right. The admin and the founder see the study material by teacher and by course in Reports. None of this changes marks, attendance or the timetable. Website and app.

Access is enforced on the server, not just hidden in the UI. A teacher must never be able to fetch data for a subject they are not assigned to.

## Login and session
- Three separate logins: Student, Teacher, Admin.
- Session lasts 30 days. After the first successful login, the app verifies the login offline.
- (Added on 26 December 2026) The founder, management, admin and HR need a code by email when they log in on a new phone or browser. It is then known for 90 days (a setting). They also get 10 backup codes. Everybody sees where they are logged in and can log out each device. SMS can come later.
- Profile page: tapping the circular avatar (top right) shows the user's details and role-specific options (change password, logout, etc.).
- Theme toggle (light/dark) in the header.

## Home screens (tile grid)
- **Admin (7 tiles):** Attendances, Assignments, Students, Course, Announcement, Grade, Teachers
- **Teacher (5 tiles):** Attendances, Assignments, Course, Grade, Announcement
- **Student (4 tiles):** Attendances, Assignments, Course, Announcement (add a Grade/Marks tile or show marks inside Course; students must be able to see marks)

## Features

### 1. Attendance
- Teachers take attendance only for their own subjects and sections.
- Opening the Attendance portal shows TODAY's attendance directly, with no scrolling to find the date.
- Each student has a square box with their initial; tap it to cycle or choose: **P** (Present), **LP** (Late Present), **A** (Absent).
- Three-dot menu (top right): "See all" (full attendance history), plus other useful options (edit past date with permission rules, export, summary, filter by section).
- Attendance converts to marks automatically: 100% attendance = 68 marks, proportional (marks = attendance score / total sessions x 68). LP weight is configurable (default 0.5). These marks count toward the subject's total mark.
- Students see their attendance record and percentage.
- Offline: ONLY teachers can mark attendance offline. Data is stored on the phone and auto-syncs when the internet returns, with conflict handling. Everything else is online-only.

### 2. Assignments and marking
- Teachers create assignments for their subject/section, review student submissions, give marks and feedback.
- Students see assignment details, questions, status and marks.
- Structure supports 8-week terms, where each week has one assignment plus 2 to 3 discussion questions (DQ). Keep this configurable for other colleges.

### 3. Student details
- Teachers and admin can tap a student ID to open that student's profile (basic details, attendance, assignments, marks).
- Teachers only see students assigned to their subject.

### 4. Announcement portal (class messaging)
- Works like a WhatsApp-style group chat per subject and section.
- Flow: Teacher opens Announcement, sees their subjects (e.g. 2 subjects), picks a subject (e.g. Information Technology), sees its sections (e.g. N and M), picks a section and chats with all students of that subject and section. Another subject (e.g. Basic of Python) can have different sections (J, K, L).
- A "+" button lets teachers send files and study materials, photos, and polls.
- Students read and write messages and vote in polls. Admin can view and moderate all announcements.

### 4b. Resources (added 2026-12-23, website and app)
- Every subject has a Resources page with documents (PDF, PowerPoint, ...) and links to online tools.
- Teachers (own classes) and the admin add them; the students of the class open and download them.

### 5. Admin: course and user management
- Teachers are added in the Teachers portal; students in the Students portal. Students are added by program, and so are teachers.
- Programs and subjects: for example BIT has 10 subjects, BBA 14, MBA 10. Admin creates a new course or selects subjects from a program's subject list.
- Admin assigns teachers to subject + section, and enrolls students by program and section, with an easy UI (bulk select, search, filters, CSV import).
- Admin sees and controls all records, subjects, courses, teachers, students and announcements.

### 6. Grades
- Total subject mark = attendance marks + other components (assignments, exams, etc.). Component weights are configurable per subject by admin.
- Teachers enter and edit marks for their subjects; students see their own marks and attendance percentage.

## Build stages (do one at a time)
1. Architecture, folder structure, database schema (ER diagram + tables), API list
2. Backend: auth, roles, admin APIs (programs, subjects, teachers, students, enrollments)
3. Flutter app shell: login, role-based home tiles, profile, theme toggle
4. Attendance (online), then offline mode + sync
5. Assignments and grades
6. Student details and permissions testing
7. Announcement portal (chat, files, polls)
8. Testing, security review, deployment, app store checklist
9. Later: optional college portal (Moodle) integration

## How to respond
- Start with Stage 1 only. Show your plan and any assumptions, ask me at most a few key questions, then proceed.
- Give full file paths and complete code, not snippets with gaps.
- Tell me exactly how to run and test each stage before we continue.