"""The screen at the door and the scan (Stage 17). The numbers are the rules of the college paper.

1. HR makes a screen and gets a link. The link works once: the tablet that opens it gets a key of its own, and nobody
   can use the link again. So a copied link shows no code somewhere else.
2. The tablet asks for the code every 2 seconds. A code is made from the secret of the server and the time, so nobody
   can make one, and an old one is refused.
3. An employee scans it with the app. The server checks four things: the code is fresh, the phone is on the network of
   the screen, the person is logged in, and this phone has not scanned for somebody else today.

Another phone than usual counts, but HR sees it. The network address is only compared, never saved with a scan. No GPS.
"""
import hmac
import ipaddress
import secrets
import time as clock_time
from datetime import datetime, timedelta
from hashlib import sha256

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import utcnow
from app.core.security import hash_token
from app.models import CollegeInfo, LoginDevice, QrScreen, Setting, StaffPhone, StaffScan, User
from app.schemas.staff_times import DoorCodeOut, DoorKeyOut, UsualPhone, ScanOut, ScreenOut, ScreensOut, ScreenUpdate
from app.services import class_control, staff_times

EVERY = 2  # seconds: then there is a new code
WORKS = 3  # so many codes later an old one is still taken, because phones and networks are slow
AGAIN = timedelta(minutes=2)  # two scans within this time are one
SILENT = timedelta(minutes=2)  # the screen has not asked for so long
NETWORKS = "college_networks"
_SIGN = "MITC"


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def seconds() -> float:
    return clock_time.time()  # tests replace this


def ip_of(request: Request) -> str | None:
    return request.client.host[:45] if request.client else None  # tests replace this


# ---------- the network ----------
def _address(ip: str | None):
    try:
        a = ipaddress.ip_address((ip or "").split("%")[0])
    except ValueError:
        return None
    return getattr(a, "ipv4_mapped", None) or a


def same_network(phone: str | None, screen: str | None, more: list[str] = ()) -> bool:
    """On the internet, all devices of one network have the same address (with IPv6: the same first half). When the
    server itself stands in the college, it sees the inner addresses, and those never come from outside."""
    a, b = _address(phone), _address(screen)
    if a is None:
        return False
    if any(a in ipaddress.ip_network(n) for n in more):
        return True
    if b is None or a.version != b.version:
        return False
    if a == b or (a.is_private and b.is_private):
        return True
    return a.version == 6 and a in ipaddress.ip_network(f"{b}/64", strict=False)


def networks(db: Session) -> list[str]:
    row = db.get(Setting, NETWORKS)
    return [x for x in row.setting_value.split(",") if x] if row else []


def save_networks(db: Session, wanted: list[str]) -> None:
    out = []
    for text in wanted:
        try:
            n = ipaddress.ip_network(text, strict=False)
        except ValueError:
            raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{text} is not a network address, for example 202.51.74.10") from None
        if n.prefixlen < (24 if n.version == 4 else 48):
            raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{text} is too large. Then people outside the college could scan too")
        out.append(str(n.network_address) if n.num_addresses == 1 else str(n))
    row = db.get(Setting, NETWORKS)
    if row is None:
        db.add(row := Setting(setting_key=NETWORKS, description="More networks from which employees can scan"))
    row.setting_value = ",".join(dict.fromkeys(out))
    db.commit()


# ---------- the screens ----------
def _now() -> datetime:
    return class_control.now()


def _state(s: QrScreen) -> str:
    if not s.is_active:
        return "off"
    if s.key_hash is None:
        return "link"
    return "on" if s.last_seen_at is not None and utcnow() - s.last_seen_at < SILENT else "silent"


def screen_out(s: QrScreen) -> ScreenOut:
    return ScreenOut(id=s.id, name=s.name, is_active=s.is_active, state=_state(s), opened_at=s.opened_at, last_seen_at=s.last_seen_at, network=s.last_ip)


def screens(db: Session, may_change: bool) -> ScreensOut:
    return ScreensOut(screens=[screen_out(s) for s in db.scalars(select(QrScreen).order_by(QrScreen.is_active.desc(), QrScreen.name))],
                      networks=networks(db), may_change=may_change)


