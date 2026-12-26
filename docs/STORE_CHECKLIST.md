# Release, store and phone-testing checklist (Stage 8d)

Plain-words guide for putting one college's app on phones and, later, in the stores.
Nothing here has been uploaded anywhere yet: you decide when.

Order that fits your plan: **test on real phones → add iOS (needs a Mac) → show it to colleges →
publish on the Play Store / App Store.**

---

## 1. The words, simply
| Word | Meaning |
|---|---|
| **Signing key** | A file that proves an app update comes from you. Every update of a college's app must be signed with the **same** key. One key per college. |
| **.aab** (app bundle) | The file you upload to the Play Store. Google makes the phone-sized installs from it. |
| **.apk** | An app file you can install directly on a phone (sent by USB, email, Drive…). |
| **Build number** | Grows with every build. The Play Store refuses a build number it has seen before. |
| **Play App Signing** | Google keeps the final signing key; your key becomes an "upload key". If you lose it, Google can reset it. Recommended. |
| **Internal testing** | A private Play Store track: up to 100 testers you invite get the app from the store before anyone else. |

---

## 2. Make the college's signing key (once per college)
In PowerShell, in the project folder:
```powershell
.\make_signing_key.ps1 mit
```
- It asks for a password twice (at least 8 characters; nothing shows while you type).
- It makes `%USERPROFILE%\college-keys\mit\upload-key.jks` and `key.properties`, **outside** the project,
  so the key never ends up in git or in a zip of the project.
- **Right away:** copy the `college-keys\mit` folder to a USB stick or cloud drive you trust, and save
  the password in your password manager. Never email it or paste it in chat.
- Running it again for the same college is refused (a new key would stop updates of the old app).

## 3. Build the release files
Before the first release, `colleges/<code>/college.json` needs:
- `server.api_address`: the college's real `https://` address (see DEPLOYMENT.md)
- `college.privacy_email`: **the college's own email** for privacy questions (shown on the privacy
  page). The college answers those questions, not you.

```powershell
.\build_college.ps1 mit -Release
```
It refuses to build if one of these is missing, and says what to do. Result, in `releases\mit\`:
- `mit-1.0.0-build26121720.aab`: upload to the Play Store
- `mit-1.0.0-build26121720.apk`: install directly on phones

The version name (1.0.0) is in `mobile\pubspec.yaml`: raise it for real changes (1.0.1, 1.1.0…).
The build number is the date and hour automatically; `-BuildNumber 7` sets it yourself.

## 4. Testing on different phone models (before showing it to colleges)
**Way A: phone on a USB cable (quickest, uses this PC's server)**
1. On the phone: Settings → About phone → tap *Build number* 7 times → Developer options → turn on
   *USB debugging*. Connect the cable and allow this PC.
2. Phone and PC on the same Wi-Fi. Find the PC's address: `ipconfig` → *IPv4 Address*
   (e.g. 192.168.1.20).
3. Start the server so the phone can reach it:
   `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000` (in `backend`).
   When Windows asks, allow Python on *private* networks.
4. In `colleges\mit\college.json` set `"api_address": "http://192.168.1.20:8000"` (your number),
   then `.\build_college.ps1 mit -Device <phone>` (`flutter devices` shows the phone's name).
   Put the address back to `http://10.0.2.2:8000` for the emulator afterwards.

**Way B: the real release .apk (what a college gets)**
A release app only talks to an `https://` server. So first start the server package on a real server
with a domain (DEPLOYMENT.md, choice A), build with `-Release`, and send the `.apk` to the test phones
(Drive / USB). On the phone, allow "install unknown apps" for the app you open it with.

**Way C: many screens at once, including an iPhone, with no Mac (the web test version)**
`.\test_web.ps1` builds the app as a web page and starts the server for your Wi-Fi. It prints an
address like `http://192.168.1.76:8000/app/`: open it on any phone or computer on the **same Wi-Fi**,
e.g. admin in the PC's browser, teacher on the emulator, student in Safari on the iPhone, another
student in a private window. Each window logs in by itself. No push notifications on the web (use the
emulator for those). For testing only: it is never part of what colleges get, and runs only while
developing. The first time, allow Python on *private* networks when Windows asks.

**What to check on each phone** (small screen, big screen, an older Android, a new one):
- [ ] Login, and the app opens again without a login the next day (30-day session).
- [ ] Home tiles fit; nothing cut off; light and dark mode.
- [ ] Notifications: allowed at first start, a chat message arrives, tapping it opens the chat.
- [ ] Picking a file and a photo, opening a downloaded file.
- [ ] Profile → Privacy policy opens the college's page.
- [ ] Turn Wi-Fi off: a clear "no internet" message, no crash.

---

## 5. Play Store: publishing (later)
### Whose account? (decide before the first college)
| | **Your own developer account** | **Each college's own account** |
|---|---|---|
| Cost | $25 once (for all colleges) | $25 once per college |
| Store shows as publisher | your name / company | the college |
| Who uploads updates | you | you, invited to their account as a user with release rights |
| Good when | you sell the app as a product | the college wants the app in its own name |

Either way the college's `privacy_email` stays the privacy contact.
A new **personal** account must run a closed test with at least 12 testers for 14 days before it can
publish to everyone; an **organisation** account (needs a D-U-N-S number) doesn't.

### Steps (same for both)
1. play.google.com/console → **Create app**: the college's app name, *App*, *Free*.
2. **Play App Signing**: accept (Google keeps the app key; your key is the upload key).
3. **Testing → Internal testing → Create release** → upload the `.aab` → add testers' emails → roll out.
4. Fill in **App content** (answers in section 6), **Store listing** (section 7).
5. Closed test if your account needs it (above), then **Production → Create release** with the same
   `.aab` → *Send for review* (usually a few days).
