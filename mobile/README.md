# MIT College – mobile app (Flutter, Android)

## Run it on the emulator
1. Start the backend (in `backend/`):
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```
2. Start the Pixel 8 emulator (Android Studio → Device Manager → ▶, or `flutter emulators --launch Pixel_8`).
3. In this folder:
   ```powershell
   flutter run
   ```
   While it runs: press `r` for hot reload, `R` for restart, `q` to quit.

The emulator reaches your PC's server at `http://10.0.2.2:8000` (that address means "the PC" inside the emulator).
For a real phone or another server, pass the address:
```powershell
flutter run --dart-define=API_BASE_URL=http://192.168.1.10:8000
```
(The backend must then listen on that address, e.g. `uvicorn ... --host 0.0.0.0`.)
Plain `http` is allowed only in debug builds; a real release must use `https`.

## Check the code
```powershell
flutter analyze
flutter test
```
Tests use a fake server, so they don't need the backend running.

## Folders
- `lib/core/` – settings, server connection (tokens, auto-refresh), saved session, theme, screen routing
- `lib/data/` – data models and the login/profile calls
- `lib/features/` – screens: `auth` (login, set password, splash), `home` (tiles), `profile`,
  `admin` (Students, Teachers, Course: programs, sessions, classes, CSV imports),
  `attendance` (classes, today's sheet, history, summary, export, student view, settings)
  `assignments` (week list, create/edit, hand in, marking with the late penalty, DQ forum),
  `grades` (Grade tile, gradebook, typing marks, mark parts, letter table), `course` (Course tile)
- `lib/offline/` – teachers' offline attendance: the phone's SQLite database and the sync service
- `test/` – unit and screen tests (`support.dart` has the fake server)

## Try offline attendance (teachers)
1. Log in as a teacher and open **Attendances** once while online (the phone keeps the class lists).
2. On the emulator pull down the top bar and turn on **Airplane mode**.
3. Open a class, tap some boxes, **Save**: "Saved on this phone".
4. Turn Airplane mode off: the marks are sent by themselves (or tap **Sync now** on the class list).

## First-time setup notes
The first `flutter run` downloads Android build parts (NDK 28.2, SDK platforms, CMake) and takes several minutes.
