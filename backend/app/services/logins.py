"""Safe login: known devices, the code by email, backup codes, "Where I am logged in" (Stage 11d, rule 1.25).

  known device    the password is enough
  new device      founder, management, admin and HR also need a code (levels.needs_code). It comes by email, or it
                  is one of their ten backup codes. The first time this also confirms the email address.

A device is known by a long random key that only this phone or browser has (a cookie, or the safe storage of the
phone). An access token says from which device it is, so a device that is taken out of the list stops at once.

The login in two steps: `start` after the password gives the tokens, or a ticket. The ticket and the code together
(`finish_step`) give the tokens.
"""
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import BackgroundTasks, HTTPException, Request, status
from sqlalchemy import delete, exists, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import mail
from app.core.config import get_settings
from app.core.database import utcnow
from app.core.levels import needs_code
from app.core.security import create_access_token, hash_token, new_refresh_token, verify_password
from app.models import BackupCode, CollegeInfo, LoginCode, LoginDevice, RefreshToken, User
from app.schemas.logins import LoginDeviceOut, LoginsOut, StepOut
from app.schemas.auth import TokenOut
from app.services import settings as settings_service

CODE_MINUTES = 10  # a code works this long
TICKET_MINUTES = 30  # after that: the password again
TRIES = 5  # for one code
ALL_TRIES = 15  # for one login
WAIT_SECONDS = 60  # before a new code can be sent
CODES_PER_HOUR = 10  # for one person
BACKUP_CODES = 10
_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # without 0 O 1 I, which look the same on paper
START_AGAIN = "This took too long. Please log in again"


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


# ---------- which device is it ----------
@dataclass
class Client:
    """The phone or browser that is asking."""

    key: str  # its secret key; a new one when it has none yet
    name: str
    kind: str  # web or app
    ip: str | None

    @property
    def key_hash(self) -> str:
        return hash_token(self.key)


_BROWSERS = (("Edg", "Edge"), ("OPR/", "Opera"), ("SamsungBrowser", "Samsung Internet"), ("Firefox/", "Firefox"),
             ("FxiOS", "Firefox"), ("CriOS", "Chrome"), ("Chrome/", "Chrome"), ("Safari/", "Safari"))