6. Each update: raise the version in `pubspec.yaml`, `.\build_college.ps1 <code> -Release`, upload the new
   `.aab` as a new release.

## 6. App content answers (Play Console → Policy → App content)
**Privacy policy:** `https://<college domain>/privacy`

**Ads:** No, the app contains no ads.

**App access:** "All or some functionality is restricted" → give Google a **test student login** (and
the steps: choose Student, type the ID and password). Make a separate test account for this; never a
real student's.

**Target audience:** 18 and over (college students and staff). If a college has students under 18,
tell me first: Play then has extra rules for the app.

**Content rating questionnaire:** category *Utility, Productivity, Communication or Other* →
violence / sexual content / language / drugs / gambling: **No** to all. Users can communicate
(class chat): **Yes**, and it is moderated by the college (admins can remove messages). Shares
location: **No**. Digital purchases: **No**.

**Account deletion:** users can't create accounts themselves (the college admin creates them), so
Play's "delete your account in the app" rule does not apply. If the form asks anyway: "Accounts are
created and removed by the college. To delete your account and data, contact the college at
<privacy_email>." The admin deactivates the account in the Students/Teachers portal.

**Data safety form** (Collected = stored on the college's server; **not shared** with anyone for
their own use; **all encrypted in transit**: Yes; users can ask for deletion: Yes, via the college):
| Data type (Play's names) | Collected | Why (Play's purposes) | Optional? |
|---|---|---|---|
| Personal info → Name | Yes | App functionality, Account management | Required |
| Personal info → Email address, Phone number | Yes (if the college enters them) | Account management | Optional |
| Personal info → User IDs (student / employee number) | Yes | App functionality, Account management | Required |
| Personal info → Address, Other info (date of birth, gender, ID numbers, emergency contacts, enrollment) | Yes (if the college enters them) | Account management | Optional |
| Personal info → Race and ethnicity | Yes (if the college enters the ethnic group) | Account management | Optional |
| Messages → Other in-app messages (class chat) | Yes | App functionality | Optional (you choose to write) |
| Photos and videos → Photos | Yes (only photos you choose to send) | App functionality | Optional |
| Files and docs | Yes (assignment files you hand in, chat files) | App functionality | Optional |
| App activity → Other user-generated content (answers, poll votes) | Yes | App functionality | Optional |
| Device or other IDs (the notification token) | Yes | App functionality (notifications) | Optional (allow notifications) |
| Location, Contacts, Financial, Health, Web browsing, Audio | **No** | | |

Firebase Cloud Messaging only delivers notifications for the app; Play counts that as a *service
provider*, not *sharing*.

**Government / financial / health app declarations:** No.

## 7. Store listing (per college)
- **App name:** the college's name (max 30 characters), e.g. "MIT College".
- **Short description** (max 80): "Attendance, assignments, marks and class announcements for MIT College."
- **Full description:** what each role can do (students: attendance %, assignments, marks, class chat;
  teachers: take attendance, mark work, chat with classes; admin: manage everything), "Accounts are
  given by the college", and the privacy page address.
- **App icon:** 512 × 512 PNG (the college's logo; the same file as `college.logo`).
- **Feature graphic:** 1024 × 500 PNG/JPG (the college's name and colour; no screenshots in it).
- **Phone screenshots:** 2–8, e.g. 1080 × 2400 from the emulator, with **test data only**: login,
  student home, attendance %, an assignment, the chat, the grade page. (Take them after the demo data
  cleanup at the end, so no real names show.)
- **Category:** Education. **Contact email:** for store questions; this can be yours or the college's.

---

## 8. iOS (iPhone) later: what's needed
This Windows PC **cannot build iPhone apps**. You need:
- a **Mac** (any recent MacBook / Mac mini; a rented cloud Mac also works) with **Xcode**;
- an **Apple Developer account**: $99 per year (yours, or the college's, as for Google above).

Steps, when you have them (I can do the project part with you then):
1. Copy the project to the Mac, install Flutter, run `flutter create --platforms=ios .` in `mobile`
   (adds the `ios` folder; Android stays as it is).
2. Bundle ID = the college's `app_id` (set in Xcode → Runner → Signing & Capabilities), and the app
   name from `college.name`. `build_college.ps1` will need an iOS part for this (a small change then).
3. **Push:** in Firebase add an *iOS app* with the same ID → download `GoogleService-Info.plist` into
   `ios/Runner`; in the Apple Developer site make an **APNs key** and upload it in Firebase → Project
   settings → Cloud Messaging. In Xcode add *Push Notifications* and *Background Modes → Remote
   notifications*. (The app already reports itself as "ios" to the server.)
4. In `ios/Runner/Info.plist` add the texts iPhones show when the app asks: photo library
   (`NSPhotoLibraryUsageDescription`: "To send photos to your class") and camera if used.
5. **App Store Connect:** create the app, fill **App Privacy** (same data as the table in section 6:
   all "Linked to the user", "Not used for tracking"), age rating, a test login for review, screenshots
   for 6.7" and 6.5" iPhones.
6. `flutter build ipa --release --dart-define-from-file=college/defines.json` → upload with Xcode or
   *Transporter* → **TestFlight** for testers → submit for review.

Checked already: the app uses only plugins that work on iPhone (secure storage, file picker, Firebase
messaging, url_launcher); nothing in the app's code is Android-only.
