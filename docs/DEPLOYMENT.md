# Putting the app in a college's hands

This guide covers the three things a new college needs: **its config file**, **its server** and **its
app**. Each college gets its own server (own database) and its own app on the Play Store.

```
colleges/<code>/college.json  ──►  server  (setup_college, Docker package)   https://api.college.edu
                              └─►  app     (build_college.ps1)                "College name" on phones
```

---

## 1. The words, simply
| Word | Meaning |
|---|---|
| **Server** | A computer that is always on and connected to the internet. Our backend and the database run on it; every phone talks to it. |
| **VPS** | A rented server in a data centre ("virtual private server"). You get a Linux computer you control from your PC. |
| **Domain** | The server's name, e.g. `api.mitcollege.edu.np`, instead of a number like `203.0.113.7`. A **DNS record** connects the name to the number. |
| **https** | Encrypted connection: nobody on the way can read passwords, marks or chats. Needs a **certificate**; Caddy (in our package) gets a free one by itself. |
| **Docker** | Packs each program (database, server, Caddy) with everything it needs, so it runs the same on every computer. One command starts all of them. |
| **Backup** | A copy of the data kept somewhere else, so a broken disk or a mistake doesn't lose a year of attendance. |

## 2. Where to run the server (pick one)
Prices are rough and change; check before buying. A college of up to ~3,000 students fits on the
smallest choice below.

| | Choice | Cost (about) | Good | Watch out |
|---|---|---|---|---|
| **A** | **Cheap VPS** (e.g. Hetzner, DigitalOcean, AWS Lightsail, Vultr): Ubuntu 24.04, **2 GB RAM**, 2 CPUs, 40 GB disk | $5–15 / month | Simple, reliable, full control; **recommended** | You (or someone) apply updates; take off-server backups |
| **B** | **The college's own computer** in its server room | $0 rent | Data stays in the college | Needs a fixed public IP or port forwarding, power backup, someone on site; usually less reliable |
| **C** | **Managed hosting** (e.g. Railway, Render + managed MySQL) | $20–50 / month | No server to look after | Costs more; set up differs from this guide (no Docker Compose) |

**Domain:** ask the college IT to add a DNS record **A `api` → the server's IP** to their existing domain
(free), giving e.g. `api.mitcollege.edu.np`. Or buy a domain (~$10–15 / year).

## 3. Adding a new college (on your PC)
1. Copy the folder `colleges/mit` to `colleges/<code>` (e.g. `colleges/sunrise`) and edit
   `college.json`:
   - `college`: name, short name (max 10 letters, shown big in the app), `app_id` (unique,
     e.g. `np.edu.sunrise.app`, it can **never change** once on the Play Store), colour, and an optional
     logo (a square PNG, at least 512×512, in the same folder; it becomes the app icon), and an optional
     `header_logo` (a PNG of any shape, at least 64 px high, e.g. the wide coloured "MIT"; it is shown at the
     top of the home screen; without it the short name is shown as text).
   - `portal` (the website, all optional): `full_name`, `motto`, `tagline`, `logo_light` (a white logo for the dark
     login picture) and `photo` (a wide photo of the campus). Without them the login page uses the college's colour.
   - `server.api_address`: the college's `https://` address (step 2). `server.database`: a short name.
   - `rules`: attendance marks, LP weight, late penalty… (starting values; the admin can change them in
     the app later). Leave a rule out to keep the default.
   - `letter_grades`, `programs` (with sections and subjects): optional.
   - `import_columns`: the college's own column names in their Excel exports, e.g.
     `"student_no": ["Symbol Number"]`. Common names (Roll No, Student Name, Programme, …) already work.
2. Check it and make the server's secrets file (run in the `backend` folder):
   ```powershell
   .\.venv\Scripts\python.exe -m scripts.make_deploy_env ..\colleges\sunrise\college.json
   ```
   This writes `deploy/.env` with new random passwords. Keep it secret; don't email it.
   Then open `deploy/.env` in an editor and fill in the **email account** (section 5c). The server does not
   start without it, because the founder and the admins get their login code by email.
   One `deploy/.env` = one server. For a second college, make it in a copy of the project folder.

## 4. Starting the server (VPS, choice A)
On your PC you need an SSH program (Windows has `ssh` built in). Your hosting company shows the
server's IP and how to log in.

