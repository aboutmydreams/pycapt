"""Command line entry: ``python -m pycapt.eval``.

Examples::

    python -m pycapt.eval                      # default attackers, default params
    python -m pycapt.eval --kind shape -n 50
    python -m pycapt.eval --sweep jitter=0.3,1.0,1.5 --sweep lifetime=3,6
    python -m pycapt.eval --demo out.webp      # write one sample challenge
    python -m pycapt.eval --study study_dir -n 30
"""

import argparse
import json

from ..motion import MotionCaptcha, MotionParams
from .harness import default_attackers, evaluate, sweep, to_markdown


def _convert(key, value):
    """Convert a CLI string to the type of the MotionParams field ``key``."""
    default = getattr(MotionParams(), key)
    if isinstance(default, bool):
        v = value.strip().lower()
        if v in ("1", "true", "yes", "on"):
            return True
        if v in ("0", "false", "no", "off"):
            return False
        raise ValueError(f"{key} expects a boolean, got {value!r}")
    return type(default)(value)


def _parse_sweep(items):
    grid = {}
    for item in items or []:
        k, vals = item.split("=", 1)
        grid[k] = [_convert(k, v) for v in vals.split(",")]
    return grid


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pycapt.eval", description=__doc__.split("\n")[0])
    ap.add_argument("-n", type=int, default=20, help="challenges per setting")
    ap.add_argument("--kind", choices=["text", "shape"], default="text")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--set", action="append", default=[], metavar="K=V", help="override a MotionParams field")
    ap.add_argument("--sweep", action="append", metavar="K=V1,V2", help="sweep a MotionParams field")
    ap.add_argument("--ddddocr", action="store_true", help="also run ddddocr (pip install ddddocr)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    ap.add_argument("--demo", metavar="PATH", help="write one challenge animation and exit")
    ap.add_argument("--study", metavar="DIR", help="export a human study page and exit")
    args = ap.parse_args(argv)

    overrides = {}
    for item in args.set:
        k, v = item.split("=", 1)
        overrides[k] = _convert(k, v)
    params = MotionParams().replace(**overrides)

    if args.demo or args.study:
        gen = MotionCaptcha(params, seed=args.seed)
        make = gen.generate_text if args.kind == "text" else gen.generate_shape
        if args.demo:
            ch = make()
            ch.save(args.demo)
            print(f"wrote {args.demo} (answer: {ch.answer})")
        else:
            from .human import export_study

            key = export_study(args.study, [make() for _ in range(args.n)])
            print(f"wrote {args.study}/index.html; answer key: {key} (do not serve it)")
        return

    attackers = default_attackers(args.seed)
    if args.ddddocr:
        from .attackers import ddddocr_attacker

        attackers += [ddddocr_attacker("frame"), ddddocr_attacker("mean")]
    grid = _parse_sweep(args.sweep)
    if grid:
        rows = sweep(attackers, grid, base=params, n=args.n, kind=args.kind, seed=args.seed)
    else:
        rows = evaluate(attackers, params, n=args.n, kind=args.kind, seed=args.seed)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        cols = list(grid) + ["attacker", "solve_rate", "ci95", "char_accuracy", "sec_per_solve", "errors"]
        print(to_markdown(rows, cols))


if __name__ == "__main__":
    main()
