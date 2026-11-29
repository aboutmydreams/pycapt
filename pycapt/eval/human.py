"""Tiny human-calibration study: export a static page, collect answers, score them.

The page contains only the animations; the answer key is written to a separate
file that must not be served. Participants download their answers as JSON,
which :func:`score_study` compares with the key.
"""

import html
import json
import os
import shutil
import tempfile
from dataclasses import asdict
from typing import Dict, List, Sequence

from ..motion import MotionChallenge, normalize_answer
from .harness import char_accuracy, wilson_interval

_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Motion CAPTCHA Study</title>
<style>
:root {{ --bg:#fafafa; --fg:#1a1a1a; --card:#fff; --line:#ddd; --accent:#2457d6; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#16181c; --fg:#e8e8e8; --card:#202329; --line:#363a42; --accent:#7aa2ff; }} }}
body {{ background:var(--bg); color:var(--fg); font:16px/1.5 system-ui, sans-serif; margin:0; padding:16px; }}
main {{ max-width:640px; margin:0 auto; }}
.item {{ background:var(--card); border:1px solid var(--line); border-radius:8px; padding:12px; margin:12px 0; }}
.item img {{ width:100%; max-width:400px; image-rendering:pixelated; display:block; }}
input {{ font-size:18px; padding:6px 8px; width:12em; max-width:100%; margin-top:8px; }}
button {{ font-size:16px; padding:8px 16px; background:var(--accent); color:#fff; border:0; border-radius:6px; }}
.choices label {{ margin-right:12px; }}
</style></head><body><main>
<h1>Motion CAPTCHA study</h1>
<p>Each animation hides characters or a shape that is only visible while it moves.
Type what you see (or pick the shape). Skip if you cannot tell.
<strong>Warning:</strong> contains flickering motion; stop if you feel discomfort.</p>
{items}
<button id="dl">Download my answers</button>
</main>
<script>
const shown = {{}};
const io = new IntersectionObserver(es => es.forEach(e => {{
  if (e.isIntersecting && !shown[e.target.dataset.id]) shown[e.target.dataset.id] = performance.now();
}}), {{threshold: 0.6}});
document.querySelectorAll('.item').forEach(el => io.observe(el));
const answers = {{}};
document.querySelectorAll('[data-answer]').forEach(el => el.addEventListener('change', () => {{
  const id = el.dataset.answer;
  answers[id] = {{answer: el.value, ms: Math.round(performance.now() - (shown[id] || 0))}};
}}));
document.getElementById('dl').onclick = () => {{
  const blob = new Blob([JSON.stringify(answers, null, 2)], {{type: 'application/json'}});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
  a.download = 'answers.json'; a.click();
}};
</script></body></html>
"""


def _item(cid: str, img: str, ch: MotionChallenge) -> str:
    if ch.kind == "shape":
        opts = "".join(
            f'<label><input type="radio" name="{cid}" value="{html.escape(c)}" data-answer="{cid}"> '
            f"{html.escape(c)}</label>"
            for c in ch.choices or []
        )
        control = f'<div class="choices">{opts}</div>'
    else:
        control = (
            f'<input data-answer="{cid}" autocomplete="off" autocapitalize="characters" '
            f'maxlength="{len(ch.answer) + 2}" placeholder="{len(ch.answer)} characters">'
        )
    return f'<div class="item" data-id="{cid}"><img src="{img}" alt="animated challenge {cid}">{control}</div>'


def export_study(
    out_dir: str, challenges: Sequence[MotionChallenge], fmt: str = "webp", overwrite: bool = False
) -> str:
    """Write ``index.html`` + animations to ``out_dir`` and the key to
    ``<out_dir>.key.json`` next to it. Returns the key path.

    The study is built in a temporary sibling directory and moved into place only
    when complete, so a page can never be paired with a key from another run.
    An existing ``out_dir`` is refused unless ``overwrite=True``.
    """
    out_dir = os.path.abspath(out_dir.rstrip("/\\"))
    if os.path.exists(out_dir) and not overwrite:
        raise FileExistsError(f"{out_dir} exists; pass overwrite=True to replace it")
    parent = os.path.dirname(out_dir)
    os.makedirs(parent, exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix=".study-", dir=parent)
    try:
        items, key = [], {}
        for i, ch in enumerate(challenges):
            cid = f"c{i:03d}"
            name = f"{cid}.{fmt}"
            ch.save(os.path.join(tmp_dir, name))
            items.append(_item(cid, name, ch))
            key[cid] = {"answer": ch.answer, "kind": ch.kind, "params": asdict(ch.params)}
        with open(os.path.join(tmp_dir, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(_PAGE.format(items="\n".join(items)))
        key_path = out_dir + ".key.json"
        tmp_key = os.path.join(tmp_dir, ".key.json")
        with open(tmp_key, "w", encoding="utf-8") as fh:
            json.dump(key, fh, indent=2)
        if os.path.exists(out_dir):
            shutil.rmtree(out_dir)
        os.replace(tmp_key, key_path)
        os.replace(tmp_dir, out_dir)
    finally:
        if os.path.exists(tmp_dir):
            shutil.rmtree(tmp_dir)
    return key_path


def score_study(answer_files: Sequence[str], key_path: str) -> Dict:
    """Score one or more participants' ``answers.json`` against the key."""
    with open(key_path, encoding="utf-8") as fh:
        key = json.load(fh)
    solved = total = 0
    chars = 0.0
    times: List[int] = []
    for path in answer_files:
        with open(path, encoding="utf-8") as fh:
            answers = json.load(fh)
        for cid, item in key.items():
            total += 1
            got = answers.get(cid, {})
            resp = got.get("answer", "")
            ok = normalize_answer(resp) == normalize_answer(item["answer"])
            solved += ok
            chars += char_accuracy(resp, item["answer"]) if item["kind"] == "text" else float(ok)
            if ok and got.get("ms"):
                times.append(int(got["ms"]))
    lo, hi = wilson_interval(solved, total)
    times.sort()
    return {
        "responses": total,
        "solve_rate": solved / total if total else 0.0,
        "ci95": (round(lo, 3), round(hi, 3)),
        "char_accuracy": chars / total if total else 0.0,
        "median_ms_correct": times[len(times) // 2] if times else None,
    }
