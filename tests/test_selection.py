import unittest

from PIL import Image

from lasso_search.selection import Selection, crop, flatten, to_image_coords


def gradient(size=100):
    img = Image.new("RGB", (size, size))
    for x in range(size):
        for y in range(size):
            img.putpixel((x, y), (x, y, 0))
    return img


class Crop(unittest.TestCase):
    def test_rect(self):
        out = crop(gradient(), Selection([(10, 20), (40, 60)], "rect"))
        self.assertEqual(out.size, (30, 40))
        self.assertEqual(out.getpixel((0, 0))[:2], (10, 20))

    def test_freehand_masks_outside(self):
        out = crop(gradient(), Selection([(10, 10), (90, 10), (50, 90)], "freehand"))
        self.assertEqual(out.getpixel((0, 79))[3], 0)
        self.assertEqual(out.getpixel((40, 30))[3], 255)

    def test_ellipse_masks_corners(self):
        out = crop(gradient(), Selection([(10, 10), (90, 90)], "ellipse"))
        self.assertEqual(out.getpixel((0, 0))[3], 0)
        self.assertEqual(out.getpixel((40, 40))[3], 255)

    def test_clamps_to_image(self):
        out = crop(gradient(), Selection([(80, 80), (150, 140)], "rect"))
        self.assertEqual(out.size, (20, 20))

    def test_second_monitor_uses_image_coords(self):
        # an image from monitor 1 starts at 0,0 even though the monitor sits at x=1920
        out = crop(gradient(), Selection([(5, 5), (15, 15)], "rect"))
        self.assertEqual(out.getpixel((0, 0))[:2], (5, 5))

    def test_flatten_fills_with_the_crop_background(self):
        dark = Image.new("RGB", (100, 100), (20, 30, 40))
        out = flatten(crop(dark, Selection([(10, 10), (90, 10), (50, 90)], "freehand")))
        self.assertEqual(out.mode, "RGB")
        self.assertEqual(out.getpixel((0, 79)), (20, 30, 40))

    def test_flatten_of_a_fully_masked_crop_is_white(self):
        empty = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
        self.assertEqual(flatten(empty).getpixel((5, 5)), (255, 255, 255))


class Scale(unittest.TestCase):
    def test_doubles_at_scale_two(self):
        sel = to_image_coords(Selection([(10, 20), (30, 40)], "rect"), (1920, 1200), (3840, 2400))
        self.assertEqual(sel.points, [(20, 40), (60, 80)])
        self.assertEqual(sel.kind, "rect")

    def test_bbox(self):
        self.assertEqual(Selection([(5, 9), (1, 2), (3, 4)], "freehand").bbox, (1, 2, 5, 9))


if __name__ == "__main__":
    unittest.main()
