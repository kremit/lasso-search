"""What the user circled, and turning it into a crop."""

from dataclasses import dataclass, replace
from typing import Literal

from PIL import Image, ImageDraw, ImageFilter, ImageStat

Kind = Literal["freehand", "rect", "ellipse"]


@dataclass(frozen=True)
class Selection:
    points: list[tuple[int, int]]
    kind: Kind

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        return (min(xs), min(ys), max(xs), max(ys))


def to_image_coords(sel: Selection, view: tuple[int, int], image: tuple[int, int]) -> Selection:
    """Maps overlay coordinates to image pixels, which differ on scaled displays."""
    sx = image[0] / view[0]
    sy = image[1] / view[1]
    return replace(sel, points=[(round(x * sx), round(y * sy)) for x, y in sel.points])


def crop(image: Image.Image, sel: Selection) -> Image.Image:
    """RGBA crop of the selection's box, with pixels outside the shape transparent."""
    left, top, right, bottom = sel.bbox
    box = (max(left, 0), max(top, 0), min(right, image.width), min(bottom, image.height))
    out = image.convert("RGBA").crop(box)
    if sel.kind == "rect":
        return out
    mask = Image.new("L", out.size, 0)
    draw = ImageDraw.Draw(mask)
    points = [(x - box[0], y - box[1]) for x, y in sel.points]
    if sel.kind == "ellipse":
        draw.ellipse((0, 0, out.width - 1, out.height - 1), fill=255)
    else:
        draw.polygon(points, fill=255)
    # soften then threshold so a shaky hand-drawn edge doesn't leave jagged steps
    mask = mask.filter(ImageFilter.GaussianBlur(3)).point(lambda v: 255 if v > 80 else 0)
    out.putalpha(mask)
    return out


def flatten(image: Image.Image) -> Image.Image:
    """RGB with masked areas filled in the crop's own background color.

    A fixed white fill would add a false edge around a selection on a dark theme.
    """
    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    rgb = rgba.convert("RGB")
    fill = (255, 255, 255)
    if alpha.getbbox():
        fill = tuple(ImageStat.Stat(rgb, mask=alpha).median)
    base = Image.new("RGB", rgba.size, fill)
    base.paste(rgba, mask=alpha)
    return base
