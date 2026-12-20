# MIT College App

## Project
Mobile app for a college with 3 roles: student, teacher, admin.
Full requirements: docs/REQUIREMENTS.md (read it at the start of every stage).

## Stack
- App: Flutter (Android first)
- Backend: Python (FastAPI) REST API, MySQL, JWT auth

## Rules that must never break
- Permissions are enforced on the server, not only in the UI.
- A teacher can only access students/records of subjects assigned to them.
- A student can only see their own data.
- Attendance: P, LP, A. 100% attendance = 68 marks (LP weight configurable).
- No offline mode: the app needs internet (offline attendance was removed in Stage 8a at my request). Only the login is remembered offline for 30 days.

## How to work
- Work on ONE stage at a time. Plan first and wait for my approval.
- Explain each step simply, I am learning.
- Write tests and run them (and `flutter analyze`) before saying a stage is done.
- Never invent requirements. Ask if something is unclear.
- Stay inside this project folder.