import json
import os
import tempfile
import unittest

import numpy as np
from PIL import Image

from pycapt.eval import (
    MotionCompensationAttacker,
    RandomGuessAttacker,
    SingleFrameAttacker,
    TemplateRecognizer,
    VLMAttacker,
    evaluate,
    to_markdown,
    wilson_interval,
)
from pycapt.eval.human import export_study, score_study
from pycapt.motion import MotionCaptcha, MotionParams, issue_token, verify_token


class TestMotionGenerator(unittest.TestCase):
    def test_text_challenge_shape_and_determinism(self):
        a = MotionCaptcha(seed=7).generate_text(4)
        b = MotionCaptcha(seed=7).generate_text(4)
        self.assertEqual(a.answer, b.answer)
        self.assertTrue(np.array_equal(a.frames_array(), b.frames_array()))
        p = a.params
        self.assertEqual(a.frames_array().shape, (p.n_frames, p.height, p.width))
        self.assertTrue(a.verify(a.answer.lower()))
        self.assertFalse(a.verify("????"))

    def test_single_frame_has_no_density_leak(self):
        # dot density inside vs outside the hidden mask must be statistically equal
        ch = MotionCaptcha(seed=1).generate_text(4)
        ink = ch.frames_array() < 128
        m = ch.mask
        inside, outside = ink[:, m].mean(), ink[:, ~m].mean()
        self.assertLess(abs(inside - outside), 0.015)

    def test_shape_challenge(self):
        ch = MotionCaptcha(seed=2).generate_shape(n_choices=4)
        self.assertIn(ch.answer, ch.choices)
        self.assertEqual(len(set(ch.choices)), 4)
        self.assertNotIn("answer", ch.public_info())

    def test_save_formats(self):
        ch = MotionCaptcha(MotionParams(n_frames=6), seed=3).generate_text(3)
        with tempfile.TemporaryDirectory() as d:
            for ext in ("gif", "webp"):
                path = os.path.join(d, "c." + ext)
                ch.save(path)
                with Image.open(path) as im:
                    self.assertEqual(im.size, (ch.params.width, ch.params.height))
                    self.assertGreaterEqual(getattr(im, "n_frames", 1), 6)


class TestToken(unittest.TestCase):
    def test_roundtrip_and_expiry(self):
        key = b"k" * 32
        tok = issue_token(key, "AB3D", ttl=60, now=1000)
        self.assertTrue(verify_token(key, tok, "ab3d", now=1030))
        self.assertFalse(verify_token(key, tok, "AB3E", now=1030))
        self.assertFalse(verify_token(key, tok, "AB3D", now=1061))
        self.assertFalse(verify_token(b"x" * 32, tok, "AB3D", now=1030))
        self.assertFalse(verify_token(key, tok + "x", "AB3D", now=1030))
        self.assertNotIn("AB3D", tok)


class TestEval(unittest.TestCase):
    def test_oracle_reader(self):
        gen = MotionCaptcha(seed=5)
        ok = 0
        for _ in range(10):
            ch = gen.generate_text(4)
            rec = TemplateRecognizer(ch.meta["charset"])
            ok += rec.read_text(ch.mask, 4, ch.params)[0] == ch.answer
        self.assertGreaterEqual(ok, 7)

    def test_attackers_run(self):
        params = MotionParams(n_frames=10)
        rows = evaluate(
            [RandomGuessAttacker(0), SingleFrameAttacker(), MotionCompensationAttacker(blurs=(1.0,))],
            params,
            n=3,
        )
        self.assertEqual(len(rows), 3)
        for r in rows:
            self.assertEqual(r["errors"], 0)
            self.assertTrue(0.0 <= r["solve_rate"] <= 1.0)
        self.assertIn("| attacker |", to_markdown(rows))

    def test_single_frame_attacker_is_near_chance(self):
        rows = evaluate([SingleFrameAttacker()], n=10, seed=11)
        self.assertLessEqual(rows[0]["solve_rate"], 0.1)

    def test_vlm_attacker_payload(self):
        seen = {}

        def fake(url, headers, body):
            seen.update(url=url, headers=headers, body=body)
            return {"choices": [{"message": {"content": " ABCD \n"}}]}

        atk = VLMAttacker("http://localhost:11434/v1/", "qwen-vl", api_key="x", n_images=3, transport=fake)
        ch = MotionCaptcha(MotionParams(n_frames=8), seed=0).generate_text(4)
        self.assertEqual(atk.solve(ch), "ABCD")
        self.assertEqual(seen["url"], "http://localhost:11434/v1/chat/completions")
        content = seen["body"]["messages"][0]["content"]
        self.assertEqual(sum(c["type"] == "image_url" for c in content), 3)
        self.assertNotIn(ch.answer, json.dumps(content[0]))

    def test_wilson(self):
        lo, hi = wilson_interval(0, 20)
        self.assertEqual(lo, 0.0)
        self.assertLess(hi, 0.2)


class TestHumanStudy(unittest.TestCase):
    def test_export_and_score(self):
        gen = MotionCaptcha(MotionParams(n_frames=4), seed=4)
        chs = [gen.generate_text(4) for _ in range(2)] + [gen.generate_shape()]
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "study")
            key = export_study(out, chs)
            page = open(os.path.join(out, "index.html"), encoding="utf-8").read()
            for ch in chs[:2]:
                self.assertNotIn(ch.answer, page)
            ans = {"c000": {"answer": chs[0].answer, "ms": 3000}, "c001": {"answer": "ZZZZ"}}
            ans_path = os.path.join(d, "answers.json")
            with open(ans_path, "w") as fh:
                json.dump(ans, fh)
            res = score_study([ans_path], key)
            self.assertEqual(res["responses"], 3)
            self.assertAlmostEqual(res["solve_rate"], 1 / 3)
            self.assertEqual(res["median_ms_correct"], 3000)