_SYSTEMS = (("Windows", "Windows"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("CrOS", "Chromebook"),
            ("Mac OS X", "Mac"), ("Linux", "Linux"))


def _browser(agent: str) -> str:
    browser = next((name for sign, name in _BROWSERS if sign in agent), "Browser")
    system = next((name for sign, name in _SYSTEMS if sign in agent), None)
    return f"{browser} on {system}" if system else browser


def client_of(request: Request, key: str | None, kind: str, device_name: str | None = None) -> Client:
    agent = request.headers.get("user-agent", "")
    if kind == "app" and "Mozilla" not in agent:
        name = "App on iPhone" if device_name == "ios" else "App on Android"
    else:
        name = _browser(agent) + (" (app)" if kind == "app" else "")
    if not key or not 32 <= len(key) <= 200:
        key = secrets.token_urlsafe(48)
    return Client(key, name, kind, request.client.host[:45] if request.client else None)


def _device(db: Session, user: User, client: Client) -> LoginDevice | None:
    return db.scalar(select(LoginDevice).where(LoginDevice.user_id == user.id, LoginDevice.key_hash == client.key_hash))


def _known(device: LoginDevice | None) -> bool:
    return device is not None and device.trusted_until is not None and device.trusted_until > utcnow()


def known_days(db: Session) -> int:
    return settings_service.get_int(db, "known_device_days", 90)


def _used_now(db: Session, user: User, client: Client, trust: bool) -> LoginDevice:
    device = _device(db, user, client)
    if device is None:
        device = LoginDevice(user_id=user.id, key_hash=client.key_hash, created_at=utcnow())
        db.add(device)
    device.name, device.kind, device.last_ip, device.last_used_at = client.name, client.kind, client.ip, utcnow()
    if trust:
        device.trusted_until = utcnow() + timedelta(days=known_days(db))
    db.flush()
    return device


# ---------- tokens ----------
def issue_tokens(db: Session, user: User, device: LoginDevice, expires_at: datetime | None = None) -> TokenOut:
    """An access token and a refresh token for this device. The caller commits."""
    if expires_at is None:
        expires_at = utcnow() + timedelta(days=settings_service.get_int(db, "session_days", 30))
    raw, token_hash = new_refresh_token()
    db.add(RefreshToken(user_id=user.id, device_id=device.id, token_hash=token_hash, device_name=device.name,
                        expires_at=expires_at))
    return TokenOut(
        access_token=create_access_token(user.id, user.role, device.id), refresh_token=raw,
        expires_in=get_settings().access_token_minutes * 60, session_expires_at=expires_at,
        must_change_password=user.must_change_password)


def device_of(db: Session, user: User, device_id: int | None) -> LoginDevice | None:
    """The device of a login that is still allowed, asked on every request. None: it was taken out of the list, or
    this person got a level that needs a code after the login."""
    if device_id is None:
        return None
    device = db.get(LoginDevice, device_id)
    if device is None or device.user_id != user.id or (device.trusted_until is None and needs_code(user)):
        return None
    return device


def refreshed(db: Session, user: User, row: RefreshToken, ip: str | None) -> LoginDevice | None:
    """The same question for a refresh. A login from before Stage 11d has no device yet and gets one here."""
    if row.device_id is None:
        if needs_code(user):
            return None
        client = Client(secrets.token_urlsafe(48), {"ios": "App on iPhone", "android": "App on Android"}.get(
            row.device_name or "", "Browser"), "app" if row.device_name in ("ios", "android") else "web", ip)
        device = _used_now(db, user, client, trust=False)
        row.device_id = device.id
        return device
    device = device_of(db, user, row.device_id)
    if device is not None:
        device.last_used_at, device.last_ip = utcnow(), ip
    return device


def log_out_everywhere(db: Session, user_id: int, keep: int | None = None) -> None:
    """All devices are unknown again and logged out, except `keep`. The caller commits."""
    # (the login and the notifications of a device go with it, ON DELETE CASCADE)
    where = [LoginDevice.user_id == user_id] + ([LoginDevice.id != keep] if keep is not None else [])
    db.execute(delete(LoginDevice).where(*where))
    db.execute(delete(LoginCode).where(LoginCode.user_id == user_id))
    end_sessions(db, user_id)


def end_sessions(db: Session, user_id: int) -> None:
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
               .values(revoked_at=utcnow()))


# ---------- codes ----------
def _scrambled(user_id: int, code: str) -> str:
    """Six digits are quickly guessed from a normal hash, so the secret of the server goes in too."""
    return hmac.new(get_settings().jwt_secret.encode(), f"{user_id}:{code}".encode(), hashlib.sha256).hexdigest()


def _same(user_id: int, typed: str, stored: str | None) -> bool:
    return stored is not None and hmac.compare_digest(_scrambled(user_id, typed), stored)


def _new_code() -> str:
    return f"{secrets.randbelow(10 ** 6):06d}"


def _plain(typed: str) -> str:
    return re.sub(r"[\s\-]", "", typed).upper()


def hidden(email: str) -> str:
    """g•••@gmail.com: enough to know which mailbox to open, but not the whole address."""
    name, _, domain = email.partition("@")
    return f"{name[:1]}•••@{domain}"


def _college(db: Session) -> str:
    info = db.scalar(select(CollegeInfo).limit(1))
    return info.name if info else "College"


