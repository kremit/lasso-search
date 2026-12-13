import base64
import contextlib
import email.message
import io
import json
import os
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, unquote, urlsplit

from PIL import Image

from lasso_search import cli, hosts, lens
from lasso_search.paths import purge_old_crops
from lasso_search.selection import Selection

RECT = Selection([(2, 2), (40, 30)], "rect")


def soon(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def reply(expires=None):
    body = {"id": "abc", "key": "abc.png", "url": "https://imagepaste.org/v/abc.png", "imageUrl": "https://imagepaste.org/i/abc.png", "permanent": False, "expiresAt": expires or soon(168)}
    resp = mock.MagicMock()
    resp.read.return_value = json.dumps(body).encode()
    resp.__enter__.return_value = resp
    return resp


class Temp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        self.png = self.root / "a.png"
        Image.new("RGB", (64, 48), "white").save(self.png)


class ImagePaste(Temp):
    def test_sends_raw_bytes_and_reads_the_direct_url(self):
        with mock.patch.object(hosts.urllib.request, "urlopen", return_value=reply()) as call:
            hosted = hosts.ImagePaste().upload(self.png)
        req = call.call_args.args[0]
        self.assertEqual(req.full_url, "https://imagepaste.org/api/upload")
        self.assertEqual(req.get_header("Content-type"), "image/png")
        self.assertEqual(req.data, self.png.read_bytes())
        self.assertEqual(hosted.url, "https://imagepaste.org/i/abc.png")

    def test_limit_reached(self):
        err = urllib.error.HTTPError("u", 429, "limit", email.message.Message(), io.BytesIO(b'{"limit":20}'))
        with mock.patch.object(hosts.urllib.request, "urlopen", side_effect=err):
            with self.assertRaisesRegex(hosts.UploadError, "limit"):
                hosts.ImagePaste().upload(self.png)

    def test_refuses_oversize_files(self):
        with mock.patch.object(hosts, "MAX_BYTES", 10):
            with self.assertRaisesRegex(hosts.UploadError, "20 MB"):
                hosts.ImagePaste().upload(self.png)


class Cache(Temp):
    def test_identical_bytes_reuse_the_url(self):
        with mock.patch.object(hosts.urllib.request, "urlopen", return_value=reply()) as call:
            first = hosts.upload_cached(hosts.ImagePaste(), self.png)
            second = hosts.upload_cached(hosts.ImagePaste(), self.png)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(first, second)

    def test_expired_entries_upload_again(self):
        with mock.patch.object(hosts.urllib.request, "urlopen", return_value=reply(soon(0.5))) as call:
            hosts.upload_cached(hosts.ImagePaste(), self.png)
            hosts.upload_cached(hosts.ImagePaste(), self.png)
        self.assertEqual(call.call_count, 2)


class LensUrl(unittest.TestCase):
    def test_builds_the_upload_link(self):
        parts = urlsplit(lens.lens_url("https://imagepaste.org/i/abc.png"))
        query = parse_qs(parts.query)
        self.assertEqual(parts.netloc + parts.path, "lens.google.com/uploadbyurl")
        self.assertEqual(query["url"], ["https://imagepaste.org/i/abc.png"])
        self.assertEqual((query["ep"], query["re"], query["s"], query["hl"], query["gl"]), (["subb"], ["df"], ["4"], ["en"], ["US"]))


class PostPage(Temp):
    def test_page_carries_the_image_to_the_lens_form(self):
        page = lens.write_post_page(self.png)
        html = page.read_text()
        self.assertIn('action="https://lens.google.com/v3/upload"', html)
        self.assertIn('name="encoded_image"', html)
        self.assertIn(base64.b64encode(self.png.read_bytes()).decode(), html)

    def test_page_is_private_and_purged_with_the_crops(self):
        page = lens.write_post_page(self.png)
        self.assertEqual(page.stat().st_mode & 0o777, 0o600)
        os.utime(page, (0, 0))
        purge_old_crops()
        self.assertFalse(page.exists())


class Search(Temp):
    def run_cli(self, *argv, upload=None):
        out = io.StringIO()
        patches = [
            mock.patch.object(cli, "select_region", return_value=RECT),
            mock.patch.object(cli, "copy_image", return_value=True),
            mock.patch.object(cli.webbrowser, "open"),
        ]
        self.selected, self.copy, self.browser = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)
        with mock.patch.object(hosts.urllib.request, "urlopen", **(upload or {"return_value": reply()})) as self.http, contextlib.redirect_stdout(out):
            code = cli.main(list(argv))
        return code, json.loads(out.getvalue())

    def assert_opened_post_page(self, data):
        self.browser.assert_called_once_with(data["lens_url"])
        parts = urlsplit(data["lens_url"])
        self.assertEqual(parts.scheme, "file")
        self.assertIn("encoded_image", Path(unquote(parts.path)).read_text())

    def test_search_posts_to_lens_without_a_public_host(self):
        code, data = self.run_cli("search", str(self.png))
        self.assertEqual(code, 0)
        self.http.assert_not_called()
        self.copy.assert_called_once()
        self.assert_opened_post_page(data)
        self.assertIsNone(data["host_url"])

    def test_no_send_stops_at_the_paste_step(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code, data = self.run_cli("search", str(self.png), "--no-send")
        self.assertEqual(code, 0)
        self.http.assert_not_called()
        self.copy.assert_called_once()
        self.browser.assert_called_once_with("https://lens.google.com/")
        self.assertEqual(list(self.root.glob("lasso-search/*.html")), [])
        self.assertIn("Ctrl+V", err.getvalue())

    def test_no_send_and_upload_conflict(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["search", str(self.png), "--no-send", "--upload"]), cli.EXIT_USAGE)

    def test_upload_opens_lens_on_the_hosted_image(self):
        code, data = self.run_cli("search", str(self.png), "--upload")
        self.assertEqual(code, 0)
        self.assertEqual(data["host_url"], "https://imagepaste.org/i/abc.png")
        self.browser.assert_called_once_with(data["lens_url"])
        self.assertIn("uploadbyurl", data["lens_url"])
        self.assertTrue(data["expires_at"])

    def test_failed_upload_falls_back_to_posting_the_image(self):
        err = urllib.error.HTTPError("u", 429, "limit", email.message.Message(), io.BytesIO(b"{}"))
        code, data = self.run_cli("search", str(self.png), "--upload", upload={"side_effect": err})
        self.assertEqual(code, 0)
        self.assertIn("limit", data["error"])
        self.assert_opened_post_page(data)
        self.copy.assert_called_once()


if __name__ == "__main__":
    unittest.main()
