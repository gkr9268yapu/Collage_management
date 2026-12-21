# Security review (Stage 8a, 2026-12-17)

What was checked, what was found, and what was done. "Server" = the FastAPI backend, "app" = the
Flutter app. Re-run this list before every release.

## Already safe (checked, no change needed)
| Area | How it is protected |
|---|---|
| Passwords | Stored only as **argon2** hashes (never the password itself). Minimum 8 characters. |
| Guessing login IDs | Login takes the same time and gives the same message for an unknown ID and a wrong password. |
| Stolen refresh token | Each refresh token works once; using an old one again logs the user out on every phone. |
| Deactivated users | Checked on **every** request, so deactivation works at once. Password reset and deactivation log the user out everywhere. |
| Permissions | Checked on the server for every endpoint. `tests/test_permission_table.py` lists all 99 endpoints and tests logged-out (401), wrong role (403) and "someone else's data" (403/404). A new endpoint missing from the table fails the tests. |
| SQL injection | All database queries go through SQLAlchemy with parameters; no SQL text is built from user input. |
| File paths | Uploaded files are saved under random names (`uploads/2027/01/<random>.pdf`); a file name can't point outside the folder. |
| Upload size | 10 MB per file, 5 files per answer; CSV imports 1 MB. |
| Tokens on the phone | Kept in Android secure storage (encrypted), not in normal app storage. |
| Plain http in release | Android blocks plain http in release builds; only the debug build allows it (for the emulator). |
| Secrets | `backend/.env` holds the database password and the token secret and is in `.gitignore`. JWT secret: 64 characters; database password: 32 characters. |
| Known security holes in packages | `pip-audit`: **no known vulnerabilities** in the server packages. App packages: up to date (only small updates available, none for security). |

## Found and fixed
| # | Problem | Risk | Fix |
|---|---|---|---|
| 1 | No limit on wrong passwords | Someone could try thousands of passwords | After **10 wrong passwords in a row** the login is locked for **15 minutes** (answer 429 with a clear message). A good login resets the count; an admin password reset unlocks it. Settings: `MIT_LOGIN_MAX_FAILURES`, `MIT_LOGIN_LOCK_MINUTES`. Migration 0009. |
| 2 | Access token lived 60 minutes | A stolen token kept working for an hour after logout | Now **15 minutes**. The app renews it automatically, so users don't notice. |
| 3 | `/docs` test page open to everyone | Shows every endpoint to strangers | New setting `MIT_ENVIRONMENT=production` turns `/docs`, `/redoc` and `/openapi.json` off. |
| 4 | Weak secrets could be used on a real server | Tokens could be forged with a guessable secret | In production the server **refuses to start** if the token secret is under 32 characters, the database password under 12, or either is still `change-me`. |
| 5 | No safety headers | Browsers could guess file types, frame pages, cache private data | Every answer now has `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, and in production `Strict-Transport-Security`. |
| 6 | Uploads were checked by name only, and the file type came from the phone | A program renamed `notes.pdf`, or a file sent as `text/html`, could be passed to others | The server checks the **real content** (a PDF must start like a PDF, a photo like a photo, …) and decides the type itself from the extension. Downloads are always sent as attachments. |
| 7 | CSV exports | A student name typed as `=HYPERLINK(...)` would run as a formula when the admin opens the file in Excel | Cells starting with `= + - @` get a `'` in front, so Excel shows plain text. |
| 8 | The app could be built for a plain-http server | Passwords and marks readable on the network | A **release** build with an `http://` server address shows an error instead of starting. Release builds need `--dart-define=API_BASE_URL=https://...`. |
| 9 | Offline attendance (removed at the user's request) | Less code storing data on the phone | Removed: the phone no longer keeps class lists or marks; `POST /attendance/sync` is gone. |

## Still to do in later stages
| What | When |
|---|---|
| ~~HTTPS certificate, firewall, database not reachable from the internet, daily backups~~ | done in 8b: `deploy/` + `docs/DEPLOYMENT.md` |
| ~~Limit the size of whole requests~~ (60 MB at Caddy; imports 5 MB) | done in 8b |
| Requests per minute limit (not built; the login lock covers password guessing; Cloudflare if needed) | accepted for now |
| ~~Push notification keys (Firebase) kept secret on the server~~ | done in 8c (see below) |
| ~~App signing key: created and kept by you, never in the project folder~~ | done in 8d (see below) |
| ~~Privacy policy (what data is stored, who sees it, how long)~~ | done in 8d: `/privacy` |

## Added in 8b
- Import files: type found from the content (not the name); zip-based files (.xlsx/.ods) refused if they
  would unpack to more than 60 MB; at most 1000 rows read.
- `deploy/.env` secrets are random and written only to the file; the server package runs the api as a
  normal (non-root) user, and the database has no open port.

## Added in 8c
- The Firebase key (`firebase-key.json`) is ignored by git and lives only in `backend/` (your PC) or
  `deploy/secrets/` (server, mounted read-only). Without it nothing is sent.
- Notifications never show marks; chat previews are cut to 80 characters.
- Phones are forgotten at logout, password reset and deactivation, so a phone that changes hands
  stops getting the old person's notifications.
- Only the phone's own user can register it (`POST /me/devices` needs a login); the due-soon list is
  for students and only their own work.

## Added in 8d
- Signing keys live outside the project (`%USERPROFILE%\college-keys\<code>`); the password is typed
  only by you into `make_signing_key.ps1` (hidden), and the script refuses to replace an existing key.
  `key.properties` holds the password in plain text, so that folder must stay private (and backed up).
- A release build refuses: an `http://` server, a missing privacy contact, or a missing college key
  (it never falls back to the debug key). `releases/` is ignored by git.
- The privacy page is plain HTML with the college's name and email escaped, and no scripts.

## Added after 8d
- Temporary passwords expire after `temp_password_days` (7, range 1–90). The check runs only after
  the right password, so it doesn't reveal anything to someone guessing. Changing the password clears it.
- The passwords Excel file is made on the admin's phone and saved where the admin chooses; the server
  never stores a password in plain text. The admin should delete the file once everyone has logged in.
- Test APKs (`build_test_apk.ps1`, profile build) allow plain http and use the debug key: only for the
  home Wi-Fi, never for the store. Release builds still refuse http.

## Added with the portal (website)
- The long login is an HttpOnly, SameSite=Strict cookie (Secure on a real server), sent only to `/api/v1/auth/web`;
  the short token is only in memory. Nothing secret is in localStorage.
- Content-Security-Policy: only the portal's own scripts and fonts may load, and no other site may show it in a frame.
- Only the three pictures named in `college.json` can be read from the college's folder.
- Formatted answers are drawn piece by piece as text, never as HTML; links must be http, https or mailto.
- Quill is fixed at 2.0.2 (2.0.3 has a known script-injection problem in its HTML export). Check before updating.
- After logout everything the page had loaded is cleared, for shared computers.

## Known limits (accepted)
- A login lock can be triggered on purpose by someone who knows a login ID (they type 10 wrong
  passwords). It only lasts 15 minutes and the admin can unlock it with a password reset.
- An access token can't be cancelled before its 15 minutes run out (logout cancels the refresh
  token, so the session can't be renewed).
