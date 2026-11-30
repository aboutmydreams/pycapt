"""Measure the machine side of the human-AI gap for pycapt challenges."""

from .attackers import (  # noqa: F401
    Attacker,
    MotionCompensationAttacker,
    OCRAttacker,
    RandomGuessAttacker,
    SingleFrameAttacker,
    TemplateRecognizer,
    TemporalStatsAttacker,
    VLMAttacker,
    ddddocr_attacker,
    motion_segmentation,
    windowed_segmentation,
)
from .harness import (  # noqa: F401
    char_accuracy,
    default_attackers,
    evaluate,
    sweep,
    to_markdown,
    wilson_interval,
)
