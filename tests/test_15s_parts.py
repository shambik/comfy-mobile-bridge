"""Issue #95: 15 s long-take parts at 0.8 MP with Hard picture (lab r15x2_08mp_v2)."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import backend.db as db_module
from backend.generation import SKIN_SIZES, normalize_generation_settings, normalize_skin_options
from backend.reference_prep import LAYOUT_AREA_15S, faces_only_sentence, prepare_reference
from backend.spill_rules import step_limit
from backend.workflows import (long_take_batch_first, long_take_batch_last, long_take_batch_size, long_take_batches,
                               long_take_delivered_frames, long_take_frames, long_take_parts, long_take_workflow,
                               singularity_workflow)


class FifteenSecondPlanTests(unittest.TestCase):
    def test_frames_as_the_lab_run(self):
        self.assertEqual(long_take_frames(2, "hard", 15), [362, 362])
        self.assertEqual(long_take_delivered_frames(2, "hard", 15), 362 + 323)   # 685 frames = 28.5 s, as in the lab
        with self.assertRaises(ValueError):
            long_take_frames(2, "visual", 15)

    def test_options_force_hard_picture(self):
        options = normalize_skin_options(json.dumps({"parts": 2, "part_seconds": 15, "continuity": "visual"}))
        self.assertEqual((options["part_seconds"], options["continuity"]), (15, "hard"))

    def test_0_8_mp_size_and_step_limit(self):
        self.assertEqual(SKIN_SIZES[0.8], {"9:16": (672, 1184), "16:9": (1184, 672)})
        settings = normalize_generation_settings(engine="singularity", mode="reference", megapixels=0.8,
                                                 aspect_ratio="16:9", attention_mode="int8")
        self.assertEqual((settings.width, settings.height), (1184, 672))
        self.assertEqual(step_limit(15, 1184 * 672 / 1e6), 400)   # the lab run's limit

    def test_two_parts_per_batch(self):
        self.assertEqual(long_take_batch_size(15), 2)
        self.assertEqual(long_take_batch_size(7), 3)
        prompts = [f"summary:\npart {n}" for n in range(1, 6)]
        base = singularity_workflow(prompts[0], 5, 3, "h3_bridge_x", "skin_god", 1184, 672, ["a.png"],
                                    mode="reference", steps=8)
        graph = long_take_workflow(base, prompts, 3, 8, 1184, 672, "bridge_x", continuity="hard", part_seconds=15)
        self.assertEqual(json.loads(graph["301"]["inputs"]["plan_json"])["shots"][1]["length"], 362)
        batches = long_take_batches(graph, 5, "h3_bridge_x", size=long_take_batch_size(15))
        self.assertEqual([(long_take_batch_first(b), long_take_batch_last(b)) for b in batches], [(1, 2), (3, 4), (5, 5)])

    def test_pictures_and_prompt_line(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "place.png"
            Image.new("RGB", (1920, 1080)).save(source)
            _, normal = prepare_reference(source, "layout", None, Path(folder))
            _, big = prepare_reference(source, "layout", None, Path(folder), LAYOUT_AREA_15S)
        self.assertEqual(normal, (770, 434))
        self.assertLessEqual(big[0] * big[1], LAYOUT_AREA_15S)
        self.assertGreater(big[0] * big[1], 500_000)                               # the lab's 944x536
        self.assertIn("<Picture 1> and <Picture 2> are only for their faces", faces_only_sentence([1, 2], 3))
        self.assertIn("always in the place from <Picture 3>", faces_only_sentence([1, 2], 3))
        self.assertIn("<Picture 2> is only for the face", faces_only_sentence([2], 1))


class FifteenSecondApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="h3-15s-")
        self.path = Path(self.temp.name) / "jobs.sqlite3"
        self.original = db_module.DB_PATH
        db_module.DB_PATH = self.path
        db_module.init_db()
        from backend.main import app, worker
        self.notify = patch.object(worker, "notify"); self.notify.start()
        self.client = TestClient(app)
        self.token = self.client.get("/api/session").json()["csrf_token"]

    def tearDown(self):
        self.notify.stop()
        db_module.DB_PATH = self.original
        self.temp.cleanup()

    def test_15_s_parts_at_0_8_mp(self):
        files = [("reference_images", (f"p{i}.png", b"image-placeholder", "image/png")) for i in range(3)]
        prompt = "\n---\n".join(f"subject_definitions:\n<Subject 1> is the man from <Picture 1>.\n\nsummary:\npart {n}"
                                for n in range(1, 3))
        options = {"parts": 2, "part_seconds": 15, "continuity": "hard",
                   "ref_roles": ["face", "face", "layout"], "ref_crops": [None, None, None]}
        data = {"prompt": prompt, "mode": "reference", "engine": "singularity", "workflow_variant": "skin_god",
                "steps": "8", "attention_mode": "int8", "aspect_ratio": "16:9", "megapixels": "0.8", "duration": "30",
                "skin_options": json.dumps(options)}
        names = iter([("C:/safe/p%d.png" % i, "p%d.png" % i) for i in range(40)])
        areas = []

        def prepared(src, role, crop, dest, area=None):
            areas.append((role, area))
            return Path(f"C:/safe/ref_{role}_{Path(src).name}"), (400, 400)

        def post(**extra):
            return self.client.post("/api/jobs", data={**data, **extra}, files=files, headers={"X-CSRF-Token": self.token})
        with patch("backend.main.singularity_ready", return_value=True), \
             patch("backend.main.save_image", new=AsyncMock(side_effect=lambda *_a, **_k: next(names))), \
             patch("backend.main.prepare_reference", side_effect=prepared):
            at_1mp = post(megapixels="1")
            seven = post(duration="105", skin_options=json.dumps({**options, "parts": 7}))
            short_08 = post(duration="5", skin_options=json.dumps({"ref_roles": ["face", "face", "layout"],
                                                                    "ref_crops": [None, None, None]}))
            ten_at_08 = post(duration="20", skin_options=json.dumps({**options, "part_seconds": 10}))
            areas.clear()
            response = post()
        for refused in (at_1mp, seven, short_08, ten_at_08):
            self.assertEqual(refused.status_code, 400, refused.text)
        self.assertIn("0.8 MP", at_1mp.text)
        self.assertIn("90 seconds", seven.text)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(areas, [("face", None), ("face", None), ("layout", LAYOUT_AREA_15S)])
        connection = sqlite3.connect(self.path)
        try:
            stored, width, height, skin = connection.execute(
                "SELECT prompt, width, height, skin_options_json FROM jobs").fetchone()
        finally:
            connection.close()
        self.assertEqual((width, height), (1184, 672))
        self.assertEqual(json.loads(skin)["continuity"], "hard")
        parts = long_take_parts(stored)
        self.assertEqual(len(parts), 2)
        self.assertTrue(all("<Picture 1> and <Picture 2> are only for their faces" in part for part in parts))
        self.assertTrue(all(part.count("only for their faces") == 1 for part in parts))


if __name__ == "__main__":
    unittest.main()
