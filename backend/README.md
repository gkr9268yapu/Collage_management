# MIT College backend (FastAPI + MySQL)

All commands are run in PowerShell from this `backend` folder.

## First time only
1. **Packages** (already done once on this PC):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. **Settings:** copy `.env.example` to `.env` and fill in a database password and a JWT secret
   (already done on this PC: `.env` exists with random values; never share it).
3. **Databases + app user** (asks for your MySQL root password):
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\setup_db.ps1
   ```
4. **Create the tables:**
   ```powershell
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```
5. **Create the first admin** (you choose the password):
   ```powershell
   .\.venv\Scripts\python.exe -m scripts.create_admin
   ```
6. **Create the first founder** (Stage 11a). The founder gives everybody else their access, on the website page
   *People and access*. You can make a new login, or make the admin the founder too:
   ```powershell
   .\.venv\Scripts\python.exe -m scripts.create_founder
   ```

**Forgot a password?** (sets a new one for any account, e.g. the admin):
```powershell
.\.venv\Scripts\python.exe -m scripts.set_password
```

## Every day
**Start the server:**
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
Open http://localhost:8000/docs. To try protected endpoints:
1. `POST /api/v1/auth/login` → *Try it out* → `{"login_id": "admin", "password": "..."}`
2. Copy `access_token` from the answer, click **Authorize** (top right), paste it.
3. Now every endpoint works as that user. The token lasts 60 minutes.

**Run the tests** (they use the separate `mit_college_test` database):
```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Folder map
| Folder | What is inside |
|---|---|
| `app/core` | settings, database connection, passwords & tokens, **permission rules (`access.py`)** |
| `app/models` | Python classes for the database tables |
| `app/schemas` | what each request/response looks like (checked automatically) |
| `app/services` | business rules (users, CSV import, enrollments, settings) |
| `app/routers` | the URLs; `admin/` is locked to admins in one place |
| `app/integrations` | slot for a future college portal (Moodle) |
| `migrations` | database versions; version 1 runs `../docs/schema.sql` |
| `scripts` | database setup and create-admin |
| `tests` | automatic tests |

## CSV formats
- Students: `student_no,full_name,email,phone,program_code,section_name,batch_year`
- Teachers: `employee_no,full_name,email,phone,program_code,designation`
- Enrollment: `student_no`
- Timetable (`POST /admin/timetable/import`): `session,subject_code,section_name,employee_no` — creates the classes, assigns teachers and enrolls whole sections; optional `program_code`, `batch_year` when names repeat

Only `student_no`/`employee_no`, `full_name` and `program_code` are required. Save as UTF-8 (Excel's "CSV UTF-8" works).
If any row is wrong, nothing is imported and every problem is listed with its line number.
