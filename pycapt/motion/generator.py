"""Motion-defined-form CAPTCHAs (random-dot kinematograms).

Every frame is a field of uniformly scattered random dots. The answer (text or
a shape) only appears through *coherent motion across frames*: dots inside the
figure drift with one velocity, dots outside with another.

Single-frame invisibility
-------------------------
Each frame is built from two independent dot layers of equal density: the
figure layer is shown only inside the mask and the background layer only
outside it. Both layers are uniform, so their composite is also uniform, and
any single frame (or a screenshot of one) carries no statistical information
about the mask. Dots have a limited lifetime and are respawned at random
positions, which also defeats long-range tracking of individual dots.

What this does NOT protect against
----------------------------------
Humans see the figure through motion, so a dedicated optical-flow attacker can
in principle see it too (see ``pycapt.eval.MotionCompensationAttacker``). The
design target is to defeat generic screenshot-based agents and OCR, and to
raise the cost of adaptive attackers. Use it as one layer of a defence, and
measure it with ``pycapt.eval`` before deploying.
"""

import io
import json
import os
import secrets
from dataclasses import asdict, dataclass, field
from typing import List, Optional, Sequence

import numpy as np
from PIL import Image

from .glyphs import DEFAULT_CHARSET, SHAPES, glyph_mask, shape_mask


TEXTURES = ("dots", "noise")


@dataclass
class MotionParams:
    """Tunable difficulty parameters. Defaults aim for easy human reading."""

    width: int = 200
    height: int = 80
    n_frames: int = 24
    fps: int = 12
    dot_size: int = 2  # dot side length in pixels
    density: float = 0.12  # fraction of the canvas covered by dots
    figure_speed: float = 2.0  # px / frame
    background_speed: float = 2.0  # px / frame; >0 means camouflage motion
    min_angle_gap: float = 90.0  # min angle between figure and background motion (deg)
    coherence: float = 0.9  # fraction of figure dots that move coherently
    lifetime: int = 6  # frames before a dot is respawned elsewhere
    jitter: float = 0.3  # per-frame positional noise (px, std)
    max_rotation: float = 12.0  # per glyph, degrees
    thicken: int = 2  # glyph stroke dilation radius (px)
    foreground: int = 0  # dot luminance
    background: int = 255  # canvas luminance
    # --- design-space extensions (used by the research experiments) ---
    texture: str = "dots"  # "dots": random-dot kinematogram; "noise": dense binary noise
    noise_density: float = 0.5  # texture="noise": fraction of dark pixels
    speckle: int = 1  # texture="noise": noise grain size in pixels
    shared_noise: bool = True  # texture="noise": figure and background share one pattern
    bg_lifetime: int = 0  # background dot lifetime; 0 = same as ``lifetime``
    direction_drift: float = 0.0  # deg/frame; rotates both motion directions over time
    figure_angle: float = -1.0  # fixed figure direction in degrees; <0 = random

    def __post_init__(self):
        if self.texture not in TEXTURES:
            raise ValueError(f"texture must be one of {TEXTURES}, got {self.texture!r}")

    def replace(self, **kw):
        d = asdict(self)
        d.update(kw)
        return MotionParams(**d)


@dataclass
class MotionChallenge:
    """A generated challenge. Never send ``answer`` or ``mask`` to the client."""

    frames: List[Image.Image]
    answer: str
    kind: str
    params: MotionParams
    choices: Optional[List[str]] = None
    mask: Optional[np.ndarray] = field(default=None, repr=False)
    meta: dict = field(default_factory=dict)

    def verify(self, response: str) -> bool:
        return normalize_answer(response) == normalize_answer(self.answer)

    def frames_array(self) -> np.ndarray:
        """Frames as a uint8 array of shape (T, H, W)."""
        return np.stack([np.asarray(f.convert("L")) for f in self.frames])

    def save(self, path: str, format: Optional[str] = None) -> None:
        """Save as an animated image (format inferred from extension: webp/gif/png)."""
        fmt = (format or path.rsplit(".", 1)[-1]).upper()
        fmt = "PNG" if fmt == "APNG" else fmt
        data = self.to_bytes(fmt)  # serialise before touching the destination
        tmp = f"{path}.tmp-{os.getpid()}-{secrets.token_hex(4)}"
        try:
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, path)  # atomic on the same filesystem
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def to_bytes(self, format: str = "WEBP") -> bytes:
        fmt = format.upper()
        buf = io.BytesIO()
        duration = int(round(1000 / self.params.fps))
        first, rest = self.frames[0], self.frames[1:]
        kw = dict(save_all=True, append_images=rest, duration=duration, loop=0)
        if fmt == "WEBP":
            kw.update(lossless=True)
        first.save(buf, format=fmt, **kw)
        return buf.getvalue()

    def public_info(self) -> dict:
        """What is safe to send to the client alongside the animation."""
        info = {"kind": self.kind, "choices": self.choices}
        if self.kind == "text":  # a shape name's length would identify the shape
            info["length"] = len(self.answer)
        return info


