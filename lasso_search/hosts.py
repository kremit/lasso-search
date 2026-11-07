"""Public image hosts, used only when the user asks for an upload."""

import hashlib
import json
import os
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol

from .paths import cache_dir

MAX_BYTES = 20 * 1024 * 1024
EXPIRY_MARGIN = timedelta(hours=1)


class UploadError(Exception):
    pass


@dataclass(frozen=True)
class Hosted:
    url: str
    key: str
    expires_at: str


class ImageHost(Protocol):
    def upload(self, path: Path) -> Hosted: ...


class ImagePaste:
    """imagepaste.org. It has no published API: this is the call its own page makes.

    Anonymous links last a fixed 7 days. Tested expiry parameters are ignored.
    """

    ENDPOINT = "https://imagepaste.org/api/upload"

    def upload(self, path: Path) -> Hosted:
        data = path.read_bytes()
        if len(data) > MAX_BYTES:
            raise UploadError("image is over the host's 20 MB limit")
        request = urllib.request.Request(
            self.ENDPOINT, data=data, method="POST",
            headers={"Content-Type": "image/png", "User-Agent": "lasso-search/2.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = json.loads(response.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise UploadError("imagepaste.org daily upload limit reached") from e
            raise UploadError(f"imagepaste.org upload failed ({e.code})") from e
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            raise UploadError(f"imagepaste.org upload failed: {e}") from e
        if not body.get("imageUrl"):
            raise UploadError("imagepaste.org returned no image URL")
        return Hosted(body["imageUrl"], body.get("key", ""), body.get("expiresAt", ""))


def _still_valid(expires_at: str) -> bool:
    try:
        when = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    return when - EXPIRY_MARGIN > datetime.now(timezone.utc)


def upload_cached(host: ImageHost, path: Path) -> Hosted:
    """Uploads once per image: identical bytes reuse a link that hasn't expired."""
    store = cache_dir() / "uploads.json"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        entries = json.loads(store.read_text())
    except (OSError, ValueError):
        entries = {}
    entries = {k: v for k, v in entries.items() if _still_valid(v.get("expires_at", ""))}
    if digest in entries:
        return Hosted(**entries[digest])
    hosted = host.upload(path)
    entries[digest] = asdict(hosted)
    fd = os.open(store, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(entries, f)
    return hosted
