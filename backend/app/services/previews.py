"""The small picture of a document in a message: the first page of a PDF. It is made once, at the first look, and kept
beside the file. An empty picture means: this PDF can't be drawn, don't try again. Who may see it: who may open the file."""
import io
import logging
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from fastapi import HTTPException, status
from PIL import Image

from app.core.config import BACKEND_DIR
from app.models import StoredFile

log = logging.getLogger(__name__)
SECONDS = 8  # a normal page needs less than one
_one_at_a_time = threading.Lock()  # when a whole class opens the chat, the picture is still made once


def picture_of(path: Path) -> Path:
    return path.with_name(path.name + ".preview.jpg")


def _make(path: Path, picture: Path) -> None:
    draft = picture.with_name(f"{picture.name}.{uuid.uuid4().hex}")
    try:
        subprocess.run([sys.executable, "-m", "app.services.pdf_page", str(path), str(draft)], cwd=BACKEND_DIR,
                       check=True, timeout=SECONDS, stdin=subprocess.DEVNULL, capture_output=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        log.info("No preview for %s: %s", path.name, type(e).__name__)
        draft.write_bytes(b"")
    draft.replace(picture)


def first_page(f: StoredFile, path: Path) -> tuple[bytes, int]:
    """The picture (JPEG) and how many pages the document has."""
    nothing = HTTPException(status.HTTP_404_NOT_FOUND, "There is no preview of this file")
    if f.mime_type != "application/pdf":
        raise nothing
    picture = picture_of(path)
    if not picture.is_file():
        if not _one_at_a_time.acquire(timeout=SECONDS):
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The preview is not ready yet")  # the next look tries again
        try:
            if not picture.is_file():
                _make(path, picture)
        finally:
            _one_at_a_time.release()
    data = picture.read_bytes()
    if not data:
        raise nothing
    return data, int(Image.open(io.BytesIO(data)).info["comment"])
