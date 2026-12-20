"""Sending push notifications through Firebase Cloud Messaging (FCM, HTTP v1).

The server signs in to Firebase with the service-account key file (settings.firebase_key_file).
Without that file the NoSender is used: nothing is sent and nothing breaks.
Tests replace the sender with set_sender(FakeSender()).
"""
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import httpx

from app.core.config import get_settings

log = logging.getLogger("push")

OK, GONE, FAILED, OFF = "ok", "gone", "failed", "off"  # GONE: the app was removed / token expired


@dataclass
class Push:
    title: str
    body: str
    data: dict[str, str] = field(default_factory=dict)  # tells the app which screen to open
    group: str | None = None  # notifications with the same group replace each other (one per chat)


class Sender(Protocol):
    enabled: bool

    def send(self, token: str, push: Push) -> str: ...


class NoSender:
    enabled = False

    def send(self, token: str, push: Push) -> str:
        return OFF


class FirebaseSender:
    enabled = True
    SCOPE = "https://www.googleapis.com/auth/firebase.messaging"

    def __init__(self, key_file: Path):
        from google.oauth2 import service_account
        self._creds = service_account.Credentials.from_service_account_file(str(key_file), scopes=[self.SCOPE])
        self._url = f"https://fcm.googleapis.com/v1/projects/{self._creds.project_id}/messages:send"
        self._lock = threading.Lock()
        self._http = httpx.Client(timeout=10)

    def _access_token(self) -> str:
        with self._lock:  # one refresh at a time; the token lasts about an hour
            if not self._creds.valid:
                from google.auth.transport.requests import Request
                self._creds.refresh(Request())
            return self._creds.token

    def send(self, token: str, push: Push) -> str:
        notification = {"sound": "default"}
        if push.group:
            notification["tag"] = push.group
        message = {
            "token": token,
            "notification": {"title": push.title, "body": push.body},
            "data": push.data,
            "android": {"priority": "high", "notification": notification},
        }
        try:
            r = self._http.post(self._url, json={"message": message},
                                headers={"Authorization": f"Bearer {self._access_token()}"})
        except Exception as e:  # network down, Google unreachable...: try again next time
            log.warning("push failed: %s", e)
            return FAILED
        if r.status_code == 200:
            return OK
        if r.status_code == 404 or (r.status_code == 400 and "registration token" in r.text.lower()):
            return GONE
        log.warning("push failed: %s %s", r.status_code, r.text[:300])
        return FAILED


_sender: Sender | None = None


def get_sender() -> Sender:
    global _sender
    if _sender is None:
        key = get_settings().firebase_key_file
        if key.is_file():
            try:
                _sender = FirebaseSender(key)
            except Exception as e:
                log.error("Firebase key file %s can't be used (%s); notifications are off", key.name, e)
                _sender = NoSender()
        else:
            _sender = NoSender()
    return _sender


def set_sender(sender: Sender | None) -> None:
    """Tests: use a fake sender (None = choose again from the settings)."""
    global _sender
    _sender = sender