def _backup_codes(db: Session, user: User) -> list[str]:
    """Ten new ones; the old ones stop working. Only now can they be read."""
    db.execute(delete(BackupCode).where(BackupCode.user_id == user.id))
    codes = ["".join(secrets.choice(_LETTERS) for _ in range(8)) for _ in range(BACKUP_CODES)]
    db.add_all(BackupCode(user_id=user.id, code_hash=_scrambled(user.id, c)) for c in codes)
    return [f"{c[:4]}-{c[4:]}" for c in codes]


def _use_backup(db: Session, user: User, typed: str) -> bool:
    if user.email_confirmed_at is None or len(typed) != 8:
        return False
    row = db.scalar(select(BackupCode).where(BackupCode.user_id == user.id, BackupCode.used_at.is_(None),
                                             BackupCode.code_hash == _scrambled(user.id, typed)).with_for_update())
    if row is None:
        return False
    row.used_at = utcnow()
    return True


def backup_left(db: Session, user: User) -> int:
    return db.scalar(select(func.count()).select_from(BackupCode).where(
        BackupCode.user_id == user.id, BackupCode.used_at.is_(None))) or 0


def _too_many(db: Session, user: User) -> bool:
    sent = db.scalar(select(func.sum(LoginCode.sends)).where(
        LoginCode.user_id == user.id, LoginCode.created_at > utcnow() - timedelta(hours=1)))
    return (sent or 0) >= CODES_PER_HOUR


def _send(db: Session, user: User, row: LoginCode) -> str | None:
    """Sends the code of a login. None, or the reason why not. Saved before the sending, so nothing waits for it."""
    if _too_many(db, user):
        db.commit()
        return "Too many codes were sent. Try again in an hour"
    code = _new_code()
    row.code_hash, row.tries, row.sends, row.sent_at = _scrambled(user.id, code), 0, row.sends + 1, utcnow()
    db.commit()
    first = user.email_confirmed_at is None
    text = (f"Hello {user.full_name},\n\nyour code is: {code}\n\n"
            + ("It confirms that this is your email address. " if first else "")
            + f"It works for {CODE_MINUTES} minutes.\nSomebody typed your password on: {row.device_name}.\n\n"
            "Was it not you? Then give the code to nobody and change your password. The college will never ask you "
            "for this code.\n")
    try:
        mail.send(row.email, f"{code} is your login code", text, _college(db))
    except mail.MailError:
        return "The email could not be sent. Please try again in a few minutes"
    return None


def step_out(db: Session, user: User, row: LoginCode, ticket: str, problem: str | None = None) -> StepOut:
    first = user.email_confirmed_at is None
    return StepOut(ticket=ticket, first=first, needs_email=row.email is None, may_change_email=user.email is None,
                   email=None if row.email is None else row.email if user.email is None else hidden(row.email),
                   problem=problem, backup=not first and backup_left(db, user) > 0,
                   wait_seconds=0 if row.sent_at is None or problem else WAIT_SECONDS, minutes=CODE_MINUTES)


# ---------- the login ----------
def start(db: Session, user: User, client: Client) -> TokenOut | StepOut:
    """After the right password. The caller commits when it gets tokens."""
    if not needs_code(user):
        user.last_login_at = utcnow()
        return issue_tokens(db, user, _used_now(db, user, client, trust=False))
    if _known(_device(db, user, client)):
        user.last_login_at = utcnow()
        return issue_tokens(db, user, _used_now(db, user, client, trust=False))
    ticket = secrets.token_urlsafe(48)
    row = LoginCode(user_id=user.id, purpose="login", ticket_hash=hash_token(ticket), key_hash=client.key_hash,
                    device_name=client.name, kind=client.kind, email=user.email, created_at=utcnow())
    db.add(row)
    db.commit()
    return step_out(db, user, row, ticket, _send(db, user, row) if user.email else None)


