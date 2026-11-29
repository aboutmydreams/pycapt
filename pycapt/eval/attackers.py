"""Attackers used to measure how hard a challenge is for machines.

Every attacker implements ``solve(challenge) -> str``. They range from
"what a screenshot-based agent sees" up to a white-box adaptive attacker that
knows the generator's algorithm, layout, font and charset (Kerckhoffs).
"""

import base64
import io
import itertools
import json
import urllib.request
from typing import Callable, List, Optional, Sequence

import numpy as np
from PIL import Image, ImageFilter

from ..motion.glyphs import SHAPES, glyph_mask, shape_mask


# --------------------------------------------------------------- recognizers
def box_blur(arr: np.ndarray, r: int) -> np.ndarray:
    """Mean filter with a (2r+1)^2 window (edge-padded), pure numpy."""
    if r <= 0:
        return arr.astype(np.float32)
    k = 2 * r + 1
    a = np.pad(arr.astype(np.float64), r, mode="edge")
    c = a.cumsum(0).cumsum(1)
    c = np.pad(c, ((1, 0), (1, 0)))
    out = c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]
    return (out / (k * k)).astype(np.float32)


def clean_mask(mask: np.ndarray, r: int = 1) -> np.ndarray:
    """Morphological opening: removes speckles smaller than the structuring element."""
    img = Image.fromarray(mask.astype(np.uint8) * 255)
    img = img.filter(ImageFilter.MinFilter(2 * r + 1)).filter(ImageFilter.MaxFilter(2 * r + 1))
    return np.asarray(img) > 127


def otsu_threshold(arr: np.ndarray, bins: int = 128) -> float:
    """Otsu's threshold for a real-valued map (numpy only)."""
    hist, edges = np.histogram(arr, bins=bins)
    p = hist.astype(float) / max(1, hist.sum())
    centers = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(p)
    w1 = 1 - w0
    m0 = np.cumsum(p * centers)
    mt = m0[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mt * w0 - m0) ** 2 / (w0 * w1)
    between[~np.isfinite(between)] = 0
    return float(centers[int(np.argmax(between))])


