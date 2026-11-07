import os
import subprocess
import unittest
from unittest import mock

from lasso_search import capture, platforms
from lasso_search.platforms import MissingTool, Monitor

XRANDR = """Monitors: 2
 0: +*DP-0 1920/518x1200/324+0+0  DP-0
 1: +DP-2 1920/518x1200/324+1920+0  DP-2
"""


class DetectPlatform(unittest.TestCase):
    def detect(self, system, **env):
        with mock.patch.object(platforms.sys, "platform", system), mock.patch.dict(os.environ, env, clear=True):
            return platforms.detect_platform()

    def test_each_platform(self):
        self.assertEqual(self.detect("linux", XDG_SESSION_TYPE="x11"), "x11")
        self.assertEqual(self.detect("linux", XDG_SESSION_TYPE="wayland"), "wayland")
        self.assertEqual(self.detect("linux", WAYLAND_DISPLAY="wayland-0"), "wayland")
        self.assertEqual(self.detect("linux", DISPLAY=":0"), "x11")
        self.assertEqual(self.detect("darwin"), "darwin")
        self.assertEqual(self.detect("win32"), "windows")


class Monitors(unittest.TestCase):
    def test_parses_xrandr(self):
        done = subprocess.CompletedProcess([], 0, stdout=XRANDR)
        with mock.patch.object(capture, "detect_platform", return_value="x11"), mock.patch.object(capture.subprocess, "run", return_value=done):
            mons = capture.list_monitors()
        self.assertEqual(mons, [Monitor(0, 0, 1920, 1200), Monitor(1920, 0, 1920, 1200)])


class Capture(unittest.TestCase):
    def test_second_monitor_bbox(self):
        mons = [Monitor(0, 0, 1920, 1200), Monitor(1920, 0, 1920, 1200)]
        with mock.patch.object(capture, "detect_platform", return_value="x11"), mock.patch.object(capture, "list_monitors", return_value=mons), mock.patch.object(capture.ImageGrab, "grab") as grab:
            capture.capture_screen(1)
        grab.assert_called_once_with(bbox=(1920, 0, 3840, 1200), all_screens=True)

    def test_bad_monitor(self):
        with mock.patch.object(capture, "list_monitors", return_value=[Monitor(0, 0, 10, 10)]):
            with self.assertRaises(ValueError):
                capture.capture_screen(3)

    def test_wayland_without_a_tool(self):
        with mock.patch.object(capture, "detect_platform", return_value="wayland"), mock.patch.object(capture.shutil, "which", return_value=None):
            with self.assertRaises(MissingTool):
                capture.capture_screen()


if __name__ == "__main__":
    unittest.main()
