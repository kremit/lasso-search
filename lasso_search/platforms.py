"""Platform detection and shared types for the capture and clipboard backends."""

import os
import sys
from dataclasses import dataclass
from typing import Literal

Platform = Literal["x11", "wayland", "darwin", "windows"]


@dataclass(frozen=True)
class Monitor:
    x: int
    y: int
    width: int
    height: int

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        return (self.x, self.y, self.x + self.width, self.y + self.height)


class MissingTool(Exception):
    """A required external program isn't installed."""

    def __init__(self, tool: str, hint: str):
        super().__init__(f"{tool} not found: {hint}")
        self.tool = tool
        self.hint = hint


def detect_platform() -> Platform:
    if sys.platform == "darwin":
        return "darwin"
    if sys.platform in ("win32", "cygwin"):
        return "windows"
    if os.environ.get("XDG_SESSION_TYPE") == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    return "x11"
