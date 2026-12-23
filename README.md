# College Management App

A complete college management system: a **Flutter mobile app** and a **web portal** (React) for students, teachers
and admins, backed by a **FastAPI + MySQL** server. It covers attendance, assignments and discussion questions, grades, class chat with
polls, notifications and search. It is built so that each college gets its own branded copy (name, colour, logo)
from one config file.

<p align="center">
  <img src="docs/ui/10a/student.png" width="240" alt="Student home: upcoming work">
  <img src="docs/ui/10a/teacher_dark.png" width="240" alt="Teacher home in dark mode: today's classes">
  <img src="docs/ui/10a/admin.png" width="240" alt="Admin home: college today">
</p>

**The web portal** (the people are made up):

| Login | Student |
|---|---|
| <img src="docs/ui/portal/login.jpg" alt="Login page"> | <img src="docs/ui/portal/student.jpg" alt="Student: course cards"> |
| **Teacher** | **Admin** |
| <img src="docs/ui/portal/teacher.jpg" alt="Teacher: taking attendance"> | <img src="docs/ui/portal/admin.jpg" alt="Admin: students"> |

## What each role can do

**Students**
- See upcoming assignments and DQs (discussion questions) on the home card, hand in work with files, photos and Word-style text (paste from Word or open a .docx, Word's fonts, APA 7 formatting)
- Attendance per subject with a live percentage and the marks it is worth
- Grades per subject (each DQ, each assignment, attendance, total and letter grade) once published
- Academic history: all sessions with credits, letters and GPA, and a PDF to download
- Resources of each subject: notes, slides and links to online tools
- Class chat: read, reply, vote in polls; a list of their teachers with email
- Open PDFs, photos and text files inside the app

**Teachers** (only for the classes assigned to them; the server enforces it)
- Take attendance (Present, Late-present, Absent) for today's classes from the home card
- Create assignments and DQs per week, mark work with feedback; late work loses 10% per day (can be waived with a reason)
- Add documents and links to a class (or several sections at once)
- Gradebook, class chat with files and polls, a student's details page
- A bell notification when work is handed in

**Admins**
- Programs, sections, subjects, academic sessions (class weekdays and holidays), classes
- Teachers and students: add one by one or import CSV/Excel; temporary passwords are exported to an Excel file and expire after 7 days
- Assign teachers, enrol whole sections, college settings (attendance marks, late rules, grade table)
- Moderate chats, remove photos, see the whole college

**For everyone:** push notifications (Firebase) with per-type on/off switches, a notification inbox, role-scoped
search, edit email/phone/profile photo, light and dark mode, a login remembered for 30 days.

## Rules the system is built around
- Permissions are checked **on the server**, never only in the app. Every endpoint is listed in a permission test
  (`backend/tests/test_permission_table.py`).
- A teacher only reaches students and records of their own classes; a student only sees their own data.
- Attendance: 100% attendance = 68 marks by default (per class, configurable); Late-present weight and
  "3 late in a row = 1 absent" are settings.

## Tech stack
| Part | Technology |
|---|---|
| App | Flutter (Android first; web build for testing), Riverpod, go_router, dio |
| Web portal | React 19, TypeScript, Vite, TanStack Query, Quill (answer box) |
| Server | Python, FastAPI, SQLAlchemy 2, Alembic migrations, Pydantic v2 |
| Database | MySQL 8 |
| Auth | JWT access + refresh tokens, argon2-hashed passwords, login lock after failed tries |
| Notifications | Firebase Cloud Messaging |
| Deployment | Docker Compose (API, MySQL, Caddy for HTTPS, backups, reminder job) |

## Project layout
```
backend/     FastAPI server: app/ (routers, services, models, schemas), migrations/, tests/, scripts/
portal/      web portal: src/ (pages per role, shell, answer box), served by the server at /portal/
mobile/      Flutter app: lib/ (core, data, features), test/
colleges/    one folder per college: college.json (name, colour, logo, server address)
deploy/      Docker Compose package for a college's server
docs/        requirements, architecture, security review, deployment guide, test and store checklists
```

## Running it locally
**Server** (from `backend/`, PowerShell): see [backend/README.md](backend/README.md) for the first-time setup
(virtual environment, `.env` from `.env.example`, database, first admin). Then:
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
API docs open at http://localhost:8000/docs.

**Web portal** (from `portal/`, needs Node.js): `npm install`, then `npm run build`; restart the server and open
http://localhost:8000/portal/. While changing it, `npm run dev` shows every change at once.

**App** (from `mobile/`):
```powershell
flutter run --dart-define-from-file=college/defines.json
```
`college/defines.json` is made by `build_college.ps1 <code>` from `colleges/<code>/college.json`.

## Tests
- Server: 600+ pytest tests against a separate test database: `.\.venv\Scripts\python.exe -m pytest`
- Web portal: `npm run check` (types) and `npm test` (from `portal/`)
- App: 180+ widget tests with a fake server: `flutter test`, plus `flutter analyze`

## Documentation
- [Architecture and decisions](docs/ARCHITECTURE.md)
- [Security review](docs/SECURITY_REVIEW.md)
- [Deployment guide](docs/DEPLOYMENT.md)
- [Showing it on a college Wi-Fi](docs/COLLEGE_WIFI_GUIDE.pdf) (PDF, step by step)
- [Test checklist](docs/TEST_CHECKLIST.md) · [App store checklist](docs/STORE_CHECKLIST.md)

## Not in this repository
Secrets and private data are never committed: `.env` files, the Firebase service key and app files, signing keys,
uploaded files, database backups and app builds. Sample students and teachers in `docs/samples/` are made up.