def _open(db: Session, ticket: str, purpose: str) -> tuple[LoginCode, User]:
    """The row is locked, so nobody types several codes at the same moment."""
    row = db.scalar(select(LoginCode).where(LoginCode.ticket_hash == hash_token(ticket), LoginCode.purpose == purpose)
                    .with_for_update())
    user = db.get(User, row.user_id) if row is not None else None
    if (row is None or row.done_at is not None or row.all_tries >= ALL_TRIES or user is None or not user.may_log_in
            or row.created_at < utcnow() - timedelta(minutes=TICKET_MINUTES)):
        raise _error(status.HTTP_410_GONE, START_AGAIN)
    return row, user


def _taken(db: Session, user: User, email: str) -> bool:
    return db.scalar(select(User.id).where(func.lower(User.email) == email.lower(), User.id != user.id)) is not None


TAKEN = "This email is already used by another account"


def set_step_email(db: Session, ticket: str, email: str) -> StepOut:
    """The first login of a person without an email address: they type it, and the code goes there."""
    row, user = _open(db, ticket, "login")
    if user.email is not None:
        raise _error(status.HTTP_409_CONFLICT, "The college has your email address already. Ask the office to change it")
    if _taken(db, user, email):
        raise _error(status.HTTP_409_CONFLICT, TAKEN)
    row.email = email
    return step_out(db, user, row, ticket, _send(db, user, row))


def resend(db: Session, ticket: str) -> StepOut:
    row, user = _open(db, ticket, "login")
    if row.email is None:
        raise _error(status.HTTP_409_CONFLICT, "Type your email address first")
    if row.sent_at is not None and utcnow() < row.sent_at + timedelta(seconds=WAIT_SECONDS):
        raise _error(status.HTTP_429_TOO_MANY_REQUESTS, "Please wait a minute before you ask for a new code")
    return step_out(db, user, row, ticket, _send(db, user, row))


def _wrong(db: Session, row: LoginCode) -> HTTPException:
    """Counts a wrong code. After five the code is worthless."""
    row.tries, row.all_tries = row.tries + 1, row.all_tries + 1
    left = TRIES - row.tries
    if left <= 0:
        row.code_hash = row.old_code_hash = None
    db.commit()
    if row.all_tries >= ALL_TRIES:
        return _error(status.HTTP_410_GONE, "Too many wrong codes. Please log in again")
    if left <= 0:
        return _error(status.HTTP_400_BAD_REQUEST, "Too many wrong codes. Send a new one")
    return _error(status.HTTP_400_BAD_REQUEST, f"Wrong code. You can try {left} more time{'' if left == 1 else 's'}")


def _check_time(row: LoginCode) -> None:
    if row.sent_at is not None and row.code_hash and utcnow() > row.sent_at + timedelta(minutes=CODE_MINUTES):
        raise _error(status.HTTP_400_BAD_REQUEST, "This code is too old. Send a new one")


@dataclass
class Done:
    user: User
    tokens: TokenOut
    backup_codes: list[str] | None  # shown once, after the first login


def finish_step(db: Session, ticket: str, typed: str, client: Client, background: BackgroundTasks) -> Done:
    row, user = _open(db, ticket, "login")
    if row.key_hash != client.key_hash or row.kind != client.kind:  # the code must be typed on the device that has the password
        raise _error(status.HTTP_410_GONE, START_AGAIN)
    code, first = _plain(typed), user.email_confirmed_at is None
    if not _use_backup(db, user, code):
        if len(code) == 6:
            _check_time(row)
        if not _same(user.id, code, row.code_hash):
            raise _wrong(db, row)
    codes = None
    if first:
        if user.email is None:
            if _taken(db, user, row.email):
                raise _error(status.HTTP_409_CONFLICT, TAKEN)
            user.email = row.email
        user.email_confirmed_at = utcnow()
        codes = _backup_codes(db, user)
    row.done_at = user.last_login_at = utcnow()
    client.name = row.device_name or client.name
    tokens = issue_tokens(db, user, _used_now(db, user, client, trust=True))
    try:
        db.commit()
    except IntegrityError:  # somebody else took this address at the same moment
        db.rollback()
        raise _error(status.HTTP_409_CONFLICT, TAKEN) from None
    if not first:
        _tell(background, db, user, user.email, "New login to your account",
              f"somebody logged in to your account on a new device.\n\nDevice: {client.name}\n"
              f"Time: {_time()}\nNetwork address: {client.ip or 'unknown'}\n\n"
              "Was it you? Then you don't need to do anything.\n"
              "Was it not you? Change your password now. Then all other devices are logged out.")
    return Done(user, tokens, codes)


