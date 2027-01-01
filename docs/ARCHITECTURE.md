# MIT College App — Architecture (Stage 1)

This document is the blueprint for every later stage. If code and this file disagree, fix one of them so they match again.
The exact database is in [schema.sql](schema.sql). Requirements are in [REQUIREMENTS.md](REQUIREMENTS.md).

---

## 1. The big picture

```
Flutter app (Android)  ──HTTPS + JWT──►  FastAPI backend  ──►  MySQL 8
   │ screens (tiles)                       │ routers      (the URLs)
   │ repositories (only talk to our API)   │ services     (business rules + permission checks)
   │ (no offline mode)                     │ repositories (SQL via SQLAlchemy)
                                           │ integrations (adapter: "local" now, Moodle later)
```

**Why three layers in the backend?**
- **Router** = receives the HTTP request, checks the token, returns JSON. No business logic.
- **Service** = the rules ("a teacher can edit past attendance for 7 days", "68 marks for 100%").
- **Repository** = the only place that writes SQL. If the database changes, only this layer changes.

### Permissions (the most important rule)
Permissions are checked **on the server**. Hiding a tile in the app is only for looks — anyone can call the API directly.
One module, `backend/app/core/access.py`, answers one question: *"may this user touch this class offering?"*

| Role | Allowed offerings |
|---|---|
| Admin | All, including `planned` academic sessions |
| Teacher | Only rows in `teacher_assignments` for them, in `current` or `completed` sessions |
| Student | Only rows in `enrollments` for them, in `current` or `completed` sessions; only their own records |

Every endpoint that receives an offering, student, assignment, submission, message, poll or file id first finds the offering that object belongs to, then calls `access.py`. If the answer is "no", the server returns **403**. Each rule gets its own automated test in Stage 2+.

### Adapter for a college portal (later)
`backend/app/integrations/base.py` defines a `CollegeDataProvider` interface (users, programs, subjects, sections, enrollments).
- Now: `LocalProvider` — admin types data into our app.
- Later (Stage 9): `MoodleProvider` — imports from the college portal.

Tables that may come from a portal have `external_id` + `source` (`local` / `moodle`) so imported rows can be matched without changing the schema. The Flutter app never talks to a portal directly; it only talks to our API.

### Login and session
- **One** login screen for everyone → `POST /auth/login` with `login_id` and password only. Every login ID is unique across all users, so the server knows the role from the ID (changed in Stage 3, migration `0002`). The admin creates IDs and passwords and gives them to students and teachers.
- Server returns an **access token** (short life, ~1 hour), a **refresh token** (30 days) and `session_expires_at` (when the 30 days end). Only a hash of the refresh token is stored (`refresh_tokens`).
- The app saves tokens in secure storage. When offline, it keeps the user logged in until the 30 days run out ("verifies the login offline").
- New accounts get a temporary password and `must_change_password = TRUE`. It works until
  `temp_password_expires_at` (now + `temp_password_days`, 7); after that the admin resets it again.

