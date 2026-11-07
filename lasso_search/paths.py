"""Where crops and cached links live."""

import os
import time
from pathlib import Path

CROP_MAX_AGE = 24 * 3600


def cache_dir() -> Path:
    root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    path = root / "lasso-search"
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def purge_old_crops() -> None:
    limit = time.time() - CROP_MAX_AGE
    for path in cache_dir().glob("crop-*"):
        try:
            if path.stat().st_mtime < limit:
                path.unlink()
        except OSError:
            pass