def _time() -> str:
    now = datetime.now()
    return f"{now.day} {now:%B %Y}, {now.hour % 12 or 12}:{now:%M} {'am' if now.hour < 12 else 'pm'}"


def _tell(background: BackgroundTasks, db: Session, user: User, to: str, subject: str, text: str) -> None:
    """A warning. It is sent after the answer, and nothing goes wrong when it can't be sent."""
    background.add_task(_quietly, to, subject, f"Hello {user.full_name},\n\n{text}\n", _college(db))


def _quietly(*mail_parts: str) -> None:
    try:
        mail.send(*mail_parts)
    except mail.MailError:
        pass  # (mail.py wrote it into the log)


# ---------- my own email address ----------
def ask_new_email(db: Session, user: User, password: str, email: str) -> StepOut:
    """People who need a code change their address with a code from the old one and a code from the new one.
    Otherwise somebody with the password could send all codes to themselves."""
    if not needs_code(user):
        raise _error(status.HTTP_409_CONFLICT, "Change your email under My profile")
    if not verify_password(password, user.password_hash)[0]:
        raise _error(status.HTTP_400_BAD_REQUEST, "The password is wrong")
    if user.email is not None and user.email.lower() == email.lower():
        raise _error(status.HTTP_409_CONFLICT, "This is your email address already")
    if _taken(db, user, email):
        raise _error(status.HTTP_409_CONFLICT, TAKEN)
    if _too_many(db, user):
        raise _error(status.HTTP_429_TOO_MANY_REQUESTS, "Too many codes were sent. Try again in an hour")
    ticket, new, old = secrets.token_urlsafe(48), _new_code(), _new_code()
    confirmed = user.email_confirmed_at is not None
    db.add(LoginCode(user_id=user.id, purpose="email", ticket_hash=hash_token(ticket), email=email, sends=1,
                     code_hash=_scrambled(user.id, new), old_code_hash=_scrambled(user.id, old) if confirmed else None,
                     sent_at=utcnow(), created_at=utcnow()))
    db.commit()
    college, problem = _college(db), None
    try:
        mail.send(email, f"{new} is your code", f"Hello {user.full_name},\n\nyour code is: {new}\n\nIt confirms that this "
                  f"is your new email address. It works for {CODE_MINUTES} minutes.\n", college)
    except mail.MailError:
        raise _error(status.HTTP_503_SERVICE_UNAVAILABLE,
                     "The email could not be sent. Please try again in a few minutes") from None
    if confirmed:
        try:
            mail.send(user.email, f"{old} is your code", f"Hello {user.full_name},\n\nyour code is: {old}\n\nSomebody wants "
                      f"to change the email address of your account to {hidden(email)}. The code works for "
                      f"{CODE_MINUTES} minutes.\n\nWas it not you? Then give the code to nobody and change your "
                      "password.\n", college)
        except mail.MailError:
            problem = "The email to your old address could not be sent. Use a backup code instead"
    return StepOut(ticket=ticket, first=not confirmed, needs_email=False, may_change_email=False, email=email,
                   problem=problem, backup=confirmed and backup_left(db, user) > 0, wait_seconds=WAIT_SECONDS,
                   minutes=CODE_MINUTES)


