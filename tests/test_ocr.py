import shutil
import unittest
from unittest import mock

from PIL import Image, ImageDraw, ImageFont

from lasso_search import ocr
from lasso_search.platforms import MissingTool

TSV = """level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext
1\t1\t0\t0\t0\t0\t0\t0\t400\t120\t-1\t
5\t1\t1\t1\t1\t1\t10\t10\t50\t20\t96.5\tGround
5\t1\t1\t1\t1\t2\t70\t10\t50\t20\t90.5\tRate
5\t1\t1\t1\t2\t1\t10\t40\t50\t20\t80\tTax
5\t1\t2\t1\t1\t1\t10\t80\t50\t20\t70\tTotal
"""


def text_image(value):
    img = Image.new("RGB", (900, 90), "white")
    ImageDraw.Draw(img).text((20, 20), value, fill="black", font=ImageFont.load_default(size=44))
    return img


class ParseTsv(unittest.TestCase):
    def test_groups_lines_and_drops_structure_rows(self):
        words, text = ocr.parse_tsv(TSV)
        self.assertEqual(text, "Ground Rate\nTax\nTotal")
        self.assertEqual(len(words), 4)
        self.assertEqual(words[0].conf, 96.5)


class Tracking(unittest.TestCase):
    def test_valid_number_passes(self):
        self.assertTrue(ocr.ups_check("1Z999AA10123456784"))
        self.assertFalse(ocr.ups_check("1Z999AA10123456785"))

    def test_repairs_12_when_the_check_digit_proves_it(self):
        self.assertEqual(ocr.repair_tracking("No - 12999AA10123456784"), ("No - 1Z999AA10123456784", ["1Z999AA10123456784"]))

    def test_leaves_unprovable_tokens_alone(self):
        self.assertEqual(ocr.repair_tracking("12999AA10123456785"), ("12999AA10123456785", []))

    def test_ordinary_text_is_untouched(self):
        self.assertEqual(ocr.repair_tracking("Total $36.62"), ("Total $36.62", []))


@unittest.skipUnless(shutil.which("tesseract"), "tesseract not installed")
class ReadText(unittest.TestCase):
    def test_reads_a_tracking_number(self):
        result = ocr.read_text(text_image("1Z999AA10123456784"))
        self.assertEqual(result.text, "1Z999AA10123456784")
        self.assertEqual(result.tracking, ["1Z999AA10123456784"])
        self.assertGreater(result.confidence, 50)

    def test_reads_light_text_on_a_dark_theme(self):
        img = Image.new("RGB", (420, 110), (18, 22, 26))
        ImageDraw.Draw(img).text((20, 20), "391 ARTISTS", fill=(235, 235, 235), font=ImageFont.load_default(size=44))
        self.assertEqual(ocr.read_text(img).text, "391 ARTISTS")

    def test_dark_crops_are_inverted(self):
        out = ocr._prepare(Image.new("RGB", (40, 40), (10, 10, 10)), 1, False, False)
        self.assertGreater(out.getpixel((5, 5)), 128)

    def test_blank_image_has_no_text(self):
        self.assertEqual(ocr.read_text(Image.new("RGB", (300, 300), "white")).text, "")


class Ranking(unittest.TestCase):
    def word(self, text, conf):
        return ocr.Word(text, conf, 0, 0, 1, 1)

    def test_a_fuller_read_beats_a_cleaner_partial_one(self):
        partial = ocr.OcrResult("ARTISTS", 96.0, [self.word("ARTISTS", 96)])
        fuller = ocr.OcrResult("391 ARTISTS", 90.0, [self.word("391", 88), self.word("ARTISTS", 92)])
        self.assertGreater(ocr._rank(fuller), ocr._rank(partial))

    def test_low_confidence_noise_adds_nothing(self):
        clean = ocr.OcrResult("ARTISTS", 96.0, [self.word("ARTISTS", 96)])
        noisy = ocr.OcrResult("ARTISTS ~+aday", 70.0, [self.word("ARTISTS", 96), self.word("~+aday", 30)])
        self.assertEqual(ocr._rank(noisy), ocr._rank(clean))


class Ladder(unittest.TestCase):
    def scripted(self, *texts):
        replies = [ocr.OcrResult(t, 80.0, [], ocr.repair_tracking(t)[1]) for t in texts]
        return mock.patch.object(ocr, "_tesseract", side_effect=replies)

    def read(self):
        with mock.patch.object(ocr.shutil, "which", return_value="/usr/bin/tesseract"):
            return ocr.read_text(Image.new("RGB", (200, 40), "white"))

    def test_ordinary_text_stops_after_two_passes(self):
        with self.scripted("Ground Residential", "Ground Residential") as run:
            self.assertEqual(self.read().text, "Ground Residential")
        self.assertEqual(run.call_count, 2)

    def test_unproven_token_retries_until_proven(self):
        with self.scripted("No 12%99AA10123456784", "No 12%99AA10123456784", "12999AA10123456784") as run:
            result = self.read()
        self.assertEqual(run.call_count, 3)
        self.assertEqual(result.tracking, ["1Z999AA10123456784"])
        self.assertEqual(result.text, "No 1Z999AA10123456784")

    def test_never_proven_returns_the_best_read(self):
        texts = ["No 12%99AA10123456785"] * len(ocr.LADDER)
        with self.scripted(*texts) as run:
            result = self.read()
        self.assertEqual(run.call_count, len(ocr.LADDER))
        self.assertEqual(result.tracking, [])


class MissingTools(unittest.TestCase):
    def test_no_tesseract(self):
        with mock.patch.object(ocr.shutil, "which", return_value=None):
            with self.assertRaises(MissingTool) as caught:
                ocr.read_text(Image.new("RGB", (10, 10)))
        self.assertIn("dnf install tesseract", caught.exception.hint)

    def test_no_zbar_means_no_codes(self):
        with mock.patch.object(ocr.shutil, "which", return_value=None):
            self.assertEqual(ocr.read_codes(Image.new("RGB", (10, 10))), [])


if __name__ == "__main__":
    unittest.main()
