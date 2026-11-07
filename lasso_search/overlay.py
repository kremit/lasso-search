"""The selection window: draw around something on a frozen screen or an image."""

import sys
from dataclasses import dataclass, field

from PIL import Image

from .selection import Kind, Selection, to_image_coords

MIN_SELECTION = 8
HINT = "Draw around it  ·  Ctrl: rectangle  ·  Ctrl+Shift: ellipse  ·  Esc: cancel"
LINE = "#ff4fa3"


@dataclass
class OverlayState:
    """Drawing logic, free of any window so it can be tested directly."""

    kind: Kind = "freehand"
    points: list[tuple[int, int]] = field(default_factory=list)

    def press(self, x: int, y: int, ctrl: bool = False, shift: bool = False) -> None:
        self.kind = "ellipse" if ctrl and shift else "rect" if ctrl else "freehand"
        self.points = [(x, y)]

    def drag(self, x: int, y: int) -> None:
        if not self.points:
            return
        if self.kind == "freehand":
            self.points.append((x, y))
        else:
            self.points[1:] = [(x, y)]

    def cancel(self) -> None:
        self.points = []

    def release(self) -> Selection | None:
        if len(self.points) < 2:
            return None
        sel = Selection(list(self.points), self.kind)
        left, top, right, bottom = sel.bbox
        if right - left < MIN_SELECTION or bottom - top < MIN_SELECTION:
            return None
        return sel


def select_region(image: Image.Image, geometry: tuple[int, int, int, int] | None, windowed: bool = False) -> Selection | None:
    """Shows image and returns the selection in image coordinates, or None if cancelled."""
    import tkinter as tk

    from PIL import ImageTk

    root = tk.Tk()
    root.title("lasso")
    if windowed:
        limit = (int(root.winfo_screenwidth() * 0.9), int(root.winfo_screenheight() * 0.9))
        ratio = min(limit[0] / image.width, limit[1] / image.height, 1)
        view = (max(round(image.width * ratio), 1), max(round(image.height * ratio), 1))
    else:
        x, y, width, height = geometry or (0, 0, image.width, image.height)
        view = (width, height)
        root.overrideredirect(True)
        root.geometry(f"{width}x{height}+{x}+{y}")
        root.attributes("-topmost", True)
    shown = image.convert("RGB") if view == image.size else image.convert("RGB").resize(view, Image.LANCZOS)
    photo = ImageTk.PhotoImage(shown)
    canvas = tk.Canvas(root, width=view[0], height=view[1], highlightthickness=0, cursor="crosshair")
    canvas.pack()
    canvas.create_image(0, 0, anchor="nw", image=photo)
    canvas.create_text(view[0] // 2 + 1, 25, text=HINT, fill="black", font=("sans", 12))
    canvas.create_text(view[0] // 2, 24, text=HINT, fill="white", font=("sans", 12))
    state = OverlayState()
    picked: list[Selection | None] = [None]
    mark = canvas.create_line(0, 0, 0, 0, fill=LINE, width=3, state="hidden")

    def redraw() -> None:
        if len(state.points) < 2:
            canvas.itemconfigure(mark, state="hidden")
            return
        if state.kind == "freehand":
            flat = [v for p in state.points for v in p]
        elif state.kind == "rect":
            (x0, y0), (x1, y1) = state.points
            flat = [x0, y0, x1, y0, x1, y1, x0, y1, x0, y0]
        else:
            flat = _ellipse_line(*state.points[0], *state.points[1])
        canvas.coords(mark, *flat)
        canvas.itemconfigure(mark, state="normal")

    def on_press(e) -> None:
        state.press(e.x, e.y, ctrl=bool(e.state & 0x4), shift=bool(e.state & 0x1))

    def on_drag(e) -> None:
        state.drag(e.x, e.y)
        redraw()

    def on_release(e) -> None:
        sel = state.release()
        if sel is None:
            # a stray click shouldn't end the session, so draw again
            state.cancel()
            redraw()
            return
        picked[0] = to_image_coords(sel, view, image.size)
        root.destroy()

    def on_cancel(_e=None) -> None:
        picked[0] = None
        root.destroy()

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    canvas.bind("<Button-3>", on_cancel)
    root.bind("<Escape>", on_cancel)
    root.protocol("WM_DELETE_WINDOW", on_cancel)

    def take_focus() -> None:
        root.focus_force()
        if not windowed:
            # override-redirect windows get no keyboard focus from the window manager
            try:
                root.grab_set_global()
            except tk.TclError:
                pass

    root.after(60, take_focus)
    root.mainloop()
    return picked[0]


def _ellipse_line(x0: int, y0: int, x1: int, y1: int, steps: int = 72) -> list[float]:
    from math import cos, pi, sin

    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rx, ry = abs(x1 - x0) / 2, abs(y1 - y0) / 2
    return [v for i in range(steps + 1) for v in (cx + rx * cos(2 * pi * i / steps), cy + ry * sin(2 * pi * i / steps))]


if __name__ == "__main__":
    # smoke test entry: prints the bbox selected on one monitor
    from .capture import capture_screen, list_monitors

    index = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    mon = list_monitors()[index]
    result = select_region(capture_screen(index), (mon.x, mon.y, mon.width, mon.height))
    print(result.bbox if result else "cancelled", flush=True)
