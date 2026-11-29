"""Evaluation harness: solve rates per attacker and per difficulty setting.

It measures the machine side of the human-AI gap. For the human side, use
:mod:`pycapt.eval.human` to export a small study page and score the answers.
"""

import itertools
import time
from dataclasses import asdict
from typing import Dict, Iterable, List, Optional, Sequence

import numpy as np

from ..motion import MotionCaptcha, MotionParams, normalize_answer


def char_accuracy(pred: str, truth: str) -> float:
    """Position-wise accuracy; extra or missing characters count as errors."""
    p, t = normalize_answer(pred), normalize_answer(truth)
    if not t:
        return 0.0
    return sum(a == b for a, b in zip(p, t)) / max(len(p), len(t))


def wilson_interval(k: int, n: int, z: float = 1.96):
    """95% Wilson score interval for a solve rate."""
    if n == 0:
        return (0.0, 1.0)
    phat = k / n
    denom = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denom
    half = z * np.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def evaluate(
    attackers: Sequence,
    params: Optional[MotionParams] = None,
    n: int = 20,
    kind: str = "text",
    length: int = 4,
    seed: int = 0,
) -> List[Dict]:
    """Generate ``n`` challenges and run every attacker on each of them."""
    if n <= 0:
        raise ValueError(f"n must be positive, got {n}")
    gen = MotionCaptcha(params=params, seed=seed)
    challenges = [
        gen.generate_text(length) if kind == "text" else gen.generate_shape() for _ in range(n)
    ]
    rows = []
    for atk in attackers:
        solved, chars, elapsed, errors = 0, 0.0, 0.0, 0
        for ch in challenges:
            t0 = time.perf_counter()
            try:
                pred = atk.solve(ch)
            except Exception:  # an attacker crash counts as a failure
                pred, errors = "", errors + 1
            elapsed += time.perf_counter() - t0
            solved += ch.verify(pred)
            chars += char_accuracy(pred, ch.answer) if kind == "text" else float(ch.verify(pred))
        lo, hi = wilson_interval(solved, n)
        rows.append(
            {
                "attacker": getattr(atk, "name", type(atk).__name__),
                "n": n,
                "solve_rate": solved / n,
                "ci95": (round(lo, 3), round(hi, 3)),
                "char_accuracy": chars / n,
                "sec_per_solve": elapsed / n,
                "errors": errors,
            }
        )
    return rows


def sweep(
    attackers: Sequence,
    grid: Dict[str, Iterable],
    base: Optional[MotionParams] = None,
    n: int = 20,
    kind: str = "text",
    seed: int = 0,
) -> List[Dict]:
    """Evaluate every combination in ``grid`` (e.g. {"lifetime": [2, 4, 8]})."""
    base = base or MotionParams()
    keys = list(grid)
    out = []
    for values in itertools.product(*(list(grid[k]) for k in keys)):
        override = dict(zip(keys, values))
        params = base.replace(**override)
        for row in evaluate(attackers, params, n=n, kind=kind, seed=seed):
            out.append({**override, **row})
    return out


def to_markdown(rows: List[Dict], columns: Optional[Sequence[str]] = None) -> str:
    if not rows:
        return ""
    columns = list(columns or rows[0].keys())

    def fmt(v):
        if isinstance(v, float):
            return f"{v:.3f}"
        if isinstance(v, tuple):
            return "[" + ", ".join(fmt(x) for x in v) + "]"
        return str(v)

    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(fmt(r.get(c, "")) for c in columns) + " |" for r in rows]
    return "\n".join(lines)


def default_attackers(seed: int = 0):
    from .attackers import (
        MotionCompensationAttacker,
        RandomGuessAttacker,
        SingleFrameAttacker,
        TemporalStatsAttacker,
    )

    return [
        RandomGuessAttacker(seed),
        SingleFrameAttacker(),
        TemporalStatsAttacker("mean"),
        TemporalStatsAttacker("std"),
        MotionCompensationAttacker(blurs=(1.0, 2.0), lags=(1, 2)),
    ]


def describe_params(p: MotionParams) -> Dict:
    return asdict(p)
