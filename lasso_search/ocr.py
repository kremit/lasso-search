"""Text and barcode reading through the tesseract and zbarimg programs."""

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

from .platforms import MissingTool

SINGLE_LINE_HEIGHT = 60
LARGE_IMAGE = 1000
DARK_BACKGROUND = 128
MIN_WORD_CONFIDENCE = 60
UPS_TOKEN = re.compile(r"\b1[Z2][A-Z0-9]{16}\b")
TOKEN_LIKE = re.compile(r"\b1\S{15,19}(?=\s|$)")
TOKEN_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
# scale, sharpen, border, alphabet whitelist; order comes from sample measurements
LADDER = [
    (2, False, False, False), (3, False, False, False), (3, True, False, False), (2, True, False, False),
    (3, False, True, False), (3, True, True, False), (2, False, True, False),
    (2, False, False, True), (3, False, True, True), (3, False, False, True), (3, True, True, True),
]


@dataclass(frozen=True)
class Word:
    text: str
    conf: float
    left: int
    top: int
    width: int
    height: int


@dataclass
class OcrResult:
    text: str = ""
    confidence: float = 0.0
    words: list[Word] = field(default_factory=list)
    tracking: list[str] = field(default_factory=list)


def parse_tsv(tsv: str) -> tuple[list[Word], str]:
    """Words above tesseract's structure rows, plus text rebuilt line by line."""
    rows = [row.split("\t") for row in tsv.splitlines()[1:]]
    words: list[Word] = []
    lines: dict[tuple[str, str, str], list[str]] = {}
    for row in rows:
        if len(row) < 12 or float(row[10]) < 0 or not row[11].strip():
            continue
        words.append(Word(row[11], float(row[10]), int(row[6]), int(row[7]), int(row[8]), int(row[9])))
        lines.setdefault((row[2], row[3], row[4]), []).append(row[11])
    return words, "\n".join(" ".join(parts) for parts in lines.values())


def ups_check(number: str) -> bool:
    """UPS 1Z check digit: letters map to digits, even positions count double."""
    body = number[2:]
    total = 0
    for i, char in enumerate(body[:-1]):
        value = int(char) if char.isdigit() else (ord(char) - 63) % 10
        total += value * 2 if i % 2 else value
    return (10 - total % 10) % 10 == int(body[-1]) if body[-1].isdigit() else False


def repair_tracking(text: str) -> tuple[str, list[str]]:
    """Fixes OCR's usual 1Z misread, only when the check digit proves the result."""
    found: list[str] = []

    def fix(match: re.Match) -> str:
        candidate = "1Z" + match[0][2:]
        if not ups_check(candidate):
            return match[0]
        found.append(candidate)
        return candidate

    return UPS_TOKEN.sub(fix, text), found


def _prepare(image: Image.Image, scale: int, sharpen: bool, border: bool) -> Image.Image:
    out = image.convert("L")
    # tesseract expects dark text on a light page, so flip dark themes
    if ImageStat.Stat(out).median[0] < DARK_BACKGROUND:
        out = ImageOps.invert(out)
    out = ImageOps.autocontrast(out, cutoff=1)
    if scale > 1:
        out = out.resize((image.width * scale, image.height * scale), Image.LANCZOS)
    if sharpen:
        out = out.filter(ImageFilter.UnsharpMask(2, 150, 3))
    # tesseract can misread text that touches the edge, which tight selections do
    return ImageOps.expand(out, border=30, fill=255) if border else out


def _tesseract(image: Image.Image, lang: str, psm: int, whitelist: bool = False) -> OcrResult:
    with tempfile.TemporaryDirectory(prefix="lasso-") as tmp:
        path = Path(tmp) / "page.png"
        image.save(path)
        command = ["tesseract", str(path), "stdout", "-l", lang, "--psm", str(psm)]
        if whitelist:
            command += ["-c", f"tessedit_char_whitelist={TOKEN_CHARS}"]
        done = subprocess.run(command + ["tsv"], capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"tesseract failed: {done.stderr.strip()}")
    words, text = parse_tsv(done.stdout)
    text, tracking = repair_tracking(text)
    confidence = round(sum(w.conf for w in words) / len(words), 1) if words else 0.0
    return OcrResult(text, confidence, words, tracking)


def read_text(image: Image.Image, lang: str = "eng") -> OcrResult:
    """Best read of the image: a proven tracking number wins, then mean confidence."""
    if not shutil.which("tesseract"):
        raise MissingTool("tesseract", "install it, for example dnf install tesseract")
    psm = 7 if image.height <= SINGLE_LINE_HEIGHT else 6
    if image.height >= LARGE_IMAGE:
        return _tesseract(_prepare(image, 1, False, True), lang, psm)
    results = [_tesseract(_prepare(image, *step[:3]), lang, psm, step[3]) for step in LADDER[:2]]
    best = max(results, key=_rank)
    if best.tracking or not any(TOKEN_LIKE.search(r.text) for r in results):
        return best
    # looks like a tracking number but unproven, so the check digit can judge more attempts
    for step in LADDER[2:]:
        attempt = _tesseract(_prepare(image, *step[:3]), lang, psm, step[3])
        if attempt.tracking:
            attempt.text = _keep_context(best.text, attempt.tracking[0])
            attempt.confidence = max(attempt.confidence, best.confidence)
            return attempt
    return best


def _rank(result: OcrResult) -> tuple[int, float]:
    """Proven numbers first, then confident text, so a clean but partial read can't win."""
    return (len(result.tracking), sum(len(w.text) * w.conf for w in result.words if w.conf >= MIN_WORD_CONFIDENCE))


def _keep_context(text: str, number: str) -> str:
    """Puts the proven number into the most readable text instead of a noisy retry's."""
    return TOKEN_LIKE.sub(number, text, count=1)


def read_codes(image: Image.Image) -> list[str]:
    """QR and barcode values, or nothing when zbarimg isn't installed."""
    if not shutil.which("zbarimg"):
        return []
    with tempfile.TemporaryDirectory(prefix="lasso-") as tmp:
        path = Path(tmp) / "codes.png"
        image.convert("RGB").save(path)
        done = subprocess.run(["zbarimg", "-q", "--raw", str(path)], capture_output=True, text=True)
    return [line for line in done.stdout.splitlines() if line.strip()]
