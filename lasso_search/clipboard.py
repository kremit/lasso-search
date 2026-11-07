"""Clipboard access through each desktop's own tool."""

import shutil
import subprocess
from pathlib import Path

from .platforms import detect_platform


def _feed(command: list[str], data: bytes) -> bool:
    # output stays closed: xclip keeps running to serve the selection and would hold a pipe open
    try:
        done = subprocess.run(command, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def copy_text(text: str) -> bool:
    platform = detect_platform()
    data = text.encode()
    if platform == "x11" and shutil.which("xclip"):
        return _feed(["xclip", "-selection", "clipboard"], data)
    if platform == "wayland" and shutil.which("wl-copy"):
        return _feed(["wl-copy"], data)
    if platform == "darwin":
        return _feed(["pbcopy"], data)
    if platform == "windows":
        return _feed(["clip.exe"], text.encode("utf-16"))
    return False


def copy_image(path: Path) -> bool:
    """PNG to the clipboard; Mac and Windows arrive with their backends."""
    platform = detect_platform()
    data = path.read_bytes()
    if platform == "x11" and shutil.which("xclip"):
        return _feed(["xclip", "-selection", "clipboard", "-t", "image/png"], data)
    if platform == "wayland" and shutil.which("wl-copy"):
        return _feed(["wl-copy", "-t", "image/png"], data)
    return False