def _save(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _error(status.HTTP_409_CONFLICT, "There is a screen with this name already") from None


def get_screen(db: Session, screen_id: int) -> QrScreen:
    s = db.get(QrScreen, screen_id)
    if s is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Screen not found")
    return s


def new_link(db: Session, s: QrScreen) -> str:
    """The tablet that showed the code until now stops."""
    link = secrets.token_urlsafe(32)
    s.link_hash, s.key_hash, s.opened_at, s.last_seen_at, s.last_ip = hash_token(link), None, None, None, None
    _save(db)
    db.refresh(s)
    return link


def add_screen(db: Session, name: str) -> tuple[QrScreen, str]:
    s = QrScreen(name=name, is_active=True)
    db.add(s)
    return s, new_link(db, s)


def change_screen(db: Session, s: QrScreen, body: ScreenUpdate) -> QrScreen:
    if body.name is not None:
        s.name = body.name
    if body.is_active is not None:
        s.is_active = body.is_active
    _save(db)
    db.refresh(s)
    return s


# ---------- the tablet ----------
def open_link(db: Session, link: str, ip: str | None) -> DoorKeyOut:
    s = db.scalar(select(QrScreen).where(QrScreen.link_hash == hash_token(link)).with_for_update())
    if s is None:
        raise _error(status.HTTP_404_NOT_FOUND, "This link was used already, or there is a newer one. HR can make a new link")
    key = secrets.token_urlsafe(48)
    s.link_hash, s.key_hash, s.opened_at, s.last_seen_at, s.last_ip = None, hash_token(key), utcnow(), utcnow(), ip
    db.commit()
    return DoorKeyOut(key=key, name=s.name)


def _sign(s: QrScreen, number: int) -> str:
    """The key of the tablet is a part of it, so the codes of an old tablet stop too."""
    text = f"door|{s.id}|{s.key_hash}|{number}"
    return hmac.new(get_settings().jwt_secret.encode(), text.encode(), sha256).hexdigest()[:24]


def code_for(db: Session, key: str | None, ip: str | None) -> DoorCodeOut:
    s = db.scalar(select(QrScreen).where(QrScreen.key_hash == hash_token(key))) if key else None
    if s is None:
        raise _error(status.HTTP_401_UNAUTHORIZED, "This screen has no key any more. HR can make a new link")
    if not s.is_active:
        raise _error(status.HTTP_403_FORBIDDEN, "HR has switched this screen off")
    if s.last_ip != ip or s.last_seen_at is None or utcnow() - s.last_seen_at > timedelta(seconds=30):  # not a save every 2 seconds
        s.last_ip, s.last_seen_at = ip, utcnow()
        db.commit()
    moment, college = seconds(), db.get(CollegeInfo, 1)
    number = int(moment // EVERY)
    return DoorCodeOut(name=s.name, college=college.name if college else "", code=f"{_SIGN}:{s.id}:{number}:{_sign(s, number)}",
                       now=_now(), next_in=max(50, round(((number + 1) * EVERY - moment) * 1000)))


def _screen_of(db: Session, code: str) -> QrScreen:
    parts = code.split(":")
    if len(parts) != 4 or parts[0] != _SIGN or not (parts[1].isascii() and parts[1].isdigit() and parts[2].isascii() and parts[2].isdigit()):
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "This is not the QR code of the college")
    if len(parts[1]) > 15 or len(parts[2]) > 15:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "This is not the QR code of the college")
    s, number = db.get(QrScreen, int(parts[1])), int(parts[2])
    if s is None or not s.is_active or s.key_hash is None or not hmac.compare_digest(parts[3].encode(), _sign(s, number).encode()):
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "This code is not valid. Scan the code on the screen at the door")
    if not 0 <= int(seconds() // EVERY) - number <= WORKS:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "This code is too old. Scan the code that is on the screen now")
    return s


# ---------- the scan ----------
def scan(db: Session, user: User, code: str, ip: str | None) -> ScanOut:
    if why := staff_times.why_not_scan(user):
        raise _error(status.HTTP_403_FORBIDDEN, why)
    device = db.get(LoginDevice, db.info["device_id"])
    if device.kind != "app":
        raise _error(status.HTTP_403_FORBIDDEN, "Scan with the app on your phone")
    s = _screen_of(db, code)
    if not same_network(ip, s.last_ip, networks(db)):
        raise _error(status.HTTP_403_FORBIDDEN, "You are not on the network of the college. Connect to the college Wi-Fi and scan again")
    now, phone = _now(), device.key_hash
    staff_times.lock(db, user.id)
    midnight = datetime.combine(now.date(), datetime.min.time())
    if db.scalar(select(StaffScan.id).where(StaffScan.phone_hash == phone, StaffScan.at >= midnight, StaffScan.user_id != user.id).limit(1)):
        raise _error(status.HTTP_409_CONFLICT, "This phone has scanned for somebody else today. Use your own phone, or go to HR")
    day = staff_times.work_day(db, user, now)
    row = staff_times.day_row(db, user, day)
    last = db.scalar(select(func.max(StaffScan.at)).where(StaffScan.user_id == user.id, StaffScan.day == day))
    if last is not None and now - last < AGAIN:
        db.commit()
        kind = "again"
    else:
        usual = db.get(StaffPhone, user.id)
        if usual is None:
            db.add(StaffPhone(user_id=user.id, phone_hash=phone, name=device.name, since=now.date()))
        db.add(StaffScan(user_id=user.id, day=day, at=now, screen_id=s.id, phone_hash=phone, phone_name=device.name,
                         other_phone=usual is not None and usual.phone_hash != phone))
        if row.arrived_at is None or now <= row.arrived_at:  # HR can have typed a time before the first scan
            row.arrived_at, row.absent, kind = now, False, "arrived"
        else:
            row.left_at, kind = max(now, row.left_at or now), "left"
        db.commit()
    out = staff_times.one_day(db, user, day)
    return ScanOut(kind=kind, at=now, day=day, arrived=out.arrived, late=out.late, other_phone=out.other_phone)


# ---------- the usual phone ----------
def phone_of(db: Session, user_id: int) -> UsualPhone | None:
    p = db.get(StaffPhone, user_id)
    return UsualPhone(name=p.name, since=p.since) if p else None


def forget_phone(db: Session, actor: User, u: User) -> None:
    """For a new phone: the next scan is remembered again. Not the own phone, or nobody would notice another one."""
    if why := staff_times.Rights(db, actor).why_not(u):
        raise _error(status.HTTP_403_FORBIDDEN, why)
    if p := db.get(StaffPhone, u.id):
        from app.services.change_log import note

        db.delete(p)
        note(db, "times", f"The usual phone of {u.full_name} ({u.login_id}) was forgotten, the next scan is remembered")
        db.commit()
