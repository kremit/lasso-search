"""The lasso command: pick the input, circle something, then read or search it."""

import argparse
import json
import os
import sys
import tempfile
import time
import webbrowser
from pathlib import Path

from PIL import Image, ImageOps

from . import __version__, hosts
from .capture import capture_screen, list_monitors
from .clipboard import copy_image, copy_text
from .lens import LENS_HOME, lens_url, write_post_page
from .ocr import read_codes, read_text
from .overlay import select_region
from .paths import cache_dir, purge_old_crops
from .platforms import MissingTool
from .selection import crop, flatten

EXIT_OK, EXIT_CANCELLED, EXIT_NO_TEXT, EXIT_MISSING_TOOL, EXIT_ERROR, EXIT_USAGE = 0, 2, 3, 4, 5, 64


class UsageError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def build_parser() -> Parser:
    parser = Parser(prog="lasso", description="Circle part of the screen or an image, then read it or search it.")
    parser.add_argument("--version", action="version", version=__version__)
    actions = parser.add_subparsers(dest="action", required=True, parser_class=Parser)
    scan = actions.add_parser("scan", help="read the text and codes in the selection")
    search = actions.add_parser("search", help="look up the selection with Google Lens")
    for action in (scan, search):
        action.add_argument("image", nargs="?", help="image file; the screen is captured when omitted")
        action.add_argument("--monitor", type=int, help="capture one monitor, counted from 0")
    scan.add_argument("--lang", default="eng", help="tesseract language")
    scan.add_argument("--no-copy", action="store_true", help="leave the clipboard alone")
    route = search.add_mutually_exclusive_group()
    route.add_argument("--upload", action="store_true", help="go through a public image host and get a shareable link")
    route.add_argument("--no-send", action="store_true", help="copy the selection and open Lens, then paste it yourself")
    return parser


def load_input(path: str | None, monitor: int | None):
    """The first step of every action: an image file, or a screen capture and its geometry."""
    if path:
        with Image.open(path) as opened:
            return ImageOps.exif_transpose(opened).convert("RGB"), path, None
    image = capture_screen(monitor)
    mons = list_monitors()
    chosen = [mons[monitor]] if monitor is not None else mons
    left = min(m.x for m in chosen)
    top = min(m.y for m in chosen)
    right = max(m.x + m.width for m in chosen)
    bottom = max(m.y + m.height for m in chosen)
    return image, "screen", (left, top, right - left, bottom - top)


def save_private(image: Image.Image, prefix: str) -> Path:
    fd, name = tempfile.mkstemp(prefix=f"{prefix}-{time.strftime('%Y%m%d-%H%M%S')}-", suffix=".png", dir=cache_dir())
    os.close(fd)
    image.save(name, "PNG")
    return Path(name)


def clipboard_text(text: str, tracking: list[str], codes: list[str]) -> str:
    """A circled tracking line copies just the number; anything longer copies as read."""
    if len(tracking) == 1 and "\n" not in text:
        return tracking[0]
    return text or "\n".join(codes)


def do_scan(args, cropped: Image.Image, result: dict) -> int:
    flat = flatten(cropped)
    read = read_text(flat, args.lang)
    codes = read_codes(flat)
    result.update(text=read.text, tracking=read.tracking, confidence=read.confidence, codes=codes)
    value = clipboard_text(read.text, read.tracking, codes)
    if not value:
        return EXIT_NO_TEXT
    if not args.no_copy:
        result["copied"] = copy_text(value)
    return EXIT_OK


def do_search(args, cropped: Image.Image, result: dict) -> int:
    flat_path = save_private(flatten(cropped), "crop-flat")
    if args.upload:
        try:
            hosted = hosts.upload_cached(hosts.ImagePaste(), flat_path)
        except hosts.UploadError as e:
            result["error"] = f"{e}; sent the image straight to Lens instead"
        else:
            result.update(host_url=hosted.url, expires_at=hosted.expires_at, lens_url=lens_url(hosted.url))
            webbrowser.open(result["lens_url"])
            return EXIT_OK
    result["copied"] = copy_image(flat_path)
    if args.no_send:
        result["lens_url"] = LENS_HOME
        if result["copied"]:
            print("lasso: selection copied, press Ctrl+V in Lens to search it", file=sys.stderr)
        else:
            print(f"lasso: couldn't copy the selection, upload {flat_path} in Lens instead", file=sys.stderr)
    else:
        result["lens_url"] = write_post_page(flat_path).as_uri()
    webbrowser.open(result["lens_url"])
    return EXIT_OK


def run(args, result: dict) -> int:
    purge_old_crops()
    image, source, geometry = load_input(args.image, args.monitor)
    result["source"] = source
    selection = select_region(image, geometry, windowed=args.image is not None)
    if selection is None:
        return EXIT_CANCELLED
    result["selection"] = {"kind": selection.kind, "bbox": list(selection.bbox)}
    cropped = crop(image, selection)
    result["image"] = str(save_private(cropped, "crop"))
    return do_scan(args, cropped, result) if args.action == "scan" else do_search(args, cropped, result)


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.image and args.monitor is not None:
            raise UsageError("--monitor applies to screen capture, not an image file")
    except UsageError as e:
        print(f"lasso: {e}", file=sys.stderr)
        return EXIT_USAGE
    result = {
        "action": args.action, "source": None, "image": None, "selection": None, "text": "", "tracking": [],
        "confidence": 0.0, "codes": [], "copied": False, "host_url": None, "lens_url": None, "expires_at": None, "error": None,
    }
    try:
        code = run(args, result)
    except MissingTool as e:
        result["error"] = str(e)
        code = EXIT_MISSING_TOOL
    except Exception as e:
        result["error"] = str(e)
        code = EXIT_ERROR
    print(json.dumps(result, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
