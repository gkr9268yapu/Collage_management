"""Send the "not submitted, due within 24 hours" reminders. It also deletes bell notifications older than 30 days,
and the files of things that were removed more than a year ago (setting keep_deleted_days), and old login codes and devices.
It starts the approved study breaks on their first day, and reminds the admins 7 days before a student wants to come back.
It also reminds employees who have not scanned the QR code (that is why it runs every 5 minutes).

    .\\.venv\\Scripts\\python.exe -m scripts.send_reminders           once (for testing)
    python -m scripts.send_reminders --loop                         every 5 minutes (the Docker
                                                                    "reminders" service does this)
Without the Firebase key file they only go into the bell list (see docs/DEPLOYMENT.md).
"""
import argparse
import logging
import time

from app.core.database import SessionLocal
from app.core.push import get_sender
from app.services.assignments import now
from app.services import employee_leave, employees, files, inbox, logins, office_requests, time_corrections
from app.services.reminders import send_reminders


def run_once() -> int:
    with SessionLocal() as db:
        inbox.forget_old(db)
        files.forget_old(db)
        logins.forget_old(db)
        office_requests.daily(db)
        employees.close_logins(db)
        employee_leave.daily(db)
        time_corrections.daily(db)
        return send_reminders(db, now())


def main() -> None:
    parser = argparse.ArgumentParser(description="Send due-soon reminders.")
    parser.add_argument("--loop", action="store_true", help="keep running, checking every --minutes")
    parser.add_argument("--minutes", type=int, default=5)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not get_sender().enabled:
        logging.warning("No Firebase key file: reminders go only into the bell list (no phone pop-ups).")
    while True:
        try:
            count = run_once()
            if count:
                logging.info("reminded %d student(s)", count)
        except Exception:  # keep the loop alive (database restarting, network...)
            logging.exception("reminders: this round failed; trying again later")
        if not args.loop:
            break
        time.sleep(args.minutes * 60)


if __name__ == "__main__":
    main()