def _norm_crop(mask: np.ndarray, size: int = 24) -> Optional[np.ndarray]:
    ys, xs = np.nonzero(mask)
    if len(ys) < 4:
        return None
    # robust bounding box: ignore the outer 1.5% of foreground pixels (speckles)
    y0, y1 = np.percentile(ys, [1.5, 98.5]).astype(int)
    x0, x1 = np.percentile(xs, [1.5, 98.5]).astype(int)
    crop = mask[y0 : y1 + 1, x0 : x1 + 1]
    m = max(1, max(crop.shape) // 10)  # margin keeps solid shapes non-constant
    crop = np.pad(crop, m)
    img = Image.fromarray(crop.astype(np.uint8) * 255).resize((size, size), Image.BILINEAR)
    v = np.asarray(img, dtype=float) / 255.0
    v -= v.mean()
    n = np.linalg.norm(v)
    return v / n if n > 0 else None


class TemplateRecognizer:
    """White-box recognizer: matches a foreground mask against rendered templates.

    It knows the slot layout and the font. Returns ``(answer, mean_score)``.
    """

    def __init__(self, charset: str, generator=None, rotations=(-12, -6, 0, 6, 12)):
        from ..motion import MotionCaptcha

        self.charset = charset
        self.gen = generator or MotionCaptcha()
        self.rotations = rotations
        self._cache = {}

    def _templates(self, w, h, thicken):
        key = (w, h, thicken)
        if key not in self._cache:
            t = {}
            for c in self.charset:
                t[c] = [
                    v
                    for r in self.rotations
                    if (v := _norm_crop(glyph_mask(c, w, h, rotation=r, thicken=thicken))) is not None
                ]
            self._cache[key] = t
        return self._cache[key]

    def read_text(self, fg: np.ndarray, length: int, params):
        out, scores = [], []
        for x0, y0, w, h in self.gen.slot_boxes(length, params):
            pad = h // 8  # glyphs are jittered vertically by up to h/14
            region = fg[max(0, y0 - pad) : y0 + h + pad, x0 : x0 + w]
            v = _norm_crop(region)
            if v is None:
                out.append("?")
                scores.append(0.0)
                continue
            best, best_s = "?", -1.0
            for c, temps in self._templates(w, h, params.thicken).items():
                s = max(float((v * t).sum()) for t in temps)
                if s > best_s:
                    best, best_s = c, s
            out.append(best)
            scores.append(best_s)
        return "".join(out), float(np.mean(scores))

    def read_shape(self, fg: np.ndarray, choices: Sequence[str]):
        v = _norm_crop(fg)
        if v is None:
            return choices[0], 0.0
        best, best_s = choices[0], -1.0
        for c in choices:
            t = _norm_crop(shape_mask(c, 64, 64))
            s = float((v * t).sum())
            if s > best_s:
                best, best_s = c, s
        return best, best_s


def _read(recognizer, fg, challenge):
    if challenge.kind == "shape":
        return recognizer.read_shape(fg, challenge.choices or list(SHAPES))
    return recognizer.read_text(fg, len(challenge.answer), challenge.params)


def _ink(challenge) -> np.ndarray:
    f = challenge.frames_array().astype(np.float32)
    p = challenge.params
    return np.abs(f - p.background) / max(1, abs(p.foreground - p.background))


def _binarize(img: np.ndarray) -> np.ndarray:
    return img > img.mean() + 0.5 * img.std()


# ------------------------------------------------------------------ attackers
class Attacker:
    name = "attacker"

    def solve(self, challenge) -> str:  # pragma: no cover - interface
        raise NotImplementedError


class SingleFrameAttacker(Attacker):
    """Sees one frame only (what a screenshot-based agent sees), white-box reader."""

    name = "single-frame"

    def __init__(self, recognizer_factory=TemplateRecognizer, frame: int = 0):
        self.factory = recognizer_factory
        self.frame = frame

    def solve(self, challenge):
        rec = self.factory(challenge.meta.get("charset", ""))
        fg = _ink(challenge)[self.frame]
        fg = np.asarray(Image.fromarray((fg * 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(2)))
        return _read(rec, _binarize(fg.astype(float)), challenge)[0]


class TemporalStatsAttacker(Attacker):
    """Averages (or takes the std of) all frames, then reads the result."""

    name = "temporal-mean"

    def __init__(self, stat: str = "mean", recognizer_factory=TemplateRecognizer):
        self.stat = stat
        self.factory = recognizer_factory
        self.name = f"temporal-{stat}"

    def solve(self, challenge):
        ink = _ink(challenge)
        img = ink.mean(0) if self.stat == "mean" else ink.std(0)
        rec = self.factory(challenge.meta.get("charset", ""))
        cands = [_read(rec, _binarize(img), challenge), _read(rec, _binarize(-img), challenge)]
        return max(cands, key=lambda r: r[1])[0]


def motion_segmentation(
    ink: np.ndarray,
    max_speed: int = 4,
    smooth: int = 7,
    blur: float = 1.0,
    lag: int = 1,
    mode: str = "pair",
):
    """Motion-energy segmentation of a random-dot kinematogram.

    For every integer velocity v within ``max_speed`` it measures, per pixel,
    how often a dot at x in frame t is also present at x+v*lag in frame t+lag. The
    dominant velocity is taken as background motion; the returned map is, per
    pixel, the best motion energy among clearly different velocities minus the
    energy around the dominant one (positive = probably figure).

    ``mode="pair"`` compares against one estimated figure velocity (unbiased);
    ``mode="max"`` compares against the best of all other velocities (more
    sensitive at lag 1, but biased upwards as the search range grows);
    ``mode="single"`` assumes only one coherent motion is present.
    """
    T = ink.shape[0]
    blurred = np.stack(
        [
            np.asarray(
                Image.fromarray((f * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur)),
                dtype=np.float32,
            )
            / 255.0
            for f in ink
        ]
    )
    # compare frame t with t+lag: coherent displacement grows with lag while
    # per-frame jitter does not accumulate
    a, b = blurred[:-lag], blurred[lag:]
    R = max_speed * lag
    energies = {}
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            shifted = np.roll(b, shift=(-dy, -dx), axis=(1, 2))
            energies[(dx, dy)] = (a * shifted).mean(0)
    # dominant (usually background) velocity
    v1 = max(energies, key=lambda v: energies[v].mean())
    local = {v: box_blur(e, smooth // 2) for v, e in energies.items()}

    def cheb(v):
        return max(abs(v[0] - v1[0]), abs(v[1] - v1[1]))

    near = np.max([m for v, m in local.items() if cheb(v) <= 1], axis=0)
    far_vs = [v for v in local if cheb(v) >= 2]
    # second (figure) velocity: the one that beats the background motion over
    # the largest area. Comparing against one velocity, not the max over all of
    # them, avoids the max-of-noise bias that grows with the search range.
    if mode == "single":
        # only one coherent motion exists (e.g. figure over refreshed noise):
        # figure = where the dominant-velocity energy exceeds the typical energy
        baseline = np.median(np.stack([local[v] for v in far_vs]), axis=0)
        return near - baseline, (v1, None), T
    v2 = max(far_vs, key=lambda v: float(np.maximum(local[v] - near, 0).mean()))
    if mode == "max":
        return np.max([local[v] for v in far_vs], axis=0) - near, (v1, v2), T
    fig = np.max(
        [local[(v2[0] + i, v2[1] + j)] for i in (-1, 0, 1) for j in (-1, 0, 1) if (v2[0] + i, v2[1] + j) in local],
        axis=0,
    )
    return fig - near, (v1, v2), T


def windowed_segmentation(ink: np.ndarray, window: int, **kw):
    """Motion segmentation computed on short, half-overlapping temporal windows
    and averaged (each window normalised). Handles motion whose direction
    changes over time, which breaks a single global velocity estimate."""
    T = ink.shape[0]
    lag = kw.get("lag", 1)
    span = window + lag
    if span >= T:
        return motion_segmentation(ink, **kw)[0]
    step = max(1, window // 2)
    acc = None
    for start in range(0, T - span + 1, step):
        d = motion_segmentation(ink[start : start + span], **kw)[0]
        d = d / (d.std() + 1e-9)
        acc = d if acc is None else acc + d
    return acc


class MotionCompensationAttacker(Attacker):
    """Adaptive white-box attacker: motion-energy segmentation + template reader.

    It tries several pre-blur levels (to absorb positional jitter) and both
    figure/background polarities, and keeps the best template match. This is
    the attack a human-easy motion CAPTCHA must be stress-tested against.
    """

    name = "motion-energy"

    def __init__(
        self,
        max_speed: int = 4,
        blurs=(1.0, 2.0),
        lags=(1,),
        modes=("max", "pair"),
        windows=(None,),
        thresholds=("zero",),
        recognizer_factory=TemplateRecognizer,
        name: Optional[str] = None,
    ):
        self.thresholds = tuple(thresholds)
        self.max_speed = max_speed
        self.windows = tuple(windows)
        if name:
            self.name = name
        self.modes = tuple(modes)
        self.blurs = tuple(blurs)
        self.lags = tuple(lags)
        self.factory = recognizer_factory

    def segment(self, challenge, blur: float = 1.0, lag: int = 1):
        diff, _, _ = motion_segmentation(_ink(challenge), self.max_speed, blur=blur, lag=lag)
        return diff

    def solve(self, challenge):
        rec = self.factory(challenge.meta.get("charset", ""))
        ink = _ink(challenge)
        cands = []
        for blur, lag, mode, win in itertools.product(self.blurs, self.lags, self.modes, self.windows):
            kw = dict(max_speed=self.max_speed, blur=blur, lag=lag, mode=mode)
            if win:
                diff = windowed_segmentation(ink, win, **kw)
            else:
                diff = motion_segmentation(ink, **kw)[0]
            for th in self.thresholds:
                t = 0.0 if th == "zero" else otsu_threshold(diff)
                cands.append(_read(rec, clean_mask(diff > t), challenge))
                cands.append(_read(rec, clean_mask(diff < t), challenge))
        return max(cands, key=lambda r: r[1])[0]


class OCRAttacker(Attacker):
    """Wraps a generic OCR callable ``ocr(png_bytes) -> str`` applied to one frame
    or to the temporal mean. Use :func:`ddddocr_attacker` for ddddocr."""

    def __init__(self, ocr: Callable[[bytes], str], source: str = "frame", name: str = "ocr"):
        self.ocr = ocr
        self.source = source
        self.name = f"{name}-{source}"

    def solve(self, challenge):
        if self.source == "frame":
            img = challenge.frames[0]
        else:
            img = Image.fromarray(challenge.frames_array().mean(0).astype(np.uint8))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return str(self.ocr(buf.getvalue()))


def ddddocr_attacker(source: str = "frame") -> OCRAttacker:
    """OCR attacker backed by ddddocr (``pip install ddddocr``)."""
    import ddddocr  # noqa: WPS433 (optional dependency)

    ocr = ddddocr.DdddOcr(show_ad=False)
    return OCRAttacker(ocr.classification, source=source, name="ddddocr")


class VLMAttacker(Attacker):
    """Queries any OpenAI-compatible chat endpoint (OpenAI, vLLM, Ollama, ...).

    ``mode="frame"`` sends one frame (screenshot agent); ``mode="frames"`` sends
    ``n_images`` evenly spaced frames, the most a typical image-only VLM gets.
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: Optional[str] = None,
        mode: str = "frames",
        n_images: int = 6,
        timeout: float = 120.0,
        transport: Optional[Callable[[str, dict, dict], dict]] = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.mode = mode
        self.n_images = n_images
        self.timeout = timeout
        self.transport = transport or self._post
        self.name = f"vlm-{model}-{mode}"

    def _post(self, url, headers, body):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=self.timeout) as r:  # noqa: S310
            return json.loads(r.read())

    @staticmethod
    def _data_url(img: Image.Image) -> str:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    def build_prompt(self, challenge) -> str:
        if challenge.kind == "shape":
            opts = ", ".join(challenge.choices or [])
            return (
                "These images are consecutive frames of an animation. A shape is visible only "
                f"through the motion of the dots. Which shape is it? Options: {opts}. "
                "Reply with the option only."
            )
        return (
            "These images are consecutive frames of an animated CAPTCHA. Characters are visible "
            f"only through the coherent motion of dots. Read the {len(challenge.answer)} "
            "characters (uppercase letters and digits). Reply with the characters only."
        )

    def solve(self, challenge):
        frames = challenge.frames
        if self.mode == "frame":
            picks = [frames[0]]
        else:
            idx = np.linspace(0, len(frames) - 1, min(self.n_images, len(frames))).astype(int)
            picks = [frames[i] for i in idx]
        content: List[dict] = [{"type": "text", "text": self.build_prompt(challenge)}]
        content += [{"type": "image_url", "image_url": {"url": self._data_url(f)}} for f in picks]
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = {"model": self.model, "messages": [{"role": "user", "content": content}], "temperature": 0}
        resp = self.transport(self.base_url + "/chat/completions", headers, body)
        return str(resp["choices"][0]["message"]["content"]).strip()


class RandomGuessAttacker(Attacker):
    """Chance baseline."""

    name = "random-guess"

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)

    def solve(self, challenge):
        if challenge.kind == "shape":
            return str(self.rng.choice(challenge.choices))
        cs = list(challenge.meta.get("charset", "ABCDEFGHJKMNPRTWXY34679"))
        return "".join(self.rng.choice(cs, size=len(challenge.answer)))