if __name__ == "__main__":
    unittest.main()


class TestAttackerExtensions(unittest.TestCase):
    def test_otsu_separates_bimodal(self):
        from pycapt.eval.attackers import otsu_threshold

        rng = np.random.default_rng(0)
        x = np.concatenate([rng.normal(0, 0.1, 500), rng.normal(1, 0.1, 500)])
        self.assertTrue(0.3 < otsu_threshold(x) < 0.7)

    def test_segmentation_modes_and_windows(self):
        from pycapt.eval import motion_segmentation, windowed_segmentation
        from pycapt.eval.attackers import _ink

        ch = MotionCaptcha(MotionParams(n_frames=12, direction_drift=6), seed=1).generate_text(3)
        ink = _ink(ch)
        for mode in ("pair", "max", "single"):
            d = motion_segmentation(ink, mode=mode)[0]
            self.assertEqual(d.shape, ch.mask.shape)
        w = windowed_segmentation(ink, 4)
        self.assertEqual(w.shape, ch.mask.shape)
        self.assertTrue(np.isfinite(w).all())

    def test_noise_texture_and_drift_generate(self):
        p = MotionParams(texture="noise", n_frames=6, figure_angle=0.0, min_angle_gap=180)
        ch = MotionCaptcha(p, seed=2).generate_text(4)
        ink = ch.frames_array() < 128
        self.assertLess(abs(ink[:, ch.mask].mean() - ink[:, ~ch.mask].mean()), 0.03)


class TestReviewFixes(unittest.TestCase):
    def test_public_info_hides_shape_length(self):
        ch = MotionCaptcha(seed=2).generate_shape()
        self.assertNotIn("length", ch.public_info())
        self.assertEqual(MotionCaptcha(seed=2).generate_text(4).public_info()["length"], 4)

    def test_token_expiry_boundary_replay_and_garbage(self):
        key = b"k" * 32
        tok = issue_token(key, "AB3D", ttl=60, now=1000)
        self.assertTrue(verify_token(key, tok, "AB3D", now=1059))
        self.assertFalse(verify_token(key, tok, "AB3D", now=1060))
        used = set()
        self.assertTrue(verify_token(key, tok, "AB3D", now=1010, used_nonces=used))
        self.assertFalse(verify_token(key, tok, "AB3D", now=1011, used_nonces=used))
        body = tok.split(".")[0]
        for bad in (body + ".éé", "x", "a.b.c", ".", body + "."):
            self.assertFalse(verify_token(key, bad, "AB3D", now=1010))

    def test_char_accuracy_penalises_extra_chars(self):
        from pycapt.eval import char_accuracy

        self.assertEqual(char_accuracy("ABCD", "ABCD"), 1.0)
        self.assertEqual(char_accuracy("ABCDXX", "ABCD"), 4 / 6)
        self.assertEqual(char_accuracy("AB", "ABCD"), 0.5)

    def test_evaluate_rejects_nonpositive_n(self):
        with self.assertRaises(ValueError):
            evaluate([RandomGuessAttacker(0)], n=0)

    def test_cli_bool_parsing(self):
        from pycapt.eval.__main__ import _convert

        self.assertIs(_convert("shared_noise", "False"), False)
        self.assertIs(_convert("shared_noise", "true"), True)
        self.assertEqual(_convert("jitter", "1.5"), 1.5)
        with self.assertRaises(ValueError):
            _convert("shared_noise", "maybe")

    def test_texture_validated_and_params_snapshotted(self):
        with self.assertRaises(ValueError):
            MotionParams(texture="noies")
        p = MotionParams(n_frames=4)
        ch = MotionCaptcha(p, seed=0).generate_text(3)
        p.fps = 99
        self.assertNotEqual(ch.params.fps, 99)

    def test_save_is_atomic_and_leaves_no_temp(self):
        ch = MotionCaptcha(MotionParams(n_frames=4), seed=1).generate_text(3)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.gif")
            ch.save(path)
            ch.save(path)
            self.assertEqual(os.listdir(d), ["c.gif"])

    def test_export_study_refuses_existing_dir(self):
        chs = [MotionCaptcha(MotionParams(n_frames=4), seed=3).generate_text(4)]
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "study")
            export_study(out, chs)
            with self.assertRaises(FileExistsError):
                export_study(out, chs)
            export_study(out, chs, overwrite=True)
            self.assertEqual(sorted(os.listdir(d)), ["study", "study.key.json"])

    def test_no_density_step_at_mask_boundary(self):
        from PIL import ImageFilter

        def band(mask, r, inside):
            img = Image.fromarray(mask.astype(np.uint8) * 255)
            if inside:
                return mask & ~(np.asarray(img.filter(ImageFilter.MinFilter(2 * r + 1))) > 127)
            return (np.asarray(img.filter(ImageFilter.MaxFilter(2 * r + 1))) > 127) & ~mask

        g = MotionCaptcha(seed=0)
        near, far = [], []
        for _ in range(20):
            ch = g.generate_text(4)
            ink = ch.frames_array() < 128
            m = ch.mask
            edge = band(m, 1, True) | band(m, 1, False)
            near.append(ink[:, edge].mean())
            far.append(ink[:, ~(band(m, 4, True) | band(m, 4, False))].mean())
        self.assertLess(abs(np.mean(near) - np.mean(far)), 0.001)
