import contextlib
import io
import json
import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from lasso_search import cli, ocr
from lasso_search.platforms import MissingTool
from lasso_search.selection import Selection

RECT = Selection([(2, 2), (40, 30)], "rect")
FIELDS = {"action", "source", "image", "selection", "text", "tracking", "confidence", "codes", "copied", "host_url", "lens_url", "expires_at", "error"}


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.image = root / "receipt.png"
        Image.new("RGB", (64, 48), "white").save(self.image)
        self.cache = root / "cache"
        env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(root)})
        env.start()
        self.addCleanup(env.stop)
        self.cache = root / "lasso-search"

    def run_cli(self, *argv, sel=RECT, text="Total $5", tracking=(), codes=()):
        out = io.StringIO()
        result = ocr.OcrResult(text, 88.0, [], list(tracking))
        with mock.patch.object(cli, "select_region", return_value=sel) as self.overlay, \
                mock.patch.object(cli, "read_text", return_value=result), \
                mock.patch.object(cli, "read_codes", return_value=list(codes)), \
                mock.patch.object(cli, "copy_text", return_value=True) as self.copy, \
                contextlib.redirect_stdout(out):
            code = cli.main(list(argv))
        return code, json.loads(out.getvalue())

    def test_scan_a_file(self):
        code, data = self.run_cli("scan", str(self.image))
        self.assertEqual(code, 0)
        self.assertEqual(set(data), FIELDS)
        self.assertEqual((data["action"], data["source"], data["text"], data["copied"]), ("scan", str(self.image), "Total $5", True))
        self.assertTrue(self.overlay.call_args.kwargs["windowed"])
        self.assertEqual(stat.S_IMODE(Path(data["image"]).stat().st_mode), 0o600)
        self.copy.assert_called_once_with("Total $5")

    def test_cancel_writes_nothing(self):
        code, data = self.run_cli("scan", str(self.image), sel=None)
        self.assertEqual(code, 2)
        self.assertIsNone(data["image"])
        self.assertEqual(list(self.cache.glob("crop-*")), [])

    def test_no_text_keeps_the_crop(self):
        code, data = self.run_cli("scan", str(self.image), text="")
        self.assertEqual(code, 3)
        self.assertTrue(Path(data["image"]).exists())
        self.copy.assert_not_called()

    def test_codes_alone_are_a_result(self):
        code, data = self.run_cli("scan", str(self.image), text="", codes=["https://example.com"])
        self.assertEqual(code, 0)
        self.copy.assert_called_once_with("https://example.com")

    def test_a_single_line_tracking_number_copies_just_the_number(self):
        self.run_cli("scan", str(self.image), text="Tracking - 1Z999AA10123456784", tracking=["1Z999AA10123456784"])
        self.copy.assert_called_once_with("1Z999AA10123456784")

    def test_multi_line_text_copies_all_of_it(self):
        text = "Tax $0\nTracking - 1Z999AA10123456784"
        self.run_cli("scan", str(self.image), text=text, tracking=["1Z999AA10123456784"])
        self.copy.assert_called_once_with(text)

    def test_no_copy(self):
        code, data = self.run_cli("scan", str(self.image), "--no-copy")
        self.assertEqual((code, data["copied"]), (0, False))
        self.copy.assert_not_called()

    def test_missing_tool(self):
        out = io.StringIO()
        with mock.patch.object(cli, "select_region", return_value=RECT), mock.patch.object(cli, "read_text", side_effect=MissingTool("tesseract", "dnf install tesseract")), contextlib.redirect_stdout(out):
            code = cli.main(["scan", str(self.image)])
        self.assertEqual(code, 4)
        self.assertIn("dnf install tesseract", json.loads(out.getvalue())["error"])

    def test_unreadable_file(self):
        code, data = self.run_cli("scan", "/no/such/file.png")
        self.assertEqual(code, 5)
        self.assertIn("no/such", data["error"])

    def test_usage(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["bogus"]), 64)
            self.assertEqual(cli.main(["scan", str(self.image), "--monitor", "1"]), 64)

    def test_old_crops_are_purged(self):
        self.run_cli("scan", str(self.image))
        old = self.cache / "crop-old.png"
        old.write_bytes(b"x")
        stamp = time.time() - 25 * 3600
        os.utime(old, (stamp, stamp))
        self.run_cli("scan", str(self.image))
        self.assertFalse(old.exists())

    def test_exif_rotation_is_applied(self):
        path = Path(self.tmp.name) / "phone.jpg"
        exif = Image.Exif()
        exif[0x0112] = 6
        Image.new("RGB", (64, 48), "white").save(path, exif=exif)
        image, source, geometry = cli.load_input(str(path), None)
        self.assertEqual((image.size, source, geometry), ((48, 64), str(path), None))


if __name__ == "__main__":
    unittest.main()