def normalize_answer(s: str) -> str:
    return "".join(str(s).split()).upper()


def _unit(angle_deg):
    a = np.deg2rad(angle_deg)
    return np.array([np.cos(a), np.sin(a)])


class MotionCaptcha:
    """Procedural generator of motion-defined CAPTCHAs.

    >>> gen = MotionCaptcha(seed=1)
    >>> ch = gen.generate_text(length=4)
    >>> ch.save("captcha.webp")
    >>> ch.verify(user_input)
    """

    def __init__(self, params: Optional[MotionParams] = None, seed=None):
        self.params = params or MotionParams()
        self.rng = np.random.default_rng(seed)

    # ------------------------------------------------------------------ masks
    def slot_boxes(self, n: int, params: Optional[MotionParams] = None):
        """Layout used for text challenges: n equal-width slots (x0, y0, w, h)."""
        p = params or self.params
        slot_w = p.width // n
        h = int(p.height * 0.86)
        y0 = (p.height - h) // 2
        return [(i * slot_w, y0, slot_w, h) for i in range(n)]

    def text_mask(self, text: str, params: Optional[MotionParams] = None) -> np.ndarray:
        p = params or self.params
        mask = np.zeros((p.height, p.width), dtype=bool)
        for ch, (x0, y0, w, h) in zip(text, self.slot_boxes(len(text), p)):
            rot = self.rng.uniform(-p.max_rotation, p.max_rotation)
            g = glyph_mask(ch, w, h, rotation=rot, thicken=p.thicken)
            dx = int(self.rng.integers(-w // 12, w // 12 + 1))
            dy = int(self.rng.integers(-h // 14, h // 14 + 1))
            ys = slice(max(0, y0 + dy), min(p.height, y0 + dy + h))
            xs = slice(max(0, x0 + dx), min(p.width, x0 + dx + w))
            gy0 = ys.start - (y0 + dy)
            gx0 = xs.start - (x0 + dx)
            mask[ys, xs] |= g[gy0 : gy0 + ys.stop - ys.start, gx0 : gx0 + xs.stop - xs.start]
        return mask

    # ----------------------------------------------------------- generation
    def render(self, mask: np.ndarray, params: Optional[MotionParams] = None, meta=None):
        """Render frames for an arbitrary boolean mask (H, W)."""
        p = params or self.params
        rng = self.rng
        H, W = mask.shape
        T = int(p.n_frames)

        fig_angle = p.figure_angle if p.figure_angle >= 0 else rng.uniform(0, 360)
        gap = rng.uniform(p.min_angle_gap, 360 - p.min_angle_gap) if p.min_angle_gap < 180 else 180
        bg_angle = fig_angle + gap
        # per-frame velocities (direction may drift over time); D[t] = displacement at frame t
        drift = p.direction_drift * np.arange(T)
        v_fig_t = np.stack([_unit(fig_angle + d) for d in drift]) * p.figure_speed
        v_bg_t = np.stack([_unit(bg_angle + d) for d in drift]) * p.background_speed
        D_fig = np.vstack([np.zeros(2), np.cumsum(v_fig_t, 0)[:-1]])
        D_bg = np.vstack([np.zeros(2), np.cumsum(v_bg_t, 0)[:-1]])

        if p.texture == "noise":
            frames = self._render_noise(mask, p, D_fig, D_bg)
        else:
            frames = self._render_dots(mask, p, D_fig, D_bg)
        info = {"v_fig": v_fig_t[0].tolist(), "v_bg": v_bg_t[0].tolist()}
        if meta:
            info.update(meta)
        return frames, info

    def _render_noise(self, mask, p, D_fig, D_bg):
        """SpookyBench-style: a binary noise field translated rigidly inside and
        outside the mask (no refresh). Optionally the two regions share one field."""
        H, W = mask.shape
        s = max(1, int(p.speckle))
        hs, ws = -(-H // s), -(-W // s)

        def field():
            g = self.rng.random((hs, ws)) < p.noise_density
            return np.repeat(np.repeat(g, s, 0), s, 1)[:H, :W]

        nf = field()
        nb = nf if p.shared_noise else field()
        frames = []
        for t in range(len(D_fig)):
            fx, fy = np.round(D_fig[t]).astype(int)
            bx, by = np.round(D_bg[t]).astype(int)
            fg = np.roll(nf, (fy, fx), axis=(0, 1))
            bg = np.roll(nb, (by, bx), axis=(0, 1))
            dark = np.where(mask, fg, bg)
            canvas = np.where(dark, p.foreground, p.background).astype(np.uint8)
            frames.append(Image.fromarray(canvas, mode="L"))
        return frames

    def _render_dots(self, mask, p, D_fig, D_bg):
        rng = self.rng
        H, W = mask.shape
        s = max(1, int(p.dot_size))
        mean_dots = max(1.0, p.density * W * H / (s * s))
        T = len(D_fig)

        def layer_positions(D, coherence, lifetime):
            # Poisson dot count per layer: after masking, the figure and background
            # counts are independent Poissons whose sum does not depend on the
            # mask area (a fixed count would make its variance area-dependent).
            n_dots = max(1, int(rng.poisson(mean_dots)))
            # Each dot has a random phase; at each epoch it respawns uniformly.
            L = max(1, int(lifetime))
            n_epochs = T // L + 2
            phase = rng.integers(0, L, size=n_dots)
            starts = rng.random((n_epochs, n_dots, 2)) * np.array([W, H])
            coherent = rng.random(n_dots) < coherence
            rand_dir = rng.uniform(0, 2 * np.pi, size=n_dots)
            out = np.empty((T, n_dots, 2))
            idx = np.arange(n_dots)
            for t in range(T):
                epoch = (t + phase) // L
                age = (t + phase) % L
                birth = np.maximum(t - age, 0)
                disp = D[t] - D[birth]  # coherent displacement since birth
                speed = np.linalg.norm(disp, axis=1, keepdims=True)
                rnd = np.stack([np.cos(rand_dir), np.sin(rand_dir)], 1) * speed
                pos = starts[epoch, idx] + np.where(coherent[:, None], disp, rnd)
                if p.jitter > 0:
                    pos += rng.normal(0, p.jitter, size=pos.shape)
                pos[:, 0] %= W
                pos[:, 1] %= H
                out[t] = pos
            return out

        fig_pos = layer_positions(D_fig, p.coherence, p.lifetime)
        bg_pos = layer_positions(D_bg, 1.0, p.bg_lifetime or p.lifetime)

        frames = []
        for t in range(T):
            canvas = np.full((H, W), p.background, dtype=np.uint8)
            for pos, inside in ((fig_pos[t], True), (bg_pos[t], False)):
                xi = pos[:, 0].astype(int)
                yi = pos[:, 1].astype(int)
                # paint every pixel of every dot, clipped per pixel to the
                # layer's own region: each layer is a uniform field masked pixel
                # by pixel, so dots never spill across the figure boundary
                for oy in range(s):
                    for ox in range(s):
                        py, px = (yi + oy) % H, (xi + ox) % W
                        keep = mask[py, px] == inside
                        canvas[py[keep], px[keep]] = p.foreground
            frames.append(Image.fromarray(canvas, mode="L"))
        return frames

    def generate_text(
        self, length: int = 4, charset: str = DEFAULT_CHARSET, text: Optional[str] = None
    ) -> MotionChallenge:
        p = self.params
        if text is None:
            text = "".join(self.rng.choice(list(charset), size=length))
        mask = self.text_mask(text, p)
        frames, meta = self.render(mask, p)
        meta["charset"] = charset
        # snapshot the parameters so later mutation by the caller cannot change them
        return MotionChallenge(frames, text, "text", p.replace(), mask=mask, meta=meta)

    def generate_shape(
        self, n_choices: int = 4, shapes: Sequence[str] = SHAPES, answer: Optional[str] = None
    ) -> MotionChallenge:
        p = self.params
        shapes = list(shapes)
        if answer is None:
            answer = str(self.rng.choice(shapes))
        others = [s for s in shapes if s != answer]
        choices = [answer] + list(self.rng.choice(others, size=n_choices - 1, replace=False))
        self.rng.shuffle(choices)
        box = int(min(p.width, p.height) * 0.9)
        rot = self.rng.uniform(-p.max_rotation, p.max_rotation)
        m = shape_mask(answer, box, box, rotation=rot)
        mask = np.zeros((p.height, p.width), dtype=bool)
        x0 = int(self.rng.integers(0, p.width - box + 1))
        y0 = (p.height - box) // 2
        mask[y0 : y0 + box, x0 : x0 + box] = m
        frames, meta = self.render(mask, p)
        return MotionChallenge(
            frames, answer, "shape", p.replace(), choices=[str(c) for c in choices], mask=mask, meta=meta
        )


def new_challenge_id() -> str:
    return secrets.token_urlsafe(16)


def params_to_json(p: MotionParams) -> str:
    return json.dumps(asdict(p), sort_keys=True)
