# Makes the design pictures again: bash docs/ui/portal/shoot.sh
cd "$(dirname "$0")"; D=$(pwd -W)
for x in a:1-style-a-side-menu b:2-style-b-college-site c:3-style-c-course-cards login:4-login teacher:5-teacher-attendance admin:6-admin-students other:7-same-portal-other-college; do
  "/c/Program Files/Google/Chrome/Application/chrome.exe" --headless --disable-gpu --hide-scrollbars --user-data-dir="$TEMP/shoot-${x%%:*}" --window-size=1440,900 --force-device-scale-factor=1.5 --virtual-time-budget=6000 --screenshot="$D/${x#*:}.png" "file:///$D/portal.html?p=${x%%:*}" 2>/dev/null
done
