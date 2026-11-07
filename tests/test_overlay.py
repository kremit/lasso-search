import unittest

from lasso_search.overlay import MIN_SELECTION, OverlayState


class State(unittest.TestCase):
    def test_freehand_collects_points(self):
        s = OverlayState()
        s.press(0, 0)
        s.drag(50, 0)
        s.drag(50, 50)
        sel = s.release()
        self.assertEqual(sel.kind, "freehand")
        self.assertEqual(sel.points, [(0, 0), (50, 0), (50, 50)])

    def test_ctrl_is_rect(self):
        s = OverlayState()
        s.press(10, 10, ctrl=True)
        s.drag(20, 20)
        s.drag(60, 40)
        sel = s.release()
        self.assertEqual((sel.kind, sel.points), ("rect", [(10, 10), (60, 40)]))

    def test_ctrl_shift_is_ellipse(self):
        s = OverlayState()
        s.press(10, 10, ctrl=True, shift=True)
        s.drag(60, 40)
        self.assertEqual(s.release().kind, "ellipse")

    def test_tiny_selection_is_none(self):
        s = OverlayState()
        s.press(10, 10, ctrl=True)
        s.drag(10 + MIN_SELECTION - 1, 100)
        self.assertIsNone(s.release())

    def test_click_without_drag_is_none(self):
        s = OverlayState()
        s.press(10, 10)
        self.assertIsNone(s.release())

    def test_release_without_press_is_none(self):
        self.assertIsNone(OverlayState().release())

    def test_cancel_drops_the_drag(self):
        s = OverlayState()
        s.press(0, 0)
        s.drag(50, 50)
        s.cancel()
        self.assertIsNone(s.release())


if __name__ == "__main__":
    unittest.main()
