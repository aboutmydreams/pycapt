"""Shape masks for motion CAPTCHAs (glyphs and simple geometric shapes)."""

import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

_FONT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "make_captcha",
    "OpenSans-Bold.ttf",
)

# 去掉容易混淆的字符：0/O/Q、1/I/L、2/Z、5/S、8/B、U/V
DEFAULT_CHARSET = "34679ACDEFGHJKMNPRTWXY"

SHAPES = ("circle", "square", "triangle", "diamond", "cross", "star", "ring", "arrow")

_font_cache = {}


def _font(size):
    if size not in _font_cache:
        _font_cache[size] = ImageFont.truetype(_FONT_PATH, size)
    return _font_cache[size]


def _thicken(mask, radius):
    if radius <= 0:
        return mask
    img = Image.fromarray(mask.astype(np.uint8) * 255)
    from PIL import ImageFilter

    img = img.filter(ImageFilter.MaxFilter(2 * radius + 1))
    return np.asarray(img) > 127


def glyph_mask(char, box_w, box_h, rotation=0.0, thicken=1):
    """Render one character as a boolean mask of shape (box_h, box_w).

    The glyph is scaled so that its ink fills roughly 80% of the box height.
    """
    size = int(box_h * 1.1)
    font = _font(size)
    canvas = Image.new("L", (size * 2, size * 2), 0)
    draw = ImageDraw.Draw(canvas)
    draw.text((size // 2, size // 4), char, font=font, fill=255)
    if rotation:
        canvas = canvas.rotate(rotation, resample=Image.BILINEAR)
    bbox = canvas.getbbox()
    if bbox is None:
        return np.zeros((box_h, box_w), dtype=bool)
    ink = canvas.crop(bbox)
    scale = min(box_w * 0.9 / ink.width, box_h * 0.8 / ink.height)
    ink = ink.resize(
        (max(1, int(ink.width * scale)), max(1, int(ink.height * scale))),
        Image.BILINEAR,
    )
    out = Image.new("L", (box_w, box_h), 0)
    out.paste(ink, ((box_w - ink.width) // 2, (box_h - ink.height) // 2))
    return _thicken(np.asarray(out) > 127, thicken)


def shape_mask(name, box_w, box_h, rotation=0.0):
    """Render a named geometric shape as a boolean mask of shape (box_h, box_w)."""
    s = min(box_w, box_h)
    img = Image.new("L", (s, s), 0)
    d = ImageDraw.Draw(img)
    m = s * 0.12
    lo, hi = m, s - m
    c = s / 2
    if name == "circle":
        d.ellipse([lo, lo, hi, hi], fill=255)
    elif name == "square":
        d.rectangle([lo * 1.3, lo * 1.3, hi - lo * 0.3, hi - lo * 0.3], fill=255)
    elif name == "triangle":
        d.polygon([(c, lo), (hi, hi), (lo, hi)], fill=255)
    elif name == "diamond":
        d.polygon([(c, lo), (hi, c), (c, hi), (lo, c)], fill=255)
    elif name == "cross":
        w = s * 0.13
        d.rectangle([c - w, lo, c + w, hi], fill=255)
        d.rectangle([lo, c - w, hi, c + w], fill=255)
    elif name == "star":
        pts = []
        for i in range(10):
            r = (hi - c) if i % 2 == 0 else (hi - c) * 0.45
            a = np.pi / 2 + i * np.pi / 5
            pts.append((c + r * np.cos(a), c - r * np.sin(a)))
        d.polygon(pts, fill=255)
    elif name == "ring":
        d.ellipse([lo, lo, hi, hi], fill=255)
        r = (hi - lo) * 0.25
        d.ellipse([c - r, c - r, c + r, c + r], fill=0)
    elif name == "arrow":
        w = s * 0.12
        d.rectangle([lo, c - w, c + s * 0.05, c + w], fill=255)
        d.polygon([(c, lo), (hi, c), (c, hi)], fill=255)
    else:
        raise ValueError(f"unknown shape {name!r}; choose from {SHAPES}")
    if rotation:
        img = img.rotate(rotation, resample=Image.BILINEAR)
    out = Image.new("L", (box_w, box_h), 0)
    out.paste(img, ((box_w - s) // 2, (box_h - s) // 2))
    return np.asarray(out) > 127