1. **Log in and secure the server** (once):
   ```bash
   ssh root@SERVER_IP
   apt update && apt upgrade -y
   ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw enable   # firewall: only ssh + web
   curl -fsSL https://get.docker.com | sh                              # installs Docker
   ```
2. **Copy the project to the server** (from your PC, in the project folder's parent):
   ```powershell
   scp -r mit-college-app root@SERVER_IP:/opt/
   ```
   (`backend/.venv`, `mobile` and `backend/.env` are not needed on the server; copying them does no harm,
   the package never reads them.)
3. **Start everything** (on the server):
   ```bash
   cd /opt/mit-college-app/deploy
   docker compose up -d --build
   docker compose ps          # db, api, caddy, backup should be "running" / "healthy"
   ```
   Caddy gets the https certificate within a minute, if the domain already points at the server.
4. **Set up the college and make the first admin** (you type the admin's password; it is not shown):
   ```bash
   docker compose exec api python -m scripts.setup_college /college/college.json
   ```
5. **Check:** open `https://api.<college domain>/health` in a browser → `{"status":"ok"}`.
   `https://.../api/v1/college` shows the college's name.

## 5. Building the app for the college (on your PC)
```powershell
.\build_college.ps1 sunrise              # try it on the emulator first (uses the config's address)
.\build_college.ps1 sunrise -Release     # signed release files in releases\sunrise\ (.aab for Play, .apk)
```
The release build refuses a plain `http://` address, a missing `college.privacy_email`, and a missing
signing key. Making the key (`.\make_signing_key.ps1 sunrise`), the signed `.aab`/`.apk` files, testing
on phones and the store steps: **docs/STORE_CHECKLIST.md**.

## 5b. Push notifications (Firebase, free) — one Firebase project per college
Without these two files everything works, just with no notifications (no phone popups, no reminders).
The "not submitted" banner on the student's home screen works either way.

1. Go to https://console.firebase.google.com, sign in with the Google account you use for this work,
   **Create a project** (e.g. "sunrise-college"); Google Analytics is not needed.
2. **Add app → Android**. Package name = the `app_id` in the college's `college.json`
   (e.g. `com.mitcollege.app`), exactly. Skip the other steps on that page.
3. Download **google-services.json** and put it in the college's folder:
   `colleges/<code>/google-services.json`. (Not secret, but keep it with the college.) The next
   `build_college.ps1` copies it into the app; a file for a different package name is refused.
4. **Project settings → Service accounts → Generate new private key**. This file is **SECRET**: it lets
   anyone send notifications as the college. Never email it, never put it in git or chat.
   - On your PC (testing): save it as `backend/firebase-key.json`.
   - On the server: save it as `deploy/secrets/firebase-key.json` (the `api` and `reminders` services
     read it from there), then `docker compose up -d`.
5. Check: log in on a phone, send a chat message from another account → the phone shows it.
   - **Emulator tip:** if nothing arrives, the emulator may have lost its connection to Google (common
     after it restores a snapshot). Turn airplane mode on and off in the emulator, then try again.
     Real phones don't need this. Tested on this PC on 2026-12-17 (Pixel 8 emulator).

What is sent: chat messages (to the class's students and teachers, not the sender), new assignments
and DQs, "grades published" (never the marks), and reminders 24 h before the due date and 24 h before
the end date for work not handed in yet. The `reminders` service checks every 5 minutes.

## 5c. The email account (login codes)
The founder, management, admin and HR need a code by email when they log in on a new phone or browser. The
server sends it from an email account of the college. A normal (free) Gmail account is enough: Google allows
about 500 emails a day.
1. Make a **new** Gmail account only for this, e.g. `sunrise.college.app@gmail.com`. Don't use your own.
2. In that account: Google Account → Security → turn on **2-Step Verification**. Then open
   https://myaccount.google.com/apppasswords, type a name (e.g. "college server") and copy the 16 letters.
   This "app password" can only send and read this mailbox, and you can delete it at any time.
3. Type it into the secret settings file yourself: `deploy/.env` on the server, `backend/.env` on your PC. Never
   put it in a chat, an email or GitHub.
   ```
   MIT_MAIL_HOST=smtp.gmail.com
   MIT_MAIL_PORT=587
   MIT_MAIL_USER=sunrise.college.app@gmail.com
   MIT_MAIL_PASSWORD=the 16 letters, without spaces
   MIT_MAIL_FROM=sunrise.college.app@gmail.com
   ```
4. Restart the server. On your PC you may leave these lines empty: then the emails are **shown in the window of
   the server** instead of being sent.

**Somebody lost their email and their backup codes:** the founder opens People and access → the person →
"Clear the email step". For the founder there is a command on the server (it asks for the login ID):
`docker compose exec api python -m scripts.clear_email_step` (on your PC, in `backend`:
`.\.venv\Scripts\python.exe -m scripts.clear_email_step`).

## 5d. The QR screen at the door (arrival times)
1. HR opens the website, **QR screen**, adds a screen (for example "Main door") and gets a link.
2. Open the link on the tablet or computer at the door, on the Wi-Fi of the college. It works once, and only on this device.
   Switch off the sleep mode of the tablet and keep it on the charger.
3. The employees scan with the installed app. Their phones must be on the Wi-Fi of the college too. If the phones use another network
   than the tablet, write that network on the page QR screen.
4. The reminders need the `reminders` service (it is in `docker-compose.yml`).

**With Cloudflare in front of the server** the server sees the addresses of Cloudflare and not those of the phones. Then the check of the
network does not work. Before you switch its proxy on, Caddy must be told to trust Cloudflare (`trusted_proxies`).

## 6. Every day / every month
| What | How |
|---|---|
| **Backups** | Automatic, once a day: `deploy/backups/db_<date>.sql.gz` (kept 14 days, `BACKUP_KEEP_DAYS`) and `deploy/backups/uploads/` (all uploaded files). **Also copy the `backups` folder off the server** regularly (e.g. weekly `scp -r root@SERVER_IP:/opt/mit-college-app/deploy/backups .`), because a backup on the same disk dies with the disk. |
| **Restore a backup** | `cd deploy && sh restore.sh backups/db_2027-01-05_0300.sql.gz` (asks first; replaces all data). Try it once on a test server so you know it works. |
| **Updating to a new version** | Copy the new project files over the old ones (keep `deploy/.env` and `deploy/backups`), then `docker compose up -d --build`. Database changes run by themselves at start (`alembic upgrade head`); nothing is lost. Take a backup first: `docker compose restart backup` makes one now. |
| **Server updates** | Monthly: `apt update && apt upgrade -y`, then `reboot` at a quiet time. Containers start again by themselves. |
| **Logs** | `docker compose logs api --tail 100` (server), `docker compose logs caddy` (https problems). |

## 7. Security list for a real server
- [ ] `MIT_ENVIRONMENT=production` (set by `make_deploy_env`): `/docs` off, weak secrets refuse to start.
- [ ] Firewall: only ports 22 (ssh), 80 and 443 open. The database has **no** open port (by design in
      `docker-compose.yml`).
- [ ] Log in to the server with an SSH key, not a password (your hosting company's guide shows how),
      then turn off password login.
- [ ] `deploy/.env` only on the server and in your password manager; never in email or chat.
- [ ] The email account (5c) has its own strong password and 2-step verification: who can read it can read codes.
- [ ] Backups copied off the server, and a restore tried once.
- [ ] Every app build for this college uses its `https://` address.
- [ ] `firebase-key.json` only in `deploy/secrets/` on the server (and your password manager).
- Known limit: there is no "requests per minute" limit yet. Password guessing is stopped by the login
  lock (10 tries → 15 minutes). If a college needs more, put the domain behind Cloudflare (free plan)
  and turn on its rate limiting.

## 8. Trying the package on this PC (with Docker Desktop)
```powershell
cd backend
.\.venv\Scripts\python.exe -m scripts.make_deploy_env ..\colleges\mit\college.json   # DOMAIN=localhost
cd ..\deploy
# fill in the email account in deploy\.env first (section 5c)
docker compose up -d --build
docker compose exec api python -m scripts.setup_college /college/college.json
curl.exe -k https://localhost/health
docker compose down        # stop (the data stays in Docker volumes; add -v to delete it)
```
Docker Desktop must be allowed to use the project folder (Settings → Resources → File sharing →
add `C:\Users\ASUS\Desktop\mit-college-app`), or the backup service fails with "user declined
directory sharing".
Caddy uses its own test certificate for `localhost`, so browsers warn about it (`-k` skips the check).
**Tested on this PC on 2026-12-17:** all four services start, https + http→https redirect, `/docs` off,
setup and first admin inside Docker, a daily backup file, and `restore.sh` putting a backup back.
Stop the normal development server first if it uses port 80/443 (it uses 8000, so usually no clash).