def change_email(db: Session, user: User, ticket: str, new_code: str, old_code: str | None,
                 background: BackgroundTasks) -> None:
    row, owner = _open(db, ticket, "email")
    if owner.id != user.id:
        raise _error(status.HTTP_410_GONE, "This took too long. Please start again")
    _check_time(row)
    if not _same(user.id, _plain(new_code), row.code_hash):
        raise _wrong(db, row)
    if user.email_confirmed_at is not None:
        typed = _plain(old_code or "")
        if not (_same(user.id, typed, row.old_code_hash) or _use_backup(db, user, typed)):
            raise _wrong(db, row)
    if _taken(db, user, row.email):
        raise _error(status.HTTP_409_CONFLICT, TAKEN)
    before = user.email
    user.email = row.email
    user.email_confirmed_at = row.done_at = utcnow()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _error(status.HTTP_409_CONFLICT, TAKEN) from None
    if before:
        _tell(background, db, user, before, "Your email address was changed",
              f"the email address of your account is now {hidden(row.email)}. Codes go there from now on.\n\n"
              "Was it not you? Tell the college office at once.")


def new_backup_codes(db: Session, user: User, password: str) -> list[str]:
    if not needs_code(user) or user.email_confirmed_at is None:
        raise _error(status.HTTP_409_CONFLICT, "You log in without a code, so you don’t need backup codes")
    if not verify_password(password, user.password_hash)[0]:
        raise _error(status.HTTP_400_BAD_REQUEST, "The password is wrong")
    codes = _backup_codes(db, user)
    db.commit()
    return codes


# ---------- the office helps (lost email) ----------
def clear_email_step(db: Session, target: User) -> None:
    """The next login asks for an email address again. The caller has checked who may do this, and commits."""
    target.email = None
    target.email_confirmed_at = None
    db.execute(delete(BackupCode).where(BackupCode.user_id == target.id))
    log_out_everywhere(db, target.id)


# ---------- Where I am logged in ----------
def _logged_in():
    return exists().where(RefreshToken.device_id == LoginDevice.id, RefreshToken.revoked_at.is_(None),
                          RefreshToken.expires_at > utcnow())


def my_logins(db: Session, user: User, current: int | None) -> LoginsOut:
    rows = db.execute(select(LoginDevice, _logged_in()).where(LoginDevice.user_id == user.id)
                      .order_by(LoginDevice.last_used_at.desc(), LoginDevice.id.desc())).all()
    code = needs_code(user)
    return LoginsOut(
        email_step=code, email=user.email, known_days=known_days(db), backup_left=backup_left(db, user) if code else 0,
        devices=[LoginDeviceOut(id=d.id, name=d.name, kind=d.kind, ip=d.last_ip, first_at=d.created_at,
                                last_at=d.last_used_at, current=d.id == current, logged_in=on,
                                known_until=d.trusted_until if code else None)
                 for d, on in rows if on or d.id == current or (code and _known(d))])


def remove_device(db: Session, user: User, device_id: int, current: int | None) -> None:
    device = db.get(LoginDevice, device_id)
    if device is None or device.user_id != user.id:
        raise _error(status.HTTP_404_NOT_FOUND, "This device is not in your list any more")
    if device.id == current:
        raise _error(status.HTTP_409_CONFLICT, "This is the device you are using. Use Log out")
    db.execute(delete(LoginDevice).where(LoginDevice.id == device.id))
    db.commit()


def forget_old(db: Session) -> None:
    """Every 15 minutes (scripts/send_reminders.py): devices without a login that are not known any more, and codes
    from yesterday."""
    # one hour, so a login that is being made at this moment is never touched
    db.execute(delete(LoginDevice).where(
        ~_logged_in(), or_(LoginDevice.trusted_until.is_(None), LoginDevice.trusted_until < utcnow()),
        LoginDevice.last_used_at < utcnow() - timedelta(hours=1)))
    db.execute(delete(LoginCode).where(LoginCode.created_at < utcnow() - timedelta(days=1)))
    db.commit()


