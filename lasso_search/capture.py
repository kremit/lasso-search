"""Screen capture: Pillow where it works, the desktop's own tool on Wayland."""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageGrab

from .platforms import MissingTool, Monitor, detect_platform

XRANDR_LINE = re.compile(r"\s*\d+:\s+\S+\s+(\d+)/\d+x(\d+)/\d+\+(\d+)\+(\d+)")


def list_monitors() -> list[Monitor]:
    """Monitors in xrandr order on X11; one whole-screen monitor elsewhere for now."""
    if detect_platform() == "x11" and shutil.which("xrandr"):
        out = subprocess.run(["xrandr", "--listmonitors"], capture_output=True, text=True).stdout
        found = [XRANDR_LINE.match(line) for line in out.splitlines()]
        mons = [Monitor(int(m[3]), int(m[4]), int(m[1]), int(m[2])) for m in found if m]
        if mons:
            return mons
    width, height = _grab_all().size
    return [Monitor(0, 0, width, height)]


def capture_screen(monitor: int | None = None) -> Image.Image:
    """Grabs one monitor, or every monitor when monitor is None."""
    if monitor is None:
        return _grab_all()
    mons = list_monitors()
    if not 0 <= monitor < len(mons):
        raise ValueError(f"no monitor {monitor}; {len(mons)} found")
    box = mons[monitor].bbox
    if detect_platform() == "wayland":
        return _grab_wayland().crop(box)
    return ImageGrab.grab(bbox=box, all_screens=True)


def _grab_all() -> Image.Image:
    if detect_platform() == "wayland":
        return _grab_wayland()
    return ImageGrab.grab(all_screens=True).convert("RGB")


def _wayland_command(path: str) -> list[str]:
    if shutil.which("grim"):
        return ["grim", path]
    if shutil.which("spectacle"):
        return ["spectacle", "-b", "-n", "-o", path]
    if shutil.which("gdbus"):
        return [
            "gdbus", "call", "--session", "--dest", "org.gnome.Shell.Screenshot",
            "--object-path", "/org/gnome/Shell/Screenshot",
            "--method", "org.gnome.Shell.Screenshot.Screenshot", "false", "false", path,
        ]
    raise MissingTool("grim", "install grim, spectacle or use GNOME Shell")


def _grab_wayland() -> Image.Image:
    with tempfile.TemporaryDirectory(prefix="lasso-") as tmp:
        path = str(Path(tmp) / "screen.png")
        result = subprocess.run(_wayland_command(path), capture_output=True)
        if result.returncode != 0 or not Path(path).exists():
            raise RuntimeError(f"screenshot failed: {result.stderr.decode(errors='replace').strip()}")
        return Image.open(path).convert("RGB")
