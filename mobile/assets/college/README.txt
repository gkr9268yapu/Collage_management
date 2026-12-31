build_college.ps1 (backend/scripts/college_app.py) copies the college's header logo here as
header_logo.png, from "header_logo" in colleges/<code>/college.json. Without one, the app shows the
college's short name as text.
Also login_photo.jpg and login_logo.png for the login page, from "photo" and "logo_light" under "portal".
Without a photo, the top of the login page is the college colour. Don't put files here by hand: the next build replaces them.