### Offline mode
**None** (removed in Stage 8a at the user's request; see 8j). Every screen needs internet. Only the
login is remembered: a saved, unexpired session opens the app without internet and shows the saved
profile with an "Offline" notice.

---

## 2. Folder structure

```
mit-college-app/
├── CLAUDE.md
├── docs/
│   ├── REQUIREMENTS.md
│   ├── ARCHITECTURE.md      ← this file
│   └── schema.sql
├── backend/                 (Stage 2)
│   ├── app/
│   │   ├── main.py          starts FastAPI, registers routers
│   │   ├── core/            config.py, database.py, security.py (JWT, password hashing), access.py (permissions)
│   │   ├── models/          SQLAlchemy table classes, one file per area
│   │   ├── schemas/         Pydantic request/response shapes
│   │   ├── routers/         auth.py, admin/*.py, offerings.py, attendance.py, assignments.py,
│   │   │                    grades.py, students.py, announcements.py, files.py
│   │   ├── services/        attendance_marks.py, grades.py, announcements.py, ...
│   │   ├── repositories/    database queries
│   │   └── integrations/    base.py, local_provider.py (moodle_provider.py later)
│   ├── migrations/          Alembic (database versions)
│   ├── tests/               pytest — permission tests for every role
│   ├── uploads/             uploaded files (not committed)
│   ├── requirements.txt
│   └── .env.example
└── mobile/                  (Stage 3)
    ├── lib/
    │   ├── main.dart, app.dart
    │   ├── core/            config, api_client, session_store, theme (light/dark), router
    │   ├── data/            models + repositories (the app's adapter layer)
    │   └── features/        auth, home, profile, attendance, assignments, course,
    │                        grades, students, teachers, announcements
    └── test/
```

---

## 3. How the college data is organised

- **Program** — BIT, BBA, MBA. Has many **subjects** (e.g. BIT has 15).
- **Section** — a group of students inside one program (BIT-N, BIT-M). Each student belongs to one program and one section.
- **Academic session** — a ~2-month (8-week) teaching period, e.g. "Jan–Feb 2027". Status: `planned` → `current` → `completed`.
  Students and teachers only see `current` and `completed` sessions. `planned` (being prepared) is admin-only.
- **Class offering** — *one subject, taught to one section, in one academic session*.
  Example: "Information Technology · BIT-N · Jan–Feb 2027". In each session a section usually has 2–3 offerings.
  - Teachers are attached to offerings (`teacher_assignments`).
  - Students are enrolled into offerings (`enrollments`) — normally the whole section at once, with exceptions possible (e.g. repeating a subject).
  - Attendance, assignments, grades and the announcement chat all hang off an offering.
- A student only sees subjects they are enrolled in — not the whole program list.
- **Word note:** "session" means the 2-month academic session. A day's attendance is an **attendance sheet**.

### Attendance → marks
One attendance sheet per offering per day. Each student gets **P**, **LP** or **A**.

This college's rule (decided in Stage 4; all numbers are settings the admin can change):
- **LP counts as present** (`lp_weight` = 1).
- **3 LPs on back-to-back class days = 1 absent** (`late_streak_absent` = 3). Those 3 days count as
  2 present + 1 absent; 6 in a row = 2 absents; a P or A in between starts the count again. 0 = rule off.
- **Out of all the session's class days** (changed after Stage 5b: 1 day present showed 100 %).
  The admin sets each session's start, end, **class weekdays** (e.g. Mon–Fri) and **holidays**;
  class days = those weekdays from start to end minus holidays (`backend/app/services/calendar.py`),
  worked out every time, so moving the end date or adding a holiday updates every % at once.
  The % therefore grows during the session (present 2 of 40 days → 5 %).
- **Late joiners** count only from the day they joined (enrolled, or their first day on a sheet if earlier).
- **No attendance on a holiday or a weekday without class** (admin too), and the
  admin can't turn a day that already has attendance into a holiday / non-class day / outside day.
- **Attendance max per class:** `class_offerings.attendance_max_marks` (e.g. IT101 = 50, PY101 = 68);
  empty = the college setting `attendance_max_marks` (68). Editable any time.

```
points  = P + (LP − lates_turned_absent) × lp_weight
percent = points / class_days × 100
marks   = points / class_days × the class's attendance max          (68 unless set)
```
Example: 40 class days, 37 P + 3 LP in a row → points 37 + 2 = 39 → 97.5 %, **66.3** of 68.
Marks are shown only after the session is completed (see 8g).
Marks are calculated when needed (`backend/app/services/attendance_marks.py`), not stored, so
changing a setting updates everyone's marks instantly.

### Subject total
Subject total = attendance component (max 68) + any other components the admin adds (assignments, discussion, exams…). The total is simply the sum of all components' `max_marks` — there is no fixed 100.

---

## 4. ER diagram

```mermaid
erDiagram
  users ||--o| student_profiles : "is"
  users ||--o| teacher_profiles : "is"
  programs ||--o{ subjects : has
  programs ||--o{ sections : has
  sections ||--o{ student_profiles : "student in"
  programs ||--o{ teacher_profiles : "teacher in"
  subjects ||--o{ class_offerings : "taught as"
  sections ||--o{ class_offerings : "to"
  academic_sessions ||--o{ class_offerings : "during"
  class_offerings ||--o{ teacher_assignments : ""
  users ||--o{ teacher_assignments : teaches
  class_offerings ||--o{ enrollments : ""
  users ||--o{ enrollments : "enrolled"
  class_offerings ||--o{ attendance_sheets : "one per day"
  attendance_sheets ||--o{ attendance_records : ""
  attendance_records ||--o{ attendance_audit : "history"
  subjects ||--o{ grade_components : "parts of total"
  grade_components ||--o{ component_marks : ""
  class_offerings ||--o{ assignments : ""
  grade_components ||--o{ assignments : "counts toward"
  assignments ||--o{ assignment_questions : ""
  assignments ||--o{ submissions : ""
  submissions ||--o{ submission_files : ""
  files ||--o{ submission_files : ""
  class_offerings ||--o{ messages : "chat"
  messages ||--o| polls : ""
  polls ||--o{ poll_options : ""
  poll_options ||--o{ poll_votes : ""
  users ||--o{ refresh_tokens : ""
```

---

## 5. Tables

All tables: MySQL 8, InnoDB, utf8mb4, `id BIGINT` primary key, `created_at` / `updated_at` (UTC). Full details in [schema.sql](schema.sql).

### People & login
| Table | Main columns | Notes |
|---|---|---|
| `users` | role, login_id, email, password_hash, full_name, phone, avatar_file_id, is_active, must_change_password, last_login_at, external_id, source | `login_id` unique across all users (migration 0002) |
| `student_profiles` | user_id, student_no, program_id, section_id, batch_year, date_of_birth, guardian_name, guardian_phone, address, and 61 more details (section 8zi), study_status (section 8zl) | one per student user |
| `teacher_profiles` | user_id, employee_no, program_id, designation | one per teacher user |
| `refresh_tokens` | user_id, token_hash, device_name, expires_at, revoked_at | 30-day login |

### Academics
| Table | Main columns | Notes |
|---|---|---|
| `programs` | code, name, total_credits, external_id, source | BIT, BBA, MBA; total_credits (e.g. 120, may be empty) since migration 0016 |
| `subjects` | program_id, code, name, credits | code unique within a program |
| `sections` | program_id, name, batch_year | BIT-N, BIT-M |
| `academic_sessions` | name, start_date, end_date, weeks, status | planned / current / completed |
| `class_offerings` | subject_id, section_id, academic_session_id | unique triple; subject and section must be the same program (service check) |
| `teacher_assignments` | class_offering_id, teacher_id | basis of teacher permissions |
| `enrollments` | class_offering_id, student_id, status (active, dropped, passed_out) | basis of student permissions |

### Attendance
| Table | Main columns | Notes |
|---|---|---|
| `attendance_sheets` | class_offering_id, sheet_date, taken_by | **one per offering per day** |
| `attendance_records` | sheet_id, student_id, status (P/LP/A), marked_by, client_marked_at, client_uuid, version | one per student per sheet |
| `attendance_audit` | record_id, old_status, new_status, changed_by, source, changed_at | full history of changes |

### Grades & assignments
| Table | Main columns | Notes |
|---|---|---|
| `settings` | setting_key, setting_value | lp_weight, late_streak_absent, attendance_max_marks, past_edit_days, weeks_per_session, assignments_per_week, dq_per_week_min/max, session_days, temp_password_days, keep_deleted_days |
| `grade_components` | subject_id, name, type, max_marks, sort_order | at most one `attendance` component per subject (enforced by DB) |
| `component_marks` | component_id, class_offering_id, student_id, marks, entered_by | exam/other marks |
| `assignments` | class_offering_id, component_id, week_no, kind (assignment/discussion), title, description, max_marks, due_at, published_at | `published_at` NULL = draft |
| `assignment_questions` | assignment_id, order_no, question_text | |
| `submissions` | assignment_id, student_id, answer_text, answer_format (8t), status, marks, feedback, graded_by | one per student per assignment |
| `files` | uploaded_by, storage_path, original_name, mime_type, size_bytes | shared by avatars, submissions, chat |
| `submission_files` | submission_id, file_id | |

### Announcements
| Table | Main columns | Notes |
|---|---|---|
| `messages` | class_offering_id, sender_id, type (text/file/image/poll), body, file_id, deleted_at, deleted_by | one chat per offering; admin moderation = soft delete |
| `polls` | message_id, question, allow_multiple, closes_at | |
| `poll_options` | poll_id, option_text, sort_order | |
| `poll_votes` | poll_id, poll_option_id, student_id | single choice enforced in service |
| `chat_reads` | user_id, class_offering_id, last_read_message_id | the unread badge (migration 0008) |

---

## 6. API endpoints

Prefix: `/api/v1`. Legend: **A** admin, **T** teacher (assigned offerings only), **S** student (own / enrolled only).
Anything else → **403**. T and S never see offerings of a `planned` academic session.

### Auth & profile — A T S
| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/login` | login_id + password → tokens + user (role comes from the ID) |
| POST | `/auth/refresh` | new access token |
| POST | `/auth/step/email`, `/auth/step/resend`, `/auth/step/code` (website: `/auth/web/step/code`) | second step of the login on a new device; needs the ticket |
| GET, DELETE | `/me/logins`, `/me/logins/{id}` (Where I am logged in) | everybody, only their own |
| POST | `/me/backup-codes`, `/me/email`, `/me/email/confirm` | people who need a code |
| POST | `/access/people/{id}/clear-email-step`, `/admin/users/{id}/clear-email-step` | who may give this person a new password |
| POST | `/auth/logout` | revoke refresh token |
| GET | `/me` | my profile |
| PUT | `/me/password` | change password |

### Admin only
| Area | Endpoints |
|---|---|
| Programs | `GET/POST /admin/programs`, `GET/PUT/DELETE /admin/programs/{id}` |
| Subjects | `GET /admin/programs/{id}/subjects`, `POST /admin/subjects`, `PUT/DELETE /admin/subjects/{id}` |
| Sections | `GET /admin/programs/{id}/sections`, `POST /admin/sections`, `PUT/DELETE /admin/sections/{id}` |
| Academic sessions | `GET/POST /admin/academic-sessions`, `PUT/DELETE /admin/academic-sessions/{id}`, `PATCH /admin/academic-sessions/{id}/status` |
| Class offerings | `GET/POST /admin/offerings` (filters: program, section, subject, session), `PUT/DELETE /admin/offerings/{id}` |
| Teachers | `GET/POST /admin/teachers` (search, program filter), `GET/PUT/DELETE /admin/teachers/{id}`, `POST /admin/teachers/import` (CSV) |
| Students | `GET/POST /admin/students`, `GET/PUT/DELETE /admin/students/{id}`, `POST /admin/students/import` (CSV); list filter `show` = studying, dropped_out, passed_out, login_off, all; `POST /admin/students/status` (dropped out / passed out, `preview=true` only names the classes), `POST /admin/students/{id}/bring-back` (section 8zl) |
| Users | `POST /admin/users/{id}/reset-password`, `PATCH /admin/users/{id}/active` |
| Assign teacher | `POST /admin/offerings/{id}/teachers`, `DELETE /admin/offerings/{id}/teachers/{teacherId}` |
| Enroll | `GET /admin/offerings/{id}/enrollments` (list), `POST /admin/offerings/{id}/enrollments/whole-section`, `POST /admin/offerings/{id}/enrollments` (bulk ids), `POST /admin/offerings/{id}/enrollments/import` (CSV), `DELETE /admin/offerings/{id}/enrollments/{studentId}` |
| POST | `/admin/timetable/import` | timetable CSV: create classes, assign teachers, enroll whole sections (Stage 3b) |
| Grade components | `GET/PUT /admin/subjects/{id}/grade-components` (built in Stage 5) |
| Settings | `GET/PUT /admin/settings` |

### Course tile
| Method | Path | Who |
|---|---|---|
| GET | `/academic-sessions` | A all; T S current + completed |
| GET | `/offerings/mine?academic_session=current\|<id>` | T assigned, S enrolled, A all |
| GET | `/offerings/{id}` | A T S |
| GET | `/offerings/{id}/students` | A T |

### Attendance
| Method | Path | Who |
|---|---|---|
| GET | `/offerings/{id}/attendance/day?date=` (default today) | A T |
| PUT | `/offerings/{id}/attendance/day` | T (today or within `past_edit_days`), A any date |
| GET | `/offerings/{id}/attendance` ("See all", date range) | A T |
| GET | `/offerings/{id}/attendance/summary` | A T |
| GET | `/offerings/{id}/attendance/export?format=csv` | A T |
| GET | `/me/attendance`, `/me/attendance/{offeringId}` | S |

### Assignments
| Method | Path | Who |
|---|---|---|
| GET | `/offerings/{id}/assignments` | A T S (S: published only) |
| POST | `/offerings/{id}/assignments` | A T |
| GET | `/assignments/{id}` | A T S |
| PUT/DELETE | `/assignments/{id}` | A T |
| GET | `/assignments/{id}/submissions` | A T |
| PUT | `/submissions/{id}/grade` | A T |
| POST | `/assignments/{id}/submission` | S |
| GET | `/assignments/{id}/submission/mine` | S |
| POST | `/assignments/{id}/word-text` (reads a .docx, saves nothing) | S |
| GET | `/assignment-rules` (weekly plan, late rule) | A T S |
| POST | `/assignments/{id}/publish` (publish / back to draft) | A T |
| GET | `/submissions/{id}` | A T, S (own) |
| POST | `/submissions/{id}/give-back` (the student can hand in again) | A T |
| POST | `/assignments/{id}/submission/versions/{versionId}/restore` (an earlier answer comes back) | S (own) |
| POST | `/replies/{id}/restore` | who removed their own reply |
| GET | `/assignments/{id}/discussion` (DQ forum) | A T, S (after posting) |
| POST | `/submissions/{id}/replies` | A T, S (class, after posting) |
| DELETE | `/replies/{id}` | author, A T |
| GET | `/files/{id}` | uploader, A T of the class, DQ classmates who posted |

### Grades
| Method | Path | Who |
|---|---|---|
| GET | `/offerings/{id}/grades` (gradebook) | A T |
| PUT | `/offerings/{id}/grades` (typed marks of one part, e.g. Class activity) | A T (T: current session) |
| GET | `/offerings/{id}/grades/export` (CSV) | A T |
| GET | `/offerings/{id}/grades/students/{studentId}` | A T |
| GET | `/offerings/{id}/grade-parts` | A T S |
| PUT | `/offerings/{id}/grade-parts` (the extra parts of this class only) | A T (T: current session) |
| GET | `/me/grades`, `/me/grades/{offeringId}` | S |
| GET | `/me/history`, `/me/history/pdf` (academic history, section 8u) | S |
| GET | `/admin/students/{id}/history`, `/admin/students/{id}/history/pdf` | A |
| GET | `/grade-scale` (letters) | A T S |
| PUT | `/admin/grade-scale` | A |
| POST | `/offerings/{id}/grades/publish` (`{"publish": true/false}`, after the session is completed) | A T |
| PUT/DELETE | `/assignments/{id}/students/{studentId}/grade` (mark for work sent outside the app) | A T |

### Student details
| Method | Path | Who |
|---|---|---|
| GET | `/students/{id}?academic_session=current\|<id>` (profile + per class: attendance, assignments/DQ, marks) | A all; T only students of their classes, only those classes, no private details. Students: never |

### Announcements (Stage 7)
App flow: teachers and admin pick a subject → its sections → the chat; students see their chats directly.
| Method | Path | Who |
|---|---|---|
| GET | `/announcements?academic_session=current\|<id>` (my chats, unread counts, last message) | A all; T S their classes |
| GET | `/offerings/{id}/messages?before=&limit=` (newest 30, oldest first) | A T S of the class |
| POST | `/offerings/{id}/messages` (multipart: `body` and/or one `file`, 10 MB) | A T S of the class, current session only |
| POST | `/offerings/{id}/polls` (`question`, 2–10 `options`, `allow_multiple`, `closes_at`) | A T |
| POST | `/offerings/{id}/messages/read` (`last_message_id`, clears the badge) | A T S of the class |
| DELETE | `/messages/{id}` (for everyone: shows "Message removed") | sender; T also students' messages; A any |
| DELETE | `/messages/{id}?for_me=true` (only I no longer see it) | A T S (every message they can read) |
| POST | `/polls/{id}/vote` (`option_ids`, can be changed while open) | S of the class |
| GET | `/polls/{id}/votes` (who picked what) | A T |
| GET | `/files/{id}` | also anyone in the chat the file was sent to (not after removal) |

---

## 7. Assumptions (change here if the college says otherwise)
1. "Course" tile = subjects the user is enrolled in / teaches, per academic session (current by default, previous selectable). A subject belongs to one program.
2. Teachers have the same session visibility as students (current + completed). Session dates are college-wide.
3. Enrollment is per offering (normally whole section) so exceptions are possible.
4. Login with login ID (student no / employee no) + password. Admin creates accounts with a temporary password. The first admin is created by a seed script.
5. Students submit work (text and/or files).
6. Only teachers and admin post announcements; students read and vote.
7. Announcements use pull-to-refresh / polling first; real-time (WebSocket) later.
8. Teachers can edit past attendance for 7 days (setting); older edits are admin-only.
9. ~~Offline conflicts~~: offline attendance was removed in Stage 8a.
10. ~~Students have 4 tiles and see marks only inside Course.~~ Changed in Stage 5b by the college: students have **5 tiles** including **Grade**; Course also shows each assignment/DQ mark.
11. Uploaded files are stored on the server disk for now.

---

## 8. Decisions made while building (Stage 2)
- **Login ID** = student number / employee number; changing the number changes the login ID.
- **Tokens:** access token 60 min (`.env`); refresh token lifetime = `session_days` setting (30). Refreshing gives a new pair, but the session still ends 30 days after login. Reusing an old refresh token logs the user out everywhere (stolen-token protection).
- **Temporary passwords** are generated by the server and shown once to the admin. Until changed, the user can only call `/me` and `/me/password`. They expire after `temp_password_days` (7): the login then answers 403 "Your temporary password has expired. Ask the college office for a new one." (only after the right password, so a wrong one still just says "wrong"). Reset password gives a new one for another 7 days; the user's own password never expires. Temporary passwords made before migration 0013 have no deadline.
- **Password change / reset / deactivation** logs the user out of all devices. Deactivation also blocks access tokens immediately.
- **Delete user** = real delete if they have no records, otherwise deactivate. A student with records can't be deleted, only marked as dropped out (8zl). Programs, subjects, sections, sessions and classes in use cannot be deleted (409) — deactivate instead.
- **Enrollment rule:** a student can only be enrolled in classes of their own program. Whole-section enrollment skips students who dropped out or passed out (8zl).
- **CSV import** is all-or-nothing, max 1 MB / 1000 rows.
- Times are stored in UTC, to the whole second.
- Version 1 of the database (Alembic migration `0001`) is built by running `docs/schema.sql`; later changes will be new migrations.

## 8b. Decisions made while building (Stage 3)
- **One login page**, no role choice. `login_id` is unique across all users (Alembic migration `0002`, which refuses to run if duplicates exist). Sending a `role` to `/auth/login` is now an error (422).
- The login answer includes **`session_expires_at`**, so the phone knows when the 30 days end even without internet.
- **The app** (Flutter, `mobile/`):
  - Saves the session in Android secure storage. Opening the app with a saved, unexpired session works **without internet** (shows an "Offline" notice; the profile comes from the phone).
  - When the 1-hour access token expires, the app silently uses the refresh token and retries. If the server refuses (expired, password changed, account deactivated), it goes back to login with "Your session has ended".
  - Logging in with a temporary password opens "Set your password" and nothing else is reachable until it's changed.
  - Home tiles follow `docs/ui/*.png`: admin 7 tiles / 3 columns, teacher 5 / 2, student 4 / 2. Tiles for later stages open a "Coming in Stage N" page.
  - Light/dark switch (contrast icon) is remembered on the phone.
- **Stage 3b**: admin screens in the app (see 8c).

## 8c. Decisions made while building (Stage 3b)
- **Admin screens in the app** (admin tiles only; other roles' tiles still say "Coming in Stage N"):
  - **Students / Teachers:** search, filter (program, section), show deactivated, add/edit, reset password,
    activate/deactivate, delete (= deactivate when the person has records), **CSV import**.
  - After adding one person the temporary password is shown once with a **Copy** button.
    After an import the app offers **"Save passwords as Excel"**: `new_students_passwords.xlsx` / `new_teachers_passwords.xlsx`,
    one sheet (Students / Teachers) with Name, Login ID (as text), Temporary password, Valid until. The phone makes the file
    itself (package `excel`); the server never keeps the passwords. The single-person dialog shows "Valid until …" too.
  - **Course:** tabs Programs (with subjects and sections), Sessions (planned → current → completed, with a
    confirm step) and Classes (filter by session and program; class page: assign/remove teachers,
    "Enroll whole section", add/remove students).
- **Timetable CSV** — `POST /admin/timetable/import` (new). Columns: `session, subject_code, section_name,
  employee_no` (+ optional `program_code`, `batch_year` when names repeat across programs/batches).
  For every row: create the class if new, assign the teacher, enroll every active student of the section.
  One file can cover one session or a whole year. Sessions must already exist; completed sessions are refused.
  All-or-nothing with line-numbered errors; uploading again adds nothing twice; students removed by hand stay removed.
- How a college is set up: programs/subjects/sections once → students CSV (program + section) → teachers CSV →
  create sessions → timetable CSV → "Make current" when a session starts.

## 8d. Decisions made while building (Stage 4a: attendance online)
- **Late rule** of this college: see "Attendance → marks" above. Migration `0003` set `lp_weight` = 1
  and added `late_streak_absent` = 3.
- **A new day starts with everyone P**; the teacher taps only late or absent students, then Save.
- **Today** = the date on the server computer (run the server in the college's time zone). The app
  asks the server for "today" instead of using the phone clock.
- **Who can change a day** (checked on the server): never a future date or a date outside the session.
  Teacher: only their classes, only while the session is `current`, only the last `past_edit_days`
  (7) days. Admin: any day of the session. Every change is written to `attendance_audit`.
- **Only active students enrolled in the class** can be marked. A student who left keeps their old
  marks (shown greyed out) but can't be marked again.
- A **completed** session's class opens its history ("See all"), since it has no "today".
- **App screens**: Attendances tile → classes (session picker; admin can search all classes and open
  **Attendance settings**) → today's sheet (tap = P → LP → A, long-press = choose) with the ⋮ menu:
  Mark all present, Pick a date, See all, Summary & marks, Export CSV. Students see their own % and
  marks per class and a day-by-day list.

## 8e. Decisions made while building (Stage 4b: offline attendance) — REMOVED in Stage 8a, kept for history
- **Teachers only, today only.** Students and admin have no offline mode; the server refuses
  `POST /attendance/sync` from anyone but a teacher.
- **What the phone keeps** (SQLite, `mobile/lib/offline/offline_store.dart`), per teacher: the class
  list of the current session and today's student list of each class (saved whenever the teacher opens
  Attendances online), the marks waiting to be sent, and "sync problems". Logging out removes it all;
  if marks are still waiting the teacher is warned first ("Log out anyway").
- **Saving offline** stores only the marks that changed, each with a random `client_uuid` and the tap
  time. If the internet drops while saving online, the marks are kept on the phone the same way.
- **Sending** (`mobile/lib/offline/sync_controller.dart`): on app start, when the phone gets internet
  again, right after an offline save, and with "Sync now".
- **Server answers per mark** (`backend/app/services/attendance_sync.py`): accepted, duplicate (same
  `client_uuid` already received: safe to retry), conflict (someone changed it after the tap: the
  newest change wins, the teacher sees it under "Sync problems"), rejected (not your class, student
  left, or the online date rules fail). The 7-day rule is counted from **the day it is synced**.
  A tap time later than the server's clock is capped, so a wrong phone clock can't win conflicts.
  Applied changes are audited with source `offline_sync`.

## 8f. Decisions made while building (Stage 5a: assignments and DQ)
- **Rules live in** `backend/app/services/assignments.py` (each check written at the top of the file);
  routes in `backend/app/routers/assignments.py`. Migration `0004` adds `assignments.end_at`, the late
  penalty waiver on `submissions`, the `discussion_replies` table and two settings.
- **Two dates (this college's rule).** `due_at` = on time until then. `end_at` = submitting closes;
  left empty it becomes due date + `late_days` (setting, 3). Teachers **and** admin can set and
  change both, so students do not depend on one person.
- **Late penalty.** Each *started* day after the due time cuts `late_penalty_percent` (setting, 10)
  percent **of the mark the teacher gives**: 95 / 100 two days late = 95 − 20% = 76. The cut is worked
  out every time from the dates (not stored), so moving the due date updates it. The teacher or admin
  can remove it for a genuine reason (the reason is required and saved, with who removed it).
- **Changing an answer.** Allowed until the due date while not marked. After the due date a first
  answer can still be handed in (late) until the end date, then it is final.
- **Draft / published.** Students never see drafts (the server answers 404). Once anyone has
  answered, the assignment can't be deleted, turned back into a draft, or switched between
  assignment and DQ, and its full marks can't go below a mark already given.
- **DQ = class forum.** A student's DQ answer is their post. Classmates' answers (and their files)
  become visible **only after posting your own**. Students of the class, the teacher and the admin
  can reply; a reply is removed by its author or a teacher/admin (soft delete). Classmates never see
  each other's marks. **One mark per student** covers their answer and their replies: when marking,
  the teacher sees the replies the student wrote to classmates.
- **Files.** Up to 5 per answer, 10 MB each, of the listed kinds (PDF, Office, text, photos, zip),
  saved in `backend/uploads/<year>/<month>/<random name>` (the folder is in .gitignore). Downloading
  is checked: the uploader, the class's teachers, the admin, and (DQ only) classmates who have posted.
- **Teachers** can change work only while the class's session is current; the admin always can.
- **Weekly plan.** The week list shows what each week has against `assignments_per_week` (1) and
  `dq_per_week_min/max` (2–3), from `GET /assignment-rules`. It is a guide, not a hard limit.

## 8g. Decisions made while building (Stage 5b: grades)
> Changed on 2026-12-23, see **8z**: real marks are added, everybody sees the total so far, and a class can have its own parts.

- **Rules live in** `backend/app/services/grades.py` (written at the top of the file); routes in
  `backend/app/routers/grades.py` and `backend/app/routers/admin/grades.py`. Migration `0005` adds the
  `grade_scale` table (letters) and `submissions.outside_app`.
- **Parts of a total.** Attendance is always a part (100% = `attendance_max_marks`, 68) and is not
  stored. The admin adds each subject's other parts (`grade_components`): one filled from DQ marks,
  one from assignment marks, and any number typed by the teacher (e.g. "Class activity", exams).
  A part with marks can't be removed, change kind, or get a max below a mark already given.
- **Filled parts** = marks earned / marks possible x the part's max (after the late penalty).
  Work counts once it is marked, or as 0 once its closing date passed (or the session finished);
  open, unmarked work is left out until then. A blank part counts 0.
- **Total and letter.** percent = total / (68 + the parts' max) x 100. The letter is the highest
  row of `grade_scale` whose `min_percent` <= the exact percent (89.6% = B, no rounding up). This
  college: 90 A 4.00 · 80 B 3.00 · 70 C 2.00 · 60 D 1.00 · 0 F 0.00 (admin can edit).
- **Work sent outside the app** (e.g. WhatsApp): a teacher/admin taps the student on the assignment's
  list and types the mark. It is saved as a submission with `outside_app` = true: **no late cut**, and
  it is not a DQ post (it doesn't open classmates' answers). It can be removed again.
- **When marks are shown** (changed by the college after trying it: 1 day present showed 68/68).
  Migration `0006` adds `class_offerings.grades_published_at` / `grades_published_by`.
  - During the session nobody gets an attendance mark or a total; the Attendance tile and the
    attendance summary show days, P/LP/A counts and %.
  - When the admin marks the session **completed**, teachers/admin see the attendance mark (also in
    the summary and CSV) and the total. Unmarked work then counts 0.
  - The class's teacher or the admin then **publishes** (`POST /offerings/{id}/grades/publish`);
    unpublish to fix a mistake. Not possible before the session ends.
  - Students see each DQ / assignment mark at once. Their attendance mark, typed marks (class
    activity) and the total only after publishing. A student's Attendance tile never shows marks.
  The server enforces all of this; the app only follows it.
- **Who may change marks.** Teachers: their classes, only while the session is current. Admin:
  always, plus the mark parts and the letter table.
- **Tiles.** Students now have 5 tiles (Grade added). Grade shows every DQ separately (W1 DQ1, W1 DQ2 …),
  assignments week by week, typed parts, attendance and the total with letter and grade point.
  Course (teachers and students) lists the subjects; students see each mark there, teachers get
  shortcuts to Attendance, Assignments and Grade.

## 8h. Decisions made while building (Stage 6: student details and permission testing)
- **Who may open a student.** Admin: any student, any session (planned too), with a session
  picker. Teacher: only a student who is (or was) in one of their classes, and only those classes,
  in the current and earlier sessions, read-only. Any other student → 403. Students never use it;
  they see their own data in their tiles.
- **What a teacher sees.** Basic details only: name, student no, program, section, batch, email,
  phone. All other details (date of birth, contacts, addresses, ID numbers ...) are **admin only**; the server never sends
  them to teachers (`private` is null).
- **Per class:** attendance (%, X of N class days, P/LP/A, the day list; marks only once the session
  is completed), every published assignment/DQ with hand-in date, late days, late cut, outside-app
  marks, and the mark parts. The total and letter appear only once the session is completed, the
  same rule as the gradebook.
- **Where it opens in the app:** the admin Students list, the attendance summary (tap a student),
  the attendance sheet (long-press a box → Student details; online only), the gradebook and the
  assignment roster (person button).
- **The permission table** (`backend/tests/test_permission_table.py`) lists every endpoint with who
  may call it. It checks: logged out → 401, the wrong role → 403, and a teacher of another class or
  a student not in the class → 403/404 for every class, assignment, submission, file, reply and
  student id, while the right teacher/student does get the data. A new endpoint that is not in the
  table makes the tests fail. No permission gaps were found. Breaking the class check on purpose
  made 30 of these tests fail, so the table does catch a broken rule.

## 8i. Decisions made while building (Stage 7: announcements)
- **One chat per class** (subject + section + session). Teachers and admin open subject → sections →
  chat; students see their chats directly. All roles can look at earlier sessions with the picker.
- **Students can reply** (your choice, wider than the original "read and vote"): text, files and
  photos. Only teachers and the admin create polls; only students vote.
- **Completed sessions are read-only** for everyone, admin too: read and download only.
- **Polls:** one choice or several, an optional closing time, students can change their vote while
  it is open, everyone sees the counts, only teachers and admin see who voted for what.
- **Removing:** the sender, the class teacher (students' messages, not the admin's), the admin (any).
  The message stays as "Message removed by …"; its file is locked for everyone except the sender
  and the admin. Nothing is deleted from the database.
- **Unread badge:** `chat_reads` keeps the last message each person has seen; the app marks a chat
  read when it shows it. My own messages never count as new.
- **New messages:** an open chat asks the server every 2 seconds (see 8zb) (and pull-to-refresh). Phone
  push notifications are not built (they need Google Firebase); a Stage 8 option.
- **Files:** the same types and 10 MB limit as assignments; photos show as a preview.

## 8j. Decisions made while building (Stage 8a: offline removed, security review)
- **Offline attendance removed** at the user's request: no phone storage of classes or marks, no
  `POST /attendance/sync`, no sync screen. The login is still remembered offline for 30 days.
  (The `client_uuid` / `client_marked_at` columns and the `offline_sync` audit source stay in the
  database for old records; nothing writes them anymore except `client_marked_at` = save time.)
- **Security review:** see `docs/SECURITY_REVIEW.md`. Fixes: login lock (10 wrong passwords →
  15 minutes, migration 0009), access token 15 minutes, `MIT_ENVIRONMENT=production` (no /docs,
  refuses weak secrets), safety headers, real file-content check and server-decided file types,
  formula-safe CSV exports, release app builds require https.
- **Manual checks before a release:** `docs/TEST_CHECKLIST.md`.

## 8k. Decisions made while building (Stage 8b: any college, deployment)
- **One copy per college**: own server, own database, own app on the Play Store. Everything that
  differs lives in `colleges/<code>/college.json` (checked by `app/core/college.py`, with plain-words
  errors). `colleges/mit/college.json` matches MIT's current data.
- **Server setup**: `scripts/setup_college.py` (secrets file, tables, college name, rules, letter grades,
  programs/sections/subjects, first admin). Safe to run again: it only adds; rules and letter grades are
  starting values (the admin's later changes are kept unless `--reset-rules`). New table
  `college_info` (one row; migration 0010) and public `GET /college` (name, short name).
- **Imports in any format** (`services/table_import.py`): CSV/TSV (any separator, UTF-8/UTF-16/ANSI),
  pasted rows, .xlsx, .xls, .ods; the type is found from the content. Columns are matched by our name,
  the college's `import_columns`, then common names ("Roll No"…); a title row above the header is skipped;
  line numbers are the file's. `?preview=true` on the three import endpoints checks and counts without
  saving; the app always shows this preview before importing. Limits: 5 MB, 1000 rows.
- **App per college**: `build_college.ps1 <code>` runs `scripts/college_app.py` (writes
  `mobile/college/defines.json`, `android/college.properties`, the icon from the logo) and builds with
  `--dart-define-from-file`. Without it the app is MIT (defaults in `lib/core/config.dart`).
- **Server package** (`deploy/`): Docker Compose with MySQL (no open port), the api (migrates at start,
  non-root), Caddy (automatic https, 60 MB request limit) and a daily backup (database dumps kept
  14 days + a copy of the uploads). `scripts/make_deploy_env.py` makes `deploy/.env` with random secrets.
  Guide: `docs/DEPLOYMENT.md`.

## 8l. Decisions made while building (Stage 8c: push notifications)
- **Firebase Cloud Messaging** (free). Each phone sends its token after login (`POST /me/devices`,
  table `device_tokens`, one row per phone: a shared phone moves to the last person who logged in).
  Logout sends the token so the server forgets it; a password reset or deactivation forgets all the
  person's phones; tokens Firebase calls "gone" are deleted.
- **Who gets what** (`app/services/notify.py`): every chat message or poll → the class's students and
  teachers except the sender (admins not); a published assignment/DQ (current session only) → the
  class's students; grades published → the class's students, text without marks. Lock-screen preview is
  at most 80 characters. Sending runs after the reply (FastAPI BackgroundTasks), so a slow Firebase never
  slows the app.
- **Reminders** (`app/services/reminders.py`, `scripts/send_reminders.py`, Docker service `reminders`,
  every 5 minutes): work not handed in, 24 h before the due date and again 24 h before the end date
  (late window). `reminders_sent` makes sure each student gets each one only once.
- **"Not submitted" banner**: `GET /me/due-soon` (students) feeds a banner on the home screen, checked
  each time the app comes to the front. It works even without Firebase.
- **No key = no push**: without `firebase-key.json` (server) or `google-services.json` (app, per college,
  copied by `build_college.ps1`) everything else works the same. No notification settings in the app.
- Tapping a notification opens its screen (chat, assignment, grades); while the app is open it shows
  as a message at the bottom with **Open**.

## 8m. Decisions made while building (Stage 8d: release and stores)
- **One signing key per college**, made by `make_signing_key.ps1 <code>` into
  `%USERPROFILE%\college-keys\<code>\` (outside the project). `build_college.ps1 <code> -Release` writes its
  path into `android/college.properties` (`keyProperties=`), Gradle signs with it, and the build stops if
  the key, the `https://` address or the college's `privacy_email` is missing. Result: `.aab` (Play) and
  `.apk` (direct install) in `releases\<code>\`; build number = date and hour unless `-BuildNumber`.
- **Privacy policy** at `/privacy` on each college's server (public HTML, no scripts), filled with the
  college's name and `privacy_email` (`college_info.privacy_email`, migration 0012). The college is the
  privacy contact; the vendor is not named. The app opens it from the profile ("Privacy policy").
- The app tells the server its real platform (`android` / `ios`) at login and for push.
- Store answers, phone testing and the iOS steps: `docs/STORE_CHECKLIST.md`. Nothing uploaded.

## 8n. Decisions made while building (Stage 10a: new home screen)
Design: the user's mockups (student home with DQs and Assignments pages). Previews: `docs/ui/10a/`.
- **Header:** ☰ menu, the college logo (`header_logo` in college.json, any shape; build_college copies it to
  `mobile/assets/college/header_logo.png` and sets `HAS_HEADER_LOGO`; none = the short name as text; the login
  page's campus photo, light logo, full name and motto come the same way from `portal` in college.json),
  🌙/☀ light-dark switch, avatar → Profile.
- **Blue "Upcoming activities" card** from `GET /me/home` (one endpoint, each role gets its own data; every list
  starts from `access.visible_offerings_stmt`, current sessions only):
  - Student: published work of my classes not handed in, still open (before due, or late before end), soonest
    first; pages DQs / Assignments; SUBMIT opens the work. Due within 24 h or late = red line. It replaces the
    red "not submitted" banner (`/me/due-soon` stays on the server, the app no longer calls it).
  - Teacher: my classes that meet today (current session, class weekday, inside start–end, not a holiday) and
    whether today's sheet exists; TAKE ATTENDANCE / green TAKEN.
  - Admin: the same for all classes (count taken, list the ones not taken; "All attendance taken today ✓"),
    plus work due in the next 7 days.
  - Height follows the content: at most 4 rows (more scroll inside the page), every page as tall as the fullest
    one, AnimatedSize; nothing to show = one line ("No upcoming activity" / "No classes today") and the tiles move up.
  - Reloaded after handing in, saving attendance, pull-down, and when the app comes back to the front.
- **Tiles:** 3 per row for every role, white cards with a round light-blue icon. Order: Attendance, Assignments,
  Grade, Course, Announcement (+ admin: Students). Wide rows under them: admin Teachers; student Teachers
  (their teachers list arrives in 10c; until then the "coming" page).
- **Bottom bar** (since 2026-12-21 on every page except Profile and pages for writing; the list is `_noBar` in
  `mobile/lib/core/router.dart`, new pages get the bar by themselves; it hides while the keyboard is open): Home, Search, 🔔, Profile. Search (10c, see 8p); 🔔 is the bell (10b, see 8o)
  pages until 10c / 10b.
- **☰ menu:** name, role, ID, college; every home feature; Dark mode; Notification settings (10b) and Edit
  profile (10d) shown as coming; My profile, Change password, Privacy policy, Log out.
- Card colour = the college colour made bright (`cardBlue`: same hue, saturation ≥ 0.7, lightness 0.48).

## 8o. Decisions made while building (Stage 10b: the bell and notification settings)
- **Every notification is saved** (table `notifications`, migration 0014) for the bell list, also when the
  person has no phone registered, turned that pop-up off, or Firebase is not set up. Kept **30 days**
  (deleted when someone opens the bell, and by `scripts/send_reminders` every 5 minutes).
- **Who gets what in the bell:** the same people as the push table in `services/notify.py`, plus
  - teachers: "<student> submitted <title>" when a student hands in the **first** time (changing the answer
    doesn't ring again), **bell only, never a pop-up**, so a class of 60 doesn't flood the phone;
  - admins: every class message, **bell only** (admins are in no class, but they moderate the chats).
- **Endpoints** (any role, only **my own** notifications; someone else's id = 404):
  `GET /me/notifications?before_id=&limit=` (newest first, 30 a page, `more` says if older ones exist),
  `GET /me/notifications/unread` (the red number), `POST /me/notifications/{id}/read`,
  `POST /me/notifications/read-all`.
- **Switches** (table `notification_settings`; no row = everything on): `messages`, `work` (new work +
  "not submitted" reminders), `grades`. `GET|PUT /me/notification-settings`. They stop **phone pop-ups
  only**; the bell keeps everything. Saved on the server, so the same on every phone of that person.
  The app shows students all three, teachers only "Class messages" (they get nothing else as a pop-up),
  admins none (they get no pop-ups).
- **Opening the bell page marks everything read** (read-all), so the number goes away; new ones stay bold on that visit.
- **App:** the bell in the bottom bar shows the unread number (loaded on start, on coming back to the app,
  after the bell screen closes, and when a notification arrives while the app is open). Tapping a row
  opens the same screen as the phone notification (a hand-in opens the assignment).
  ☰ → Notification settings opens the switches.

## 8p. Decisions made while building (Stage 10c: search and My teachers)
- **`GET /search?q=`** (any role; at least 2 letters, at most 100; at most 8 of each kind). Each role finds
  only what it can already open elsewhere; classes always come from `access.visible_offerings_stmt`:
  - student: my classes (current and past) and their **published** assignments and DQs;
  - teacher: my classes, their assignments and DQs (drafts too), and the students enrolled in them (name,
    login ID or student number);
  - admin: students and teachers (name, login ID, number, email; inactive ones marked), subjects, classes
    (planned sessions too).
  `%` and `_` in the query are plain letters. The app waits 0.35 s after the last key press and shows only
  the answer to the latest query. Tapping a hit opens the screen that already exists for it.
- **`GET /me/teachers`** (students only): the active teachers of my **current** classes: name, subject,
  section, designation, email; **never the phone**. Tap → that class's announcement chat; ✉ opens the mail
  app. It is the student's wide Teachers tile.

## 8q. Decisions made while building (Stage 10d: edit profile and photos)
- **Everyone edits their own phone, email and photo** (☰ → Edit profile, or Profile → Edit profile).
  Name, IDs, program and section stay admin-only (official records). `PUT /me/contact` changes only the
  fields sent (null clears one); an email someone else uses (any case) → 409.
- **Photo:** `PUT /me/photo` (JPG or PNG, up to 5 MB, real picture checked with Pillow). The server turns it
  upright (phone EXIF), keeps the middle square, makes it 512 × 512 and saves a JPG in `uploads/photos/`
  (`users.avatar_file_id`); the original and any older photo are deleted. `DELETE /me/photo` removes it.
- **Who sees a photo** (`GET /users/{id}/photo`): the person, admins, and anyone who shares a class with
  them (the same classes the rest of the app shows). Admins' photos: anyone logged in (they post in chats).
  Everyone else: 403, and the app shows the initials.
- **Admin removes a photo:** `DELETE /admin/users/{id}/photo` (Remove photo on the student or teacher page).
- People in API answers carry `photo_id`; the app asks for `/users/<id>/photo?v=<photo_id>` (a new photo
  = a new address), keeps it in memory, never retries a refusal, and shows initials while loading, with no
  photo, or offline. Photos show in the header, ☰ menu, profile, admin lists and pages, student details,
  attendance summary, DQ posts, My teachers, and beside other people's messages in the class chat.
- The router now re-checks its redirects only when login state, role or "temporary password" change, so
  saving a new email or photo can't undo leaving the screen.

## 8r. Added after Stage 10d: "your work was marked"
- When a teacher gives or changes a mark or feedback (`PUT /submissions/{id}/grade`, or marking from the
  class list incl. work sent outside the app), that student gets "Your work was marked: <title>" in the bell
  and as a pop-up (kind `grades`, so the Grades switch turns the pop-up off). Never the mark itself. Saving
  the same mark again sends nothing. Tapping it opens the assignment.

## 8s. Added after Stage 10d: files open inside the app
- Tapping a file (assignment, submission, chat) opens `/file/<id>?name=&type=&size=` (`FileViewerScreen`).
  PDF: package `pdfx` (Android's own PDF reader; PDF.js from a CDN in the web app, see `web/index.html`).
  JPG/PNG/HEIC: zoomable picture (HEIC does not show in browsers). TXT: text. Word, Excel, PowerPoint, ZIP:
  "can't be shown" + Save to phone. Save to phone stays on every file.
- `pdfrx` was tried first but its engine needs `archive` 4 while `excel` needs `archive` 3.
- No server change: `GET /files/{id}` already checks who may open a file. Error answers of a download
  arrive as bytes; `ApiException` now reads them, so the server's reason is shown.

## 8t. Added after Stage 10d: answers with formatting, like Word
- Assignment and DQ answers are written in `RichEditor` (`mobile/lib/features/rich_text/`, package
  `flutter_quill`): font, size, bold/italic/underline, bullets and numbers, indent, **hanging indent**,
  alignment, line spacing, links, undo. The bar under the box makes it taller; there is also a full screen.
- **How it is saved**: `answer_text` keeps the plain words, the new column `answer_format` (migration 0015)
  keeps the same text with its format as a list of pieces, e.g. `{"insert": "Hi", "attributes": {"bold": true}}`.
  Old answers have no format and show as before. The API sends and receives `answer_format`; without it an
  answer is plain.
- **The server doesn't trust the format** (`backend/app/services/rich_text.py`): only known settings are kept,
  links must be http(s) or mailto, nothing but text can be inserted, and the plain words are always made from
  the formatted text so the two can't differ. The limit stays 50 000 letters.
- **Fonts**: the menu shows Word's names (Times New Roman, Arial, Calibri, Cambria, Georgia, Courier New). The
  app carries free fonts with the same letter widths (Tinos, Arimo, Carlito, Caladea, Gelasio, Cousine; licences
  in `mobile/assets/answer_fonts/`), because phones don't have Microsoft's fonts and we may not ship them. A
  font is loaded when an answer first needs it (`rich_fonts.dart`).
- **From Word, two ways**:
  - *Paste* (`word_paste.dart`) reads the HTML that Word / Google Docs put on the clipboard. In a browser it
    comes from the page's own "paste" event (`paste_listener_web.dart`), because asking the clipboard directly
    only works on https pages.
  - *Word file* button: `POST /assignments/{id}/word-text` (student of that class only) reads a `.docx`
    (`backend/app/services/word_file.py`) and gives back the pieces. Nothing is saved. Use it on phones, where the
    clipboard often gives plain words only.
  - Kept: fonts, sizes, colours, small raised/lowered letters, lists, indents, first-line and hanging indents,
    alignment, line spacing. Dropped: pictures, headers/footers, page layout; a table becomes lines of text.
  - Both are tested with the same page made in the real Word (`word_apa.docx` / `word_apa.html`).
- **APA 7** (`Apa` and `apaPieces` in `rich_model.dart`): a new answer starts in Times New Roman 12, double
  spacing, first-line indent. The APA menu sets one paragraph (heading, long quote, reference) or the whole answer.
- **Speed**: the toolbar is drawn again only when the format at the cursor changes, not for every letter. In full
  screen the small box is switched off. The font menu loads one file per font; the others come when a font is used.
  The web app's files are sent compressed, and the browser keeps them and only asks if they changed
  (`WebApp` in `backend/app/main.py`; answers of the API are still never kept). `flutter run` alone is a slow
  "debug" build: judge speed with `flutter run --profile`.
- **Our copy of flutter_quill** (`mobile/packages/flutter_quill/`, changes listed in its `CHANGES.md`): the
  package can't indent only the first or only the later lines while writing. DQ replies stay plain text.

## 8u. Added after Stage 10d: academic history

Every session of one student on one page, with a PDF (`services/history.py`, `history_pdf.py`; app `history_screen.dart`).
- **Who:** a student their own (Grade → Academic history); the admin any student (the student's page). Teachers get
  403: they may only see their own subjects.
- **What counts:** only published grades of completed sessions, the same rule as the Grade page. A running course is
  "Enrolled"; a course whose session ended but is not published is "Waiting for grade".
- **GPA** = letter points weighted by the course's credits, rounded to 2 places. Its letter is the highest letter whose
  points it reaches (3.80 = B when A is 4.00). A course without credits is not in the GPA (the page says so).
- **Credits** are earned with a passing grade (points above 0). A course passed twice gives its credits once; every
  try counts in the GPA. *The college should confirm the rule for repeated courses.*
- **"45 / 120":** the 120 is the program's "Credits to finish" (Course → Programs → Edit). Empty = only the earned credits.
- **Start date** = first day of the student's first session in the app.
- The PDF says "Not an official transcript". Made with `fpdf2`, font Arimo (`app/assets/fonts/`).
- Not built: old sessions from an Excel file, and reading them from the college's own system. Both would fill this page.

## 8v. Added after Stage 10d: the portal (the website for computers)

Everything the app does, in a browser, for all three roles: same server, same accounts, same data (`portal/`,
React + TypeScript, built with Vite).
- **Where:** the college's server shows the finished files at `/portal/` (`backend/app/portal.py`); the server's
  first page (`/`) goes there too. Nothing extra to host.
- **Any college:** the same files work for every college. The page asks `/portal/brand.json` for the name, colour,
  logo, motto and campus photo of `colleges/<code>/college.json` (`MIT_COLLEGE_DIR` says which folder). A light
  colour is made darker until white text on it can be read.
- **Permissions:** the portal calls the same `/api/v1` endpoints as the app, so the server's rules are the same.
  Hiding a page is only for tidiness.
- **Login:** the 15-minute access token is only in the page's memory. The 30-day login is a cookie that scripts can't
  read (HttpOnly, SameSite=Strict, only sent to `/api/v1/auth/web`). Logging out in one tab logs out all tabs.
- **Layout:** students have an icon bar and course cards; teachers and admins a side menu and tables. On a phone the
  bar goes to the bottom and the side menu opens with a button.
- **Answer box:** saves the same format as the app (`services/rich_text.py`); the fonts are the app's own files.
- **Types:** `portal/src/lib/types.ts` is made from the server (`python -m scripts.portal_types`, run in `backend/`).
  A server test fails when it is out of date.
- Not in the portal: push notifications (the bell shows the same list and is read again every minute).

## 8w. Settings in the corner, light and dark
- Portal: **Settings** is in the bottom-left corner (`pages/shared/Settings.tsx`): look, account, phone pop-ups, privacy, log out. The admin's college rules moved to its second tab, `/settings/college` (the server still checks the role). On a phone, students open Settings from their picture.
- The **session choice** left that corner and is now at the top of the pages that use it.
- Light, dark or same as the device is saved in this browser only (`lib/theme.ts`). `public/theme.js` runs before the page is drawn, so a dark page never flashes white; it is a file because the security rules (CSP) forbid scripts inside the page.
- All colours are variables in `styles.css`. The login page, students' answers and printing stay light: an answer may use text colours chosen for white paper.
- App: not changed. It keeps its tiles, its ☰ menu with the settings in it, and its light/dark button on Home.

## 8x. Subject import, missed passwords, joining dates
- **Subjects from a file:** Courses → Programs → a program → Import subjects (`POST /admin/programs/{id}/subjects/import`, `services/subjects.py`). Columns subject_code, subject_name, credits. All or nothing, only that program.
- **Sessions from a file:** Courses → Sessions → Import sessions (`POST /admin/academic-sessions/import`, `services/session_import.py`). Needed: session, start_date, end_date; optional: weeks, class_days (`Mon-Fri`), holidays (`2026-12-25 Christmas; ...`). All start as planned. A date like 7/12/2026, which could be two days, is refused unless another date in the file shows the order.
- **The password file was missed:** Students / Teachers → Passwords. `GET /admin/users/temporary-passwords` lists who has not chosen their own password yet; `POST` gives the ticked people NEW temporary passwords and the page downloads them. Old ones can't be read back, because only a scrambled form (hash) is stored. Someone with their own password is never touched.
- **Joining date:** class days count from the day a student joined the class (or their first marked day, never before the session starts). The class page, the attendance summary and the export now show that date and the number of class days. Joined 7 Dec: 40 days = 68 marks; joined 21 Dec: the days that are left = 68 marks.
- The joining day is the college's date, not the UTC date (`core/database.local_day`).
- **Present so far** shows "3 of 4" (days present, of the days taken), not a percent: after one day "100%" looked like a final result.
- The admin may take attendance in a session that has not started; the page warns that nobody else sees it.
- `docs/samples/` has files for a complete try-out; `tests/test_samples.py` imports them.

## 8y. The weeks of a session are ready by themselves (portal)
- A session with 8 weeks gives every class Week 1 to Week 8. The empty weeks are **not saved anywhere**: the page counts them from `academic_session.weeks` (`weekList` in `portal/src/lib/sessions.tsx`), so a change of the session changes them at once. No server or database change.
- **Teacher, admin:** Assignments → a class → a week (`/classes/{id}/work/week/{n}`). Switch between Assignment and DQs and add as many as wanted; the week and the kind are already known. An empty title becomes "Week 3 DQ 1". The due date starts empty.
- **Student:** the class page lists every week; one without published work says "Not added yet". Drafts look the same as nothing: the server never sends them.

## 8z. Marks week by week, the total so far, extra parts of a class
- **Real marks are added.** The total = attendance + all DQ marks + all assignment marks + typed parts. The full marks come from the published work (two DQs of 10 = 20), so nobody sets them up. Only when the admin gives a subject a DQ or assignment part of a fixed size (e.g. "DQ 10") are the marks scaled to that size, as before.
- **No mark = "–"**, and it adds nothing. Work never handed in counts 0 once it is closed. An answer that waits for its mark stays "–".
- **Total so far** (`so_far: {total, max_total}` in every grade answer): from the first day, for students too. Attendance earned so far = points / **all** class days of the session x full marks, so one present day is not 68/68. The **letter** still waits until the session is completed, and for students until the grades are published.
- **Extra parts of one class** (e.g. Class participation 10): `grade_components.class_offering_id` (migration `0017`; empty = the part belongs to the subject, in every class). `PUT /offerings/{id}/grade-parts` adds, renames and removes them; parts keep their id, so marks stay. Removing a part that has marks answers 409 unless `remove_marks` is true; the page asks first. Admin: always. Teacher: own class, current session.
- **Portal:** a student's grades are one table, week by week: DQs and Assignment, full marks and obtained. The total is top right (on a phone: first). Extra parts: Grades → Extra parts, or the class page → Marks.
- **App:** the same inside its own cards. Grade → class → Extra parts. Students see every week in Assignments, empty ones as "Not added yet" (staff already did). The same week cards (`WeekCard`) are on a subject's page under Course.

## 8za. Student website: dashboard and header
- Home (`pages/student/Home.tsx`) = **Dashboard** with the blue card **Upcoming activities** (the same data as the app's card, `GET /me/home`: published work not handed in and still open; DQs and Assignments side by side, four of each, then "See all"), and below it **My courses**. It replaces the small "within 24 hours" line; such work now has an orange Submit button.
- Students have the same fixed **header bar** as teachers and admins (logo, search, light/dark, bell, account); the icon bar starts below it.

## 8zb. Faster chat (app and website)
- An open chat asks for new messages every **2 seconds** (before: app 10, website 5). It is a small question, `GET /offerings/{id}/messages?limit=10`; the whole page comes every 10 seconds, for votes and removed messages further up. No server change.
- **App:** a chat notification that arrives while its chat is open loads the message at once. Nothing is asked while the app is in the background, never two questions at the same time, and nothing is drawn again when the answer is the same (`MessagesPage.raw`).
- **Website:** nothing is asked while the browser tab is hidden. The list of chats refreshes every 5 seconds.
- Measured on the PC (website, 8 messages): 0.1 to 1.5 seconds. For thousands of students at once the next step would be a live connection (WebSocket).

## 8zc. Resources: documents and links of a class
- Each class (subject + section + session) has **Documents** (the same file types as elsewhere, up to 50 MB: `max_resource_bytes`) and **Links and tools** (only http/https addresses; `javascript:` and the like are refused). Table `resources`, migration `0018`: a row has a file **or** a url.
- **Who:** the class's active students see and download; its teachers add, change and remove while the session is current; the admin always. The rules are in `services/resources.py`; `GET /files/{id}` asks `resource_file_readable`. Files of old sessions stay readable.
- **Several sections:** `also_in` adds the same thing to the teacher's other sections of that subject in the same session. The file is stored once, each section has its own row, and the file is deleted from the disk when the last row that uses it is removed.
- **Endpoints:** `GET` and `POST /offerings/{id}/resources`, `PUT` and `DELETE /resources/{id}`. Adding notifies the students (type `resource`, follows their "New work" switch); only in the current session.
- **Portal:** `pages/shared/Resources.tsx`, a tab for students, a button on the class page for staff. **App:** `features/course/resources_screens.dart`: Course → subject → Resources; the admin finds it on the class page. PDFs, photos and text open inside; other files are downloaded; links open in the browser.
- Not built: LTI tools (websites that log the student in by themselves). Each needs an agreement with its maker.
- Fixed on the way: a form with a file (hand-in, chat photo, resource) failed in the app when the 15-minute access token ran out just before sending; the retry now sends a copy of the form.

## 8zd. Access levels and logins for everybody at the college (Stage 11a)
- **What counts:** `users.role` is only the kind of login (student, teacher, admin, staff). What a person may do comes from the table `user_levels`, read on every request (`app/core/levels.py`), so a change works at once. The role `admin` always goes together with the level `admin`. A teacher's title gives nothing.
- **Tables** (migration `0019`): `user_levels` (with who gave it and when), `management_rights` (the ticks of one person in management), `program_heads` (the program of a head and its ticks), `users.job_title`.
- **Classes:** `app/core/access.py` has four questions: `OWN` (the default), `SEE`, `CORRECT` and `TEACHERS`. A head of program is refused everywhere, except where an endpoint names the tick that opens it. Class chats stay with the teachers of the class and the admin.
- **Lists** show a teacher only their own classes. The website adds `everything=true` to see what the other levels open; the phone app doesn't, so it looks the same as before.
- **People and access** (`/access`, website): the founder, or management with the right `decide_access`. `why_not_give`: nobody gives or takes a level that is above their own access; only the founder gives founder, management and head of program. `why_not_handle`: who may give a person a new password or turn the login off. Without it an admin could give the founder a new password and log in as the founder; the admin's own pages use the same check.
- **Always one founder:** the last founder who can log in can't lose the level. A second founder can't change the first; the one who gave the level can take it back. The first founder is made on the server: `python -m scripts.create_founder`.
- **Nobody agrees to their own work:** `decide_salaries` not together with HR, `decide_section` not together with admin.
- **Logins** of staff are `E-1001`, `E-1002`, ... with a first password for 7 days. Which of them also work in the phone app: section 8zf.
- **Tests:** `tests/test_access_levels.py` (each test has the number of its rule) and part 5 of `tests/test_permission_table.py`, which asks every address with every level.
- Later parts: 8ze change history (11b), 8zg the work in classes and who may still correct after 7 days (11c), 8zk safe login (11d).

## 8ze. Change history: every change is written down and can be reverted (Stage 11b)
- **It writes itself:** `app/services/change_log.py` listens to SQLAlchemy. Before a save it reads the old rows, at the commit the new ones, and adds one line for the whole action. A new page of the office is in the history without extra code, if its table is in `TRACKED`. `db.execute(update/delete/insert)` on such a table would go past it, so a test forbids that.
- **Tables** (migration `0020`): `change_log` (who, when, as which level, title, reason, which change it reverts) and `change_rows` (each changed row, old and new values as JSON). No link to the person or thing, so the history stays when they are deleted.
- **What is in it:** programs, subjects, sections, sessions, holidays, classes, their teachers and students, people, access, settings, mark parts of a subject and letter grades. A new first password is only told, never kept. Attendance and marks: section 8zg. Assignments, DQs, resources, handed-in work, photos and files: section 8zj.
- **Reverting** (`app/services/changes.py`) puts the old values back through the same tables, so the revert is a line in the history too and can be reverted again. Deleted rows come back with their old number. That is why there is no `deleted_at` column: a deleted row lives in the history.
- **Before a revert** the server really does it, looks at the result, and takes it back without saving. So the page can show what else changes, what somebody changed later, and why it is not possible.
- **Who:** the founder sees everything; the admin and management (with `decide_access`) see what their own level did. An action of a founder is reverted only by that founder, or by another founder when the first one can't log in any more. The same rules as on the pages count: always one founder, nobody gives more than they may, attendance and marks must still fit.
- **Tests:** `tests/test_changes.py`: each kind of change is done, reverted and compared with the start, and each rule has its number in the name.

## 8zf. The office pages in the phone app (Stage 11b)
- **Rule for every later stage:** a page that changes or approves something is built on the website and in the app. A page that only shows something (reception, Level 1, Level 2) and the work of inquiry, admission and enrollment is only on the website.
- **Who may log in** (`levels.may_use_app`): students, teachers, admins, the founder, and management with `decide_access`. Everybody else gets "Please use the website". `/auth/refresh` asks the same, so a phone is logged out when the level goes. Add `hr` (Stage 16) and the other `decide_*` ticks here when their pages exist.
- **The app** knows the levels from `/me` (`AppUser.givesAccess`, `seesChanges`), only to choose the tiles and pages. The server checks each request. The pages are in `lib/features/office/`: `access_screens.dart`, `changes_screens.dart`. Words and rules are the same as on the website.
- **The lock** (`lib/features/auth/lock_gate.dart`, package `local_auth`): who has an office page shows a fingerprint, a face or the PIN of the phone when the app opens, and again after a minute away. The phone checks it; the app only hears yes or no. A phone without a screen lock asks for the password, which the server checks like a login. The page behind the lock keeps what was typed. Students and teachers never see it.
- **Android** needs `FlutterFragmentActivity`, an AppCompat theme and the permission `USE_BIOMETRIC` for this. An iPhone project will need `NSFaceIDUsageDescription` in `Info.plist`.
- **Tests:** `mobile/test/office_test.dart`; `test_the_app_is_for_who_changes_or_approves` in `backend/tests/test_access_levels.py`.

## 8zg. Change history of classes: attendance and marks (Stage 11c, part 1)
- **What is in it now too:** taking and changing attendance, typed marks, marks of handed-in and outside work, the extra mark parts of a class, publishing grades. `change_log.class_offering_id` (migration `0021`) says which class; empty = work of the office. Assignments, resources and handed-in work: section 8zj.
- **Who sees it:** the teachers of the class, a head of program with the tick to correct (own program), the admin and the founder. `area=office|classes` keeps the two apart for the admin and the founder; `offering_id` is one class. The website has it at `/classes/:id/changes`, the app at `/attendance/class/:id/changes` (menu of the attendance sheet and of the gradebook).
- **Corrections stay (1.27):** `corrected_by` on `attendance_records`, `component_marks` and `submissions` is the admin or head who set this value last. The rules are in `app/core/access.py`: `works_as` (who teaches the class works as its teacher, also when they are an admin), `rank` (head < admin < founder), `locked_by`, `refuse_if_locked`. A teacher can neither change nor revert such a value; the other students stay open. When the higher person reverts their own correction, the value is open again. A mark that the admin empties has no row, so the teacher can type a new one.
- **How long:** attendance 7 days for the teacher (1.19), no limit for a head with the tick while the session runs (1.26) and for the admin. Marks: while the session runs. A revert asks the same functions as the page (`attendance.edit_problem`, `grades.can_edit`).
- **A revert says no or warns** when the student was marked again, the full marks are lower now, the day became a holiday, or somebody above corrected it. A revert of attendance is written into `attendance_audit` too. When it changes the mark of handed-in work, the student gets the usual notification. Students see the mark, never who corrected it. The pages say "Set by X", because it is the same when the admin took the attendance of a whole day.
- **Tests:** `backend/tests/test_class_changes.py`.

## 8zh. One full page for a student (website and app)
- **Why:** on the website a click on a student opened a small panel at the side. Now it opens a whole page,
  `/students/{id}`, with everything in one place. The app shows the same things in four tabs.
- **What is on it:** name and photo; GPA, credits, attendance now, work not handed in; the subjects of the chosen session
  (a click shows every assignment, DQ and part of the total); every class day week by week; the academic history as a
  timeline (newest first, with the GPA of the session and the GPA in all after it); personal details, guardian, studies.
- **Who sees what is decided by the server, as before:** the admin sees everything. A teacher gets only their own classes from
  `GET /students/{id}`; date of birth, address and guardian are not sent, and the history has its own admin-only address.
- **The calendar** needs the dates of the session, so the server now sends them with every class (`DayByDay`: session start
  and end, today, class weekdays, holidays, the day the student joined, the marks per day). The student's own attendance page
  uses the same data and the same table. "Not taken" = a class day in the past without attendance.
- **Two different percents, on purpose:** "Attendance now" = present days out of the days taken so far. "Of the whole
  session" = out of all class days, as in the 68 marks. When a session is over, both are counted out of all class days.
- **Work not handed in** counts only work whose due date has passed.
- **Back to the same list:** search, filters and page of the student list are kept in the address (`?find=rai`), so Back
  returns to exactly that list. Teachers still open in the side panel.
- **Files:** website `pages/staff/Student.tsx`, `pages/admin/StudentTools.tsx` (Edit, PDF, More), `lib/weeks.ts`; app
  `features/students/student_detail_screen.dart`, `student_tabs.dart`, `features/attendance/week_table.dart`.

## 8zi. All details of a student (website and app)
- **Why:** the college's enrollment form has about 70 details; we kept only 6 of them. Now all are there, in 11 groups: name,
  identity, contact, present and permanent address, two emergency contacts, enrollment, address at enrollment, how the student
  came, for the USA. Gender and district were added for the later charts.
- **One list:** `backend/app/core/student_fields.py` has every detail with its name, kind and length. The database model, the
  checks, the import and the change history read it, and the server sends the groups with their names and values
  (`services/student_details.py`). The website and the app draw their pages and forms from that answer. A new detail =
  one line there + a column in a migration.
- **Migration 0022** adds 61 columns to `student_profiles`; all may be empty. Nothing was moved: `guardian_name` and
  `guardian_phone` are emergency contact 1, `address` is line 1 of the present address. An older app keeps working.
- **Who:** the admin fills them in (`PUT /admin/students/{id}` with `details`, only what changed). The student reads their own
  (`GET /me/details`; it is not a part of `/me`, so the phone does not keep it). A teacher gets phone and email only.
- **Nothing is required.** An empty detail is `null` and shows a dash.
- **The name on every page** stays `full_name`. When the first, middle or last name changes, it follows (first and last name are
  needed for that); a full name typed by hand in the same form wins. An import never changes the full name of the file.
- **Import:** every detail can be a column, with its key or its name ("Permanent address: City"). The website has a button for an
  empty Excel file with all columns. Dates like 25/12/2006 are read like in the import of sessions.
- **Tests:** `backend/tests/test_student_details.py`.

## 8zj. Assignments, resources, handed-in work, files and chat (Stage 11c, part 2)
- **In the change history of the class now too:** assignments and DQs with their questions, resources, replies that a teacher or
  the admin removed, and work that was given back. All of it can be reverted with the rules of 8zg: the teacher of the class for
  their own class, a change of a higher level only by that level. Photos of people are in the history of the office.
- **Not in it:** what students do with their own answers and replies, and the chat. They have their own way back, or none.
- **Earlier versions (students):** when an answer is handed in again, the old one goes to `submission_versions` with its files.
  Only the student sees them. Putting one back swaps it with the present answer, so nothing gets lost. The rules are the same as
  for changing an answer: until the due date and not marked yet.
- **Give back (teacher, admin, head with the tick):** `submissions.returned_at`, `returned_by`, `return_note`. The answer stays, a
  mark is taken away, the student is told. This one student can hand in again, also after the closing date, while the session
  runs. Late days count from the new handing in, and the teacher can take the late cut away as always. It is refused for work
  from outside the app, for a finished session, and when a higher level has set the mark.
- **Own removed reply:** the writer still sees it and can put it back. Nobody else sees it.
- **Files (`services/files.py`):** removing something never deletes its file at once. The file gets `files.unused_since`, and a
  revert empties that again. After `keep_deleted_days` days (365; the admin changes it in the settings on the website, 30 to
  3650) `scripts/send_reminders.py` deletes the file and old versions for good. A revert then says that the file is gone.
- **Chat like WhatsApp:** "Remove for me" works for every message (`message_hides`), "Remove for everyone" for the own ones;
  teachers also for messages of students, the admin for all. A removed message does not come back.
- **Migration 0023.** It does not touch files that were removed before it.
- **Tests:** `backend/tests/test_bring_back.py`.

## 8zk. Safe login: known devices and a code by email (Stage 11d)
- **Who:** the founder, management, admin and HR (`levels.CODE_LEVELS`, rule 1.25). Everybody else logs in with the password only.
- **How the server knows a device:** each phone or browser gets a long random key. The website keeps it in a cookie that page
  code can't read (`portal_device`), the app in the safe storage of the phone. It stays there after a logout. The server saves
  only a hash of it (`login_devices`). The network address and the browser name are shown, but never used to decide.
- **New device:** after the right password the answer is a *ticket* instead of the login. Ticket + code + the key of the same
  device give the login (`services/logins.py`). The code has 6 digits, works 10 minutes and 5 tries, a new one can be sent after
  a minute, at most 10 in an hour and 15 tries for one login. The hash of a code contains the secret of the server, because
  6 digits are quickly guessed.
- **First login:** the code confirms the email address. Without an address the person types one. Then come 10 backup codes, shown
  once; each works once. New ones can be made in the settings with the password.
- **Known:** 90 days after the code (setting `known_device_days`, 1 to 365, admin on the website). Then a code again.
- **Every request asks for the device:** the access token carries `did`. A device that is taken out of the list, or a person who
  gets one of the four levels, is logged out at once and not only when the token ends.
- **Where I am logged in (everybody):** device, first and last use, network address, and Log out for each. It takes the
  notifications of that phone away too. A new password makes all other devices unknown; a new first password from the office makes
  all devices unknown.
- **Email address of these people:** changed only with a code from the new address and one from the old address (or a backup
  code). The office may change it only for people whom it may also give a new password; the same rule counts for a revert in the
  change history. Otherwise an admin could send the codes of the founder to themselves. An address that changes in another way is
  not confirmed, so the next code confirms it.
- **Warning emails:** after a login on a new device, and to the old address after a change of address.
- **Lost email and lost backup codes:** "Clear the email step" for whoever may give a new password. It is in the change history. For
  the founder: `python -m scripts.clear_email_step` on the server.
- **Emails (`core/mail.py`):** the account is in the secret settings file (`MIT_MAIL_...`, DEPLOYMENT.md 5c). Without it the emails
  are shown in the window of the server; a real server (`production`) does not start without it. A code by SMS can be added later
  next to `mail.send`.
- **Migration 0024.** Logins from before it: students and teachers stay logged in and their device gets its row at the next
  refresh. The four levels log in once more.
- **Tidying up:** `scripts/send_reminders.py` deletes devices that are logged out and not known any more, and old codes.
- **Not in it:** "Forgot password" by email. The office gives a new first password, as before.
- **Tests:** `backend/tests/test_safe_login.py`, `portal/src/test/login.test.tsx`, `mobile/test/safe_login_test.dart`. In all other server
  tests the code is off, and no test ever sends a real email (`conftest.py`).

## 8zl. Studying, dropped out, passed out (Stage 12a)
- **Three statuses** in `student_profiles.study_status`. Every change is a row in `student_statuses` with the date, session,
  reason and who made it. Only the admin changes the status (rule 3.3); only the admin sees the reasons.
- **Two different things:** *login off* (`users.is_active`) is a short stop, the student still studies and stays on the attendance
  sheet. *Dropped out* means the student left. `User.may_log_in` puts both together.
- **Dropped out:** one student at a time, with the last day (today or earlier) and a reason (rule 3.4). The login closes at once on
  all devices. Running classes: the enrollment becomes `dropped`, so attendance, marks and work stay, and the academic history
  shows "Dropped out" without a grade; the GPA does not change. Planned classes: the enrollment is taken away.
- **Passed out:** one or many together, all or nobody. The classes that still run are named first (`preview=true`), then it is
  allowed; the history shows them as "Not finished". The login stays but only reads (rule 3.6): `core/deps.py` refuses
  every other request of these students, except their photo, password, logins, notifications and the read mark of a chat.
- **Bring back** (until the page New students of Stage 14): a section and a reason, the same ID and record. The admin then adds the
  student to the classes.
- **A mistake** is reverted in the change history. That also puts the login and the classes back. Only the newest status change of
  a student can be reverted, and no revert puts somebody who left into a running class (`student_status.still_fits`).
- **Teachers** see "Dropped out" or "Passed out" on old days, in the summary and in the marking list, and not on the sheet of today.
- **Phone and email of a student:** only the office changes them (`PUT /me/contact` answers 403 to students).
- **Several together** can be marked on the website only; one student also in the app.
- **Migration 0025.** All students start as studying.
- **Tests:** `backend/tests/test_study_status.py`, `portal/src/test/pages.test.tsx`, `mobile/test/admin_test.dart`.

## 8zm. Requests of students: leave (Stage 12b, part 1)
- **One table for all kinds** (`student_requests`): now only `leave`; part 2 adds the section change and the study break.
  `request_classes` holds the classes when the leave is for some classes of one day. One request has one answer.
- **The student** asks for one day, several days, or some classes of one day, with a reason and, if there is one, a photo or PDF.
  The first day may be `past_edit_days` (7) back and a year ahead. Two open requests may not cover the same class on the same day.
  While it waits the student can take it back; after the answer only the admin can revert it.
- **"Sent late":** the system knows no class times. So a request counts as late when its first day has passed, or when it is for today and
  the attendance of one of these classes was already taken. The admin still decides, and always sees when it was sent.
- **The admin** approves (a message is optional) or refuses (the reason is a must). The student gets the answer as a pop-up. A new
  request shows in the bell of the admins and as a number in the menu of the website, not as a pop-up.
- **A wrong answer** is reverted in the change history: the request waits again, and the student is told.
- **Attendance:** an approved leave changes no mark. On the sheet the student starts as A with "Approved leave"; the teacher can
  change it, and "Mark the others present" leaves it. The day counts as absent in the 68 marks and is shown as leave.
- **Who sees what:** only admins read the reason and open the file. Teachers see only "Approved leave", for their own classes.
- **Where:** website `/requests`; app: students in the menu and the profile, admins as a row on the home screen.
- **Migration 0026.**
- **Tests:** `backend/tests/test_requests.py`, `portal/src/test/requests.test.tsx`, `mobile/test/requests_test.dart`.

## 8zn. Section change and study break (Stage 12b, part 2)
- **Always two people.** The student asks (or the admin for the student), with a reason. The admin checks it, may write what the student
  should do, and sends it on or refuses. Then the founder, or management with the right "Section change and study break"
  (`decide_section`), agrees or refuses. One answer is enough. Nobody answers what they asked for or sent on; the server says why.
  A person in management who is also admin never agrees; the founder may, for requests that somebody else sent on.
- **States:** `waiting` → `with_office` → `approved` / `refused`; or `taken_back` by the student while it is not answered. One open request
  of a kind at a time.
- **The section of a student is locked** once it is set: the form and the import can't change it any more, only a request can.
  The first section is still given by the admin.
- **Section change** (`services/section_change.py`), chosen by the admin:
  - *From the next session on* (normal): the running classes stay as they are; only planned classes change.
  - *Now*: running classes of the same subject change too. The attendance goes along. The marks go along *matched by week* (same week, same
    kind, same place, as a percentage), or the new teacher types them. A subject the new section does not have stays in the old class.
  - The page shows all of this for every class before anybody agrees. The old class keeps its records (enrollment `moved`), the new class
    gets copies.
- **Study break:** first day, day to come back, reason. On the first day the status becomes `on_break`: running classes end as "Study break"
  without a grade, and the login can only read and ask to come back. A later first day is started by `scripts/send_reminders.py` (every 5
  minutes), so that job must run. The longest time is the setting `study_break_max_days` (0 = no limit).
- **Coming back:** the student asks and the admin answers with a section, or the admin uses "Bring back". The admins are reminded 7 days before
  the day. Nobody comes back automatically.
- **The record:** the page of the student (admin) and the request show every break and all days together.
- **The way back** (rule 1.13): the level that agreed, or the founder, in the change history. Section, classes, attendance and marks go back; if
  something was changed after it, the system says what is in the way.
- **Where:** website `/requests` (student and admin) and `/approvals` (founder, management); app the same, as rows on the home screen.
- **The dashboard on Home** of the founder and of management with this right, website and app (added with Stage 13): what waits for *my*
  approval, what is new and still with the admin, and the last answers. One address, `GET /approvals/board`, five rows of each list and the
  complete numbers. A request that I checked myself, or that I left to management, is only counted (`for_others`). Of a new request the
  server sends that it came, who asked and for what, but not the reason. Leave and coming back are not there: the admin answers those alone.
- **An open page after an update of the server** loads itself again when its old files are gone (`portal/src/lib/version.ts`).
- **Migration 0027.**
- **Tests:** `backend/tests/test_office_requests.py`, and the two files of 8zm.

## 8zo. Absent today, the page of Reception (Stage 12b, part 3)
- **Who:** the level Reception, and the admin. Website only (`/absent`).
- **The list of a day** (`services/absent.py`) comes from the attendance: every student with an A and no approved leave for that class.
  Late (LP) is not absent. One line for each student, with all missed classes. Classes the student has left are not counted, and
  somebody who does not study any more is not called.
- **Three lists:** *To call*; *Leave waits* (every missed class has a request that is not answered yet: do not call); *Called*. When a leave
  is refused the student moves to *To call*, when it is approved the student leaves the list. Nothing is stored for this, it is worked out
  each time the page asks (every 30 seconds).
- **What Reception sees:** name, ID, program and section, phone numbers (also of the emergency contacts), missed classes, and whether a leave
  waits or was refused. No marks, no photo, not the reason of the leave, no page of the student.
- **The result** (table `absence_calls`, one row for each student and day): the reason, or "No answer". A second first result is refused, so
  a student is called once a day. Reception corrects it on the day it was written; the admin also later. What an admin wrote stays.
- **Written for the wrong student:** the result is removed and the student is on the list again. Old texts are never lost: the page reads them
  from the change history, where the founder can also revert.
- **Earlier days** can be opened, also to write a result. "3 of 8 classes have taken attendance" shows how complete the list is.
- **Migration 0028.**
- **Tests:** `backend/tests/test_absent.py`, `portal/src/test/absent.test.tsx`.

## 8zp. Reports, and the lists of provinces and districts (Stage 13, part 1)

The page Reports (website and app) shows how many students study, came and left, and where they come from.

- **Who:** the founder, management with the tick `see_reports`, the admin, and Level 1 (`numbers`). `require_reports` checks it on the server.
- **Only counts:** `GET /reports` sends numbers, names of programs, sections, sessions and places. It never sends a name, an ID or a mark
  of a student, so Level 1 can't find one behind the page either.
- **Studying now** is today's status, whatever session is chosen. "Other" and "Not filled in" are shown, so the numbers add up. A study
  break is a separate number.
- **Added** counts in the first session in which the student is in a class. A planned session does not count. Who has no class yet is
  studying, but not added anywhere; the page says how many.
- **Studying in a session** (the line "Students over time"): who had a class until then and was studying on its last day, that is the day
  before the next session starts, so the numbers fit to added, dropped out, passed out and study breaks. For the newest session it is today. It is
  read from `student_statuses`; nothing new is stored.
- **Dropped out, passed out** count in the session of the day the admin wrote. A day between two sessions belongs to the one before.
  Somebody who came back still counts there. A mistake that was reverted is gone, because its row is gone.
- **Program and section** are the ones the student has today, also for older sessions.
- **Where from:** the permanent address of who studies now: province, then district. Another country shows its countries. "Address filled
  in" is the part of them with a province (or another country).
- **Compared in words**, "6 more than the session before", not in percent: from 1 to 2 students would be 100 percent.
- **Not on this page:** recent activity (it is on Change history, which Level 1 may not open).
- **Layout of the website** (`pages.css`, "Reports"): 12 columns of cards that together fill the height of the screen. From 2100 px
  the whole page is drawn larger (`--grow`), so a big screen or a browser that is zoomed out has no empty half. Rings, line and bars
  are plain SVG and CSS, without a chart library. Up to six sections in the college: all are open from the start.
- **In the app** (`features/office/reports_screen.dart`): the founder, the admin, and management with the tick who already use an office
  page in the app (`AppUser.seesReports`). Level 1, and management that only looks at numbers, use the website. The soft cards, the gaps
  and the moving bars are in `features/office/soft.dart`; the dashboard on Home uses the same ones. While other numbers load, the old
  ones stay on the screen. The bars don't move when the phone is set to remove animations.
- **Download Excel** (website only) is made in the browser from the same numbers (`lib/xlsx.ts`, now with more than one sheet).

**Provinces and districts** (`app/core/nepal.py`): 7 provinces, 77 districts. In the form a district is chosen after its province, in the
website and in the app. The server checks every address that is changed: the names must be in the list and fit together, and a district
alone gives its province. An empty country means Nepal; with another country both are typed. The import follows the same rules, accepts big
and small letters and a few other spellings (Kavre, "Province 3"), and says "Did you mean Kathmandu?" for a typing mistake. "Rukum" and
"Nawalparasi" alone are refused, because there are two of each.

- **No migration.** Names that were typed before stay as they are until that address is changed.
- **Tests:** `backend/tests/test_reports.py`, `backend/tests/test_student_details.py`, `portal/src/test/reports.test.tsx`,
  `mobile/test/reports_test.dart`, `mobile/test/detail_boxes_test.dart`.

## 8zq. Student records, only to look (Stage 13, part 2)

- **Who:** Level 2 (`records`), the founder, management with the tick `see_students`, and the admin (`may_see_records`, checked by
  `require_records`). A teacher with Level 2 sees every student here; the class pages of the teacher stay as they are.
- **Separate addresses, all of them GET:** `/records/students` (the list, 10 on a page, `X-Total-Count`), `/records/choices` (what the
  filters offer), `/records/students/{id}`, `.../history` and `.../history/pdf`. The rules for teachers on `/students/{id}` were not touched.
- **One student** is the record the admin sees (`students.detail(full=True)`), without sessions that are only planned. A leave shows only
  "approved leave", never the reason or a file. Classes, chats and answers stay closed, so the page has no links to them.
- **The list counts like Reports.** The filters use the functions of `services/reports.py` (`first_sessions`, `who`, `place_of`), so a click
  on a number opens a list with that many names. A test compares every number of the page with its list.
- **Clicks in Reports** are links only for people who may see the records (`Count` in `Reports.tsx`). Level 1 sees plain numbers.
- **Attendance now** in the list is the number on the student's page: present days of the days taken so far, in the running session.
- **The website:** `Records.tsx`. All filters stand in the address, so Back leads to the list as it was. The search on top finds
  students for them too. Photos of students are open to them, photos of employees are not.
- **Nothing to revert:** nothing can be changed here. No migration.
- **Tests:** `backend/tests/test_records.py`, `test_permission_table.py` (who-word `records`), `portal/src/test/records.test.tsx`.

## 8zr. One scale for the whole website

The website looked too large at 100% (the user liked it at 75%). Now one number decides how large everything is.

- **Where:** `html { font-size }` in `portal/src/styles.css`. The style files are still written in px, as the size on a phone;
  `portal/scale.ts` turns every px into a part of that number while the website is built (16 px = 1 rem). Icons, pictures of
  people and the logo use `rem()` from `ui/icons.tsx`.
- **How large:** phone 16 (nothing changed there); a narrow window with a mouse 14; from 1241 px 13; from 1441 px 12 (= the old 75%);
  from 1800 px it grows with the window, so a very wide screen is filled and still easy to read.
- **Text never gets smaller than 12 px** (unless the style file itself says 11), and lines of 1 or 2 px stay sharp.
- **The paper of an answer** keeps the sizes of Word (12 pt), and is only shown a little smaller (`--paper`).
- To make everything larger or smaller, change only those numbers. Test: `portal/src/test/scale.test.ts`.

## 8zs. Lists and cards look the same on every page

- **Lists:** the first column (a name) is on the left; every other column stands in the middle under its title. Before, numbers
  were on the right and words on the left, so "Credits" and "Grade" touched and a big hole came after them. The rule is once in
  `portal/src/styles.css` (`.table`). `id-first` = the ID comes before the name, so the first two columns are on the left.
- **Cards:** every part of a page is a soft card on a grey ground, as in Reports (last part of `portal/src/pages.css`).
- **Home of the office people:** Students, Reports, People and access (and Absent today) are cards side by side.
- **Student:** Attendance shows the days of each subject under its numbers (a computer only; a phone shows them on the page of
  the subject). Grades shows what each total is made of. Nothing new comes from the server: the same addresses as before.
- **A crash was found and fixed:** leaving the marking page made the whole website white in new versions of Chrome. The function
  in `useEffect` gave back what `scrollIntoView` returns, and React called it. Always write `useEffect(() => { ... })` with braces.

## 8zt. The first page of a PDF in a message

- A document in a class chat is a card: the top of its first page, its name, kind, number of pages and size. A click opens it.
  Word, Excel, PowerPoint and ZIP have the card without a picture: nothing on a phone or in a browser can draw them.
- **`GET /files/{id}/preview`** gives the picture (JPEG, at most about 480 x 680) and the number of pages in the header `X-Pages`.
  It asks the same rule as `GET /files/{id}`: who may not open the file doesn't get its picture. 404 = this file has no picture.
- **Made once:** at the first look, then kept beside the file (`<file>.preview.jpg`). An empty one means "this PDF can't be drawn"
  (broken, or it has a password). It is deleted together with the file.
- **Safe:** a PDF comes from a user and may be broken or made to be slow. So the package `pypdfium2` draws it in a small program of
  its own (`services/pdf_page.py`), which is stopped after 8 seconds, and only one runs at a time in each server process.
- Database: no change.

**The bell and the chat know the same.** A message is counted in two places: in the chat (`chat_reads`) and in the bell
(`notifications`). `POST /offerings/{id}/messages/read` now clears both, up to the message that was really seen, only for the person
who reads. For this the data of a message's notification has its `message_id`. The other way round stays: opening the bell clears the bell, but
not the chat, because a title in the bell is not the whole message.

**The same for all other notifications.** The page a notification leads to is the page that clears it. When it is opened directly, the website
and the app send `POST /me/notifications/opened` with `page` (`work`, `grades`, `resources`, `requests`, `approvals`, `student`) and
`ids` (which one; empty = the page shows all, such as the list of requests). The table `PAGES` in `services/inbox.py` says which
notifications belong to a page; a test fails when a new kind has none. The student's own list of grades clears the grades of all the
subjects it shows. The website finds the page from its address in `shell/Shell.tsx`, the app in `pageForBell` (`core/push.dart`).

## 8zu. Inquiry, admission, enrollment (Stage 14)

One person goes from the first question to the login, and nobody types the name twice:

```
asked (Inquiry) -> applied (Admission) -> accepted -> section (admin, New students) -> ID and login (Enrollment)
   applicants.status: inquiry / applied / accepted, or not_coming / refused       users + student_profiles.no_login
```

- **Who works, who looks** (`core/levels.py`, checked by `core/deps.py` on every request): the levels `inquiry`, `admission` and
  `enrollment` work on their own page, the admin on New students. The founder only looks. Nobody else gets in, also not the admin
  into the documents. Admission sees the notes of Inquiry, but not the page Inquiries.
- **Tables (migration 0029):** `applicants`, `applicant_notes`, `document_kinds` (the papers that are needed; the admin changes the list),
  `applicant_documents` (files), `student_logins` (the way from the section to the login), `sections.seats` (empty = no limit).
- **Inquiry** (`services/inquiries.py`): three lists, notes with the next day to call, "not coming" with one of four reasons. The same phone
  number twice is a question (409), not a wall. "Take it back" works until admission has done something with the person.
- **Admission** (`services/applications.py`): accept opens when every paper on the list has a file that is ticked. The details are the
  same form and rules as for a student (`student_details`), and become the student's record. Files are private: only admission and the
  founder open them, through their own address. The files of a refused person, and removed files, go for good after the setting for
  deleted files.
- **New students** (`services/new_students.py`): choosing the section makes the student: a user **without a login ID**, with `no_login`. All
  classes of the section that are not over are joined; somebody who applied for a later session starts with that session. More students
  than seats is a question (409). The teacher sees "No ID yet" and can take attendance; it stays when the ID is made. "Put back in the
  list" works until attendance is taken, afterwards it is a section change.
- **Logins** (`services/student_logins.py`): the next free number is suggested, the same ID twice is refused. Not confirmed by the accounts
  office is a warning; who confirmed and who made the login is saved. The first password is shown once (Excel or paper slips). Until the
  student logs in, Enrollment can correct the ID, make a new first password or close the login again.
- **Coming back after dropping out:** the admin gives a reason, then the student is in New students again, with the same ID, and
  Enrollment opens the login.
- **Numbers** (`services/admission_report.py`): the page Results (Inquiry, Admission, founder) and the tab Admission of Reports, for the
  same people as Reports. The queries never read a name. "Asked" counts everybody, also who came directly to admission.
- **Ways back:** every step has one on its own page. Notes, details, answers and documents are also in Change history; the step to the
  section and the login are not, because they change many tables at once and have their own buttons.
- **App:** New students and the tab Admission of Reports. The pages of the three departments are only on the website.
- **Tests:** `test_inquiries.py`, `test_applications.py`, `test_new_students.py`, `test_admission_report.py`, `test_permission_table.py`,
  `portal/src/test/steps.test.tsx` and others there, `mobile/test/new_students_test.dart`.

## 8zv. Timetable, class control, substitute teacher (Stage 15)

The system knew who teaches which class. Now it also knows when and where, and what is different on one day.

```
class_hours (the college's list)  ->  class_times (one time per class, a single weekday can differ)
class_actions (one decision: what, why, who)  ->  class_changes (one class on one class day)
```

- **One idea carries everything:** a class is known by its **class day** in the timetable. "The class of Friday 1 January" stays that
  class when it takes place on Saturday. So a session of 40 class days always has 40 classes, and 100% stays 68 marks.
- **`attendance_sheets.for_day`** (migration 0030) is that class day; `sheet_date` is the day on which it took place. Usually both are the
  same. When a class moves to a day that already has one, both have their own attendance.
- **What counts** (`services/schedule.py`): a moved class counts on its new day; a class that waits for its day, or is cancelled, does not
  count, and its attendance stays in the record. `counts()` is the same rule as a condition for the queries over many students.
- **Timetable** (`services/class_times.py`): an hour of the list or a time typed freely, and a room. The same teacher, room or section
  at the same time is a warning (409, then `anyway`). The Excel import has extra columns for it; old files still work.
- **Class control** (`services/class_control.py`): one class or many, then move, cancel, another teacher, or back to normal. Until the
  class starts; less than a day before is a warning; afterwards a correction with a reason. Never after the end of the session, never in
  a finished one. `preview` answers with the warnings and the message before anything is saved.
- **Messages:** each class gets a message in Announcements, each person one notification, both in the same step as the change.
- **Substitute:** `/offerings/{id}/attendance/day` opens for them on that day only, and nothing else of the class.
- **Way back:** the record on the page, for a whole decision or single classes. Times and rooms are in Change history.
- **Who:** the admin changes; the founder looks; a head of program with the tick "see" looks at the timetable of the own program; teacher
  and student have their own week. A holiday of the session form lists its classes as "waiting for a new day".
- **Tests:** `test_class_times.py`, `test_class_control.py`, `test_permission_table.py`, `portal/src/test/timetable.test.tsx`,
  `mobile/test/timetable_test.dart`.

## 8zw. Employees and leave (Stage 16)

Until now an employee was only a login with a name. Now the system knows who works here, who is away, and which classes then need
another teacher.

```
users (name, login)  ->  employees (the details, last day)  ->  employee_leaves (one request)  ->  employee_leave_days (day, kind, 1 or 0.5)
                                                                        |
                                                     approved, and there are classes  ->  Class control
```

- **`employees`** (migration 0031) has one row per person, and no row means "nothing is written yet". Such a person counts as full time
  and works on the class days of the college, so the teachers from before work on without any change.
- **Who sees what** (`core/employee_fields.py`): the fields are in one list, with a mark for private ones. The national ID and the PAN go
  only to HR, the founder and the person. The server leaves them out of the answer, the page does not only hide them.
- **Left the college:** the last day and the reason. After that day the login closes by itself (`deps.py` and the reminder job).
- **Counting** (`services/leave_days.py`): only working days, no holidays; half a day is 0.5; each leave year has its own paid days; days
  that wait for an answer are kept free, so the same paid day is never used twice.
- **Two steps** (`services/employee_leave.py`): waiting (HR) -> sent -> approved or refused. HR chooses the kind and does not refuse. The
  leave of somebody in HR goes directly to `sent`, and so does every leave while there is no HR. Nobody answers the own leave, or one
  that they checked.
- **The days are saved with their kind** when the leave is sent. Stage 18 calculates the salary with these rows; no money is here.
- **Classes:** an approved leave tells the admin which classes need a substitute. If it is still open one day before the class, the admin
  and the people who approve get a reminder (`scripts/send_reminders.py`). A refused leave gives the classes back through the same
  function as "Take back" in Class control. What a substitute has already taught stays.
- **The admin** sees who is away and when, never the reason.
- **The app opens for every employee**, but each page still asks for its own right. HR and the people who approve must unlock it with a
  fingerprint or PIN, like the other levels that change things.
- **Settings:** paid days, sick days (0 = part of the paid days), first day of the leave year, and the hour that divides a day in two.
- **Way back:** the employee takes it back until the first day, HR takes back what was sent, who answered takes the answer back or
  corrects the days. Details of an employee can be reverted in Change history.
- **Tests:** `test_employees.py`, `test_leave.py`, `test_permission_table.py`, `portal/src/test/employees.test.tsx`,
  `mobile/test/employees_test.dart`.

## 8zx. Arrival times by QR code (Stage 17)

A screen at the door shows a QR code that changes every 2 seconds. Employees scan it with the app when they arrive and leave.

```
QR screen (tablet, browser)  --every 2 s-->  GET /door/code  ->  "MITC:screen:time:signature"
                                                                        |
app, page Scan  --POST /me/scan-->  4 checks  ->  staff_scans (every scan)  ->  staff_days (one row a day: arrival, leaving, hours)
```

- **The four checks** (`services/door.py`): the code is fresh (about 6 seconds), the phone is on the same network as the screen, the
  person is logged in, and this phone has not scanned for somebody else today. The app shows why a scan was refused.
- **The code is not saved anywhere.** It is made from the secret of the server and the time (HMAC), so nobody can make one, and the
  server can check it without a table.
- **The link of a screen works once.** The tablet that opens it gets its own key. A copied link shows nothing at another place. The
  database has only hashes of the link and the key.
- **The network** is compared with the one of the screen, so nobody has to know the address of the college. More networks can be added
  on the page QR screen. The address is not saved with the scan. There is no GPS.
- **First scan = arrival, last scan = leaving.** Two scans within 2 minutes are one. A night guard scans on two dates, and it is one
  work day.
- **Late** (`services/staff_times.py`): from the start of the work, with some minutes allowed. The hours are written in `staff_days` when
  the day begins, so another setting later does not make an old day late. Never late: free days, holidays, leave, part-time people.
- **Corrections** (`services/time_corrections.py`): `staff_scans` is never changed. A correction is written in `staff_days` with the name
  and the reason, and "Take back" builds the day again from the scans.
- **Who corrects:** HR for everybody except HR. For people in HR (and while nobody works in HR) the founder, or management with the
  tick "Leave". Management with only the tick "Employees" can look.
- **A class without attendance:** the teacher can add it for `past_edit_days`. Then HR confirms that it was taught
  (`classes_taught`), and the admin adds the attendance of the students.
- **Two people at the same time:** before writing, `lock()` ends the old transaction and locks the row of the person. Without the new
  transaction MySQL would still show the old state (REPEATABLE READ), and a scan could be missed.
- **Reminders** (`scripts/send_reminders.py`, now every 5 minutes): the person who teaches, 10 minutes after the first class began;
  other employees 10 minutes after the start of their work; HR, when attendance was taken without a scan.
- **The camera** is only in the installed app (`mobile_scanner`, the reader is inside the APK). In the browser version the library
  would load a program from another website, so the page Scan says there that the app is needed.
- **The website** draws the code with `qrcode-generator` (no other program is loaded).
- **Way back:** every correction, answer and confirmation can be taken back; a screen can be switched on again.
- **Tables** (migration 0032): `qr_screens`, `staff_scans`, `staff_phones`, `time_requests`, `staff_days`, `classes_taught`, and the work
  hours in `employees`. No money is here; Stage 18 calculates with `staff_days`.

| Who | Endpoints |
|---|---|
| The tablet (own key) | `POST /door/open`, `GET /door/code` |
| Every employee, not the founder | `POST /me/scan`, `GET /me/times`, `POST /me/times/requests`, `POST /me/times/requests/{id}/take-back` |
| HR, founder, management with a tick | `GET /times/today`, `GET /times/missing`, `GET /employees/{id}/times` |
| Who may correct this person | `PUT /employees/{id}/times/{day}`, `POST .../undo`, `DELETE /employees/{id}/phone`, `POST /time-requests/{id}/answer`, `.../reopen`, `POST /classes-taught`, `.../undo` |
| HR (the founder looks) | `/qr-screens`, `/qr-screens/{id}`, `/qr-screens/{id}/link`, `/qr-screens/networks` |

- **Tests:** `test_staff_times.py`, `test_permission_table.py`, `portal/src/test/times.test.tsx`, `mobile/test/times_test.dart`.

## 8zy. Salary (Stage 18)

The system calculates every salary from what it already knows, and keeps the record of who agreed and when it was paid. It never
sends money.

```
amount, lines (HR)  +  leave, late days, absent days, classes taught
        |
   calculated every time the page opens   ->  open / ready
        | HR sends (only when the month is over)
   salary_slips: the numbers stay         ->  sent  --agree-->  agreed  --HR: paid on-->  paid  ->  the employee sees it
                                               |
                                               '--question-->  asked  (calculated again, HR answers and sends again)
```

- **The numbers** (`services/salary_calc.py`): full time = the amount of the month, minus leave with deduction, days of absence and late
  days. One day is the amount divided by 30. Part time = an amount for each class that was taught, or for each day worked. Allowances
  are never reduced. Who starts or leaves during the month gets that part of it.
- **Nothing is saved before it is sent.** So a corrected scan or a late leave is in the list at once.
- **After it is sent the numbers stay.** When something of that month changes later, the month is calculated again with the settings of
  then, and the difference is a line "Correction of ..." in the next month. A salary never goes below 0: the rest goes to the next month.
- **The total travels with every "send" and "agree".** When the numbers changed since the page was opened, the server says so and
  nothing happens. Nobody agrees to a number they have not seen.
- **Always two people** (`services/salary.py`): nobody agrees to the own salary or to what they sent. HR never agrees. Nobody writes the
  own amount; for the only person in HR the founder writes it.
- **Special cases come first** on the page Approvals: first salary, another amount, another bank account, a line for one month, a
  correction, a big difference to the month before, sent with open questions.
- **Days before the first scan** of the college cost nothing, because nobody could scan.
- **Private:** a notification never shows an amount. The bank account is seen by HR, the founder and the person, not by management. The
  change history of salaries is seen by HR and the founder; management sees only the answers. Each download of the Excel list (website
  only) is written there.
- **Files** (`services/salary_files.py`): the slip as a PDF with the logo, and the Excel list. Names are always written as text in the
  cells, so a name can't be a formula.
- **Way back:** HR takes back what waits; who agreed takes it back until it is paid; "It was not paid" needs a reason and tells the
  founder; amounts, lines and bank accounts come back in the change history.
- **Settings:** one day = monthly salary / 30; 3 late days cost half a day; a day of absence costs 1 day. 0 late days = they cost nothing.
- **Tables** (migration 0033): `salary_terms`, `salary_rates`, `salary_lines`, `salary_accounts`, `salary_slips`, `salary_questions`.

| Who | Endpoints |
|---|---|
| Every employee, not the founder | `GET /me/salary`, `/me/salary/{id}/pdf`, `POST /me/salary/{id}/questions`, `DELETE /me/salary/questions/{id}` |
| HR, founder, management with "Salaries" under See | `GET /salaries`, `GET /employees/{id}/salary` |
| HR (the founder for the only person in HR) | `PUT`/`DELETE /employees/{id}/salary`, `/employees/{id}/bank-account`, `/salaries/lines`, `/salaries/send`, `/take-back`, `/paid`, `/paid/undo`, `/teacher`, `/salaries/questions` |
| HR and founder | `GET /salaries/excel`, `GET /salaries/{id}/pdf` |
| Founder, management with "Salaries" under Decide, not HR | `GET /salary-approvals`, `POST /salary-approvals/agree`, `/undo`, `/{id}/ask` |

- **Tests:** `test_salary.py`, `test_permission_table.py`, `portal/src/test/salary.test.tsx`, `mobile/test/salary_test.dart`.

## 8zz. Notices, opened documents, emojis and questions (Stage 19)

One notice reaches everybody who should read it. A teacher sees who has opened a document. A class can ask under a document.

```
notice: audience (everybody / programs / sections / subjects / classes)
   -> the list of people, each one once   -> notice_people (opened_at empty = not opened)
   -> one notification for each person    -> chat "Notices"  -> opened -> "Opened by 61 of 84"
```

- **Who writes** (`services/notices.py`): the admin to all, a teacher to the own classes of the running session, nobody else. The
  founder reads all notices. The others read what was sent to them.
- **Who gets it is written down when it is sent.** Somebody who comes later gets only the notices whose date is still to come.
- **A change** counts as new again, without a second pop-up. A removed notice is gone for everybody, with its notification.
- **A notice never cancels a class.** The page says so and links to Class control.
- **Opened** (`services/resource_people.py`): the server writes it when it gives a file to a student of the class. Looking and
  downloading are the same. For a link the app or website sends `POST /resources/{id}/opened`. The word is "opened", never "read".
- **Who sees the names:** the teachers of the class, the admin, and the founder in Reports. A student sees only the own tick. Students
  are told on the page and in the Privacy Policy. Counting starts on the day this version is installed.
- **Remind:** the students who have not opened a document get one notification, at most once in 24 hours.
- **Questions** (`services/resource_questions.py`): students ask, the teacher, the admin and classmates answer. The answer of a teacher
  stands first. One answer can be marked as right. Only the teachers get a new question, only the asker gets the answers.
- **Only the running session.** An old class and a study break are read only. Nothing here changes marks or attendance.
- **Way back:** an emoji with another tap; notice, document, question and answer that a teacher or admin removed in the change history.
  Removing the own question or answer is final, like in the class chat; answers of others stay.
- **Tables** (migration 0034): `notices`, `notice_people`, `resource_views`, `resource_reactions`, `resource_questions`; `resources` has
  `removed_at` and `reminded_at`.

| Who | Endpoints |
|---|---|
| Everybody who is logged in | `GET /notices`, `GET /notices/chat`, `POST /notices/opened`; `/me/home` has `coming_up` and `questions` |
| Admin, teacher (own classes) | `GET /notices/choices`, `POST /notices/count`, `POST /notices`, `PUT`/`DELETE /notices/{id}`, `GET /notices/{id}/people` |
| Student of the class | `POST /resources/{id}/opened`, `PUT /resources/{id}/reaction`, `POST /resources/{id}/questions` |
| Teacher of the class, admin | `GET /resources/{id}/opened` (the founder too), `POST /resources/{id}/remind`, `PUT /questions/{id}/right` |
| The class, its teachers, admin | `GET /resources/{id}/questions`, `POST /questions/{id}/answers`, `PUT`/`DELETE /questions/{id}` |
| Admin, founder | `GET /reports/material`, `GET /reports/material/{offering_id}` |

- **Tests:** `test_notices.py`, `test_material.py`, `test_permission_table.py`, `portal/src/test/notices.test.tsx`,
  `mobile/test/notices_test.dart`, `mobile/test/material_test.dart`.

## 9. Checking the schema

Needs MySQL 8.0.16 or newer (not installed on this PC yet).

```powershell
mysql -u root -p -e "CREATE DATABASE mit_college CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
```
```powershell
Get-Content docs/schema.sql | mysql -u root -p mit_college
```
(PowerShell has no `<` redirect, so the file is piped in.) It must finish with no errors.

Then these checks must **fail** with an error (that proves the rules live in the database):
```sql
-- setup data
INSERT INTO programs (code, name) VALUES ('BIT', 'Bachelor of IT');
INSERT INTO subjects (program_id, code, name) VALUES (1, 'IT101', 'Information Technology');
INSERT INTO sections (program_id, name) VALUES (1, 'N');
INSERT INTO academic_sessions (name, start_date, end_date) VALUES ('Jan-Feb 2027', '2027-01-04', '2027-02-26');
INSERT INTO class_offerings (subject_id, section_id, academic_session_id) VALUES (1, 1, 1);
INSERT INTO users (role, login_id, password_hash, full_name) VALUES ('teacher', 'T001', 'x', 'Teacher One'), ('student', 'S001', 'x', 'Student One');
INSERT INTO attendance_sheets (class_offering_id, sheet_date, taken_by) VALUES (1, '2027-01-04', 1);
INSERT INTO attendance_records (sheet_id, student_id, status, marked_by, client_marked_at) VALUES (1, 2, 'P', 1, NOW());

-- each of these must FAIL
INSERT INTO attendance_sheets (class_offering_id, sheet_date, taken_by) VALUES (1, '2027-01-04', 1);           -- 2nd sheet same day
INSERT INTO attendance_records (sheet_id, student_id, status, marked_by, client_marked_at) VALUES (1, 2, 'A', 1, NOW()); -- same student twice
INSERT INTO attendance_records (sheet_id, student_id, status, marked_by, client_marked_at) VALUES (1, 1, 'X', 1, NOW()); -- bad status
INSERT INTO grade_components (subject_id, name, type, max_marks) VALUES (1, 'Attendance', 'attendance', 68), (1, 'Attendance 2', 'attendance', 68); -- two attendance parts
INSERT INTO academic_sessions (name, start_date, end_date) VALUES ('Bad', '2027-03-01', '2027-02-01'); -- end before start
```
Note: if your MySQL runs without strict mode, a bad ENUM value like `'X'` may be stored as `''` with only a warning. Stage 2 will set `sql_mode` to strict on every connection.
