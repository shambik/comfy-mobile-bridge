"""Issue #91: per-part cuts with the automatic master frame, and PRISM as a Singularity model."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import backend.db as db_module
from backend.generation import normalize_skin_options
from backend.reference_prep import add_layout_sentence, layout_sentence, master_sentence
from backend.workflows import (MASTER_FRAME_NODE, add_master_frame, long_take_batch_first, long_take_batch_last,
                               long_take_batches, long_take_delivered_frames, long_take_frames, long_take_master_part,
                               long_take_parts, long_take_wide, long_take_workflow, singularity_workflow)

CUTBACK = ["continue", "cut", "cutback", "continue"]   # the lab's fix 2c: wide -> close-up -> back -> continue


class PartCutPlanTests(unittest.TestCase):
    def build(self, cuts=CUTBACK, seconds=7, continuity="hard"):
        prompts = [f"summary:\npart {n}" for n in range(1, len(cuts) + 1)]
        base = singularity_workflow(prompts[0], 5, 3, "h3_bridge_x", "skin_god", 1632, 928, ["a.png", "b.png", "c.png"],
                                    mode="reference", steps=8)
        return long_take_workflow(base, prompts, 3, 8, 1632, 928, "bridge_x", continuity=continuity,
                                  part_seconds=seconds, cuts=cuts)

    def test_cut_parts_carry_nothing_and_render_a_first_parts_length(self):
        self.assertEqual(long_take_frames(4, "visual", 5, CUTBACK), [124, 124, 124, 141])
        shots = json.loads(self.build(seconds=5, continuity="visual")["301"]["inputs"]["plan_json"])["shots"]
        self.assertEqual([s["length"] for s in shots], [124, 124, 124, 141])
        self.assertEqual([s.get("context_length") for s in shots], [None, 0, 0, None])
        self.assertEqual([s.get("audio_context_length") for s in shots], [None, 0, 0, None])
        # delivered: part 1, both cut parts whole, the last part's new frames
        self.assertEqual(long_take_delivered_frames(4, "visual", 5, CUTBACK), 124 + 124 + 124 + 119)
        self.assertEqual(long_take_delivered_frames(4, "visual", 5), 124 + 3 * 119)

    def test_wide_parts_and_the_master_part(self):
        self.assertEqual(long_take_wide(CUTBACK, 4), [True, False, True, True])
        self.assertEqual(long_take_master_part(CUTBACK, 3), 1)
        cuts = ["continue", "continue", "cut", "continue", "cutback"]
        self.assertEqual(long_take_wide(cuts, 5), [True, True, False, False, True])
        self.assertEqual(long_take_master_part(cuts, 5), 2)   # the latest wide part before the cut

    def test_a_cut_back_starts_a_batch(self):
        graph = self.build()
        batches = long_take_batches(graph, 4, "h3_bridge_x", breaks=(3,))
        self.assertEqual([(long_take_batch_first(b), long_take_batch_last(b)) for b in batches], [(1, 2), (3, 4)])
        self.assertEqual([b["311"]["inputs"]["delete_checkpoints_after_assembly"] for b in batches], [False, True])
        nine = long_take_batches(graph, 9, "h3_bridge_x", breaks=(5,))
        self.assertEqual([(long_take_batch_first(b), long_take_batch_last(b)) for b in nine], [(1, 3), (4, 4), (5, 7), (8, 9)])
        self.assertEqual(len(long_take_batches(graph, 3, "h3_bridge_x", breaks=(2,))), 2)   # even a short take splits

    def test_the_master_frame_is_one_more_reference_picture(self):
        graph = self.build()
        with_master = add_master_frame(graph, "ref_layout_master.png")
        refs = {k: v for k, v in with_master["136"]["inputs"].items() if k.startswith("ref_images.")}
        self.assertEqual(refs["ref_images.ref_image_3"], [MASTER_FRAME_NODE, 0])   # after the 3 user pictures
        self.assertEqual(with_master[MASTER_FRAME_NODE]["inputs"]["image"], "ref_layout_master.png")
        self.assertFalse(with_master["303"]["inputs"]["verify_resume_history"])
        self.assertNotIn(MASTER_FRAME_NODE, graph)   # the batch's own graph is left as it was

    def test_cut_back_heads_are_trimmed_from_the_joined_take(self):
        # app test 2026-11-30: part 3 (the cut back) started at frame 350 of 661 with a 6-frame reference flash
        from backend.workflows import CUTBACK_TRIM_FRAMES, cutback_trim_command, long_take_part_starts
        self.assertEqual(long_take_part_starts(4, "hard", 7, CUTBACK), [0, 175, 350, 525])
        self.assertEqual(long_take_part_starts(4, "visual", 5), [0, 124, 243, 362])
        command = cutback_trim_command(Path("in.mp4"), Path("out.mp4"), [(350, 350 + CUTBACK_TRIM_FRAMES)])
        self.assertIn("select='not(between(n,350,357))',setpts=N/(24*TB)", command)
        self.assertEqual(command[command.index("-r") + 1], "24")      # FFmpeg defaulted to 25 fps without it

    def test_options(self):
        self.assertEqual(normalize_skin_options(json.dumps({"parts": 4, "part_cuts": CUTBACK}))["part_cuts"], CUTBACK)
        for bad in (["cut", "continue"], ["continue", "cutback"], ["continue", "zoom"], "cut"):
            with self.subTest(bad), self.assertRaises(ValueError):
                normalize_skin_options(json.dumps({"parts": 2, "part_cuts": bad}))

    def test_prism_runs_with_its_authors_settings(self):
        options = normalize_skin_options(json.dumps({"model": "prism", "speed_lora": "tier", "people_strength": 1}))
        self.assertEqual((options["speed_lora"], options["people_strength"], options["scheduler"]), ("none", 0.0, "beta57"))
        graph = singularity_workflow("a café", 5, 1, "p", "skin_god", 1632, 928, ["a.png"], mode="reference", steps=8,
                                     options=options)
        unets = [n["inputs"]["unet_name"] for n in graph.values() if n["class_type"] == "UNETLoader"]
        self.assertEqual(unets, ["PRISM_DMAD_PDMD_int8.safetensors"])
        self.assertFalse([n for n in graph.values() if n["class_type"] in ("LoraLoaderModelOnly", "LoraLoader")])
        self.assertNotIn("r34l1sm", json.dumps(graph))   # People LoRA off: no trigger word

    def test_prompt_lines(self):
        structured = "subject_definitions:\n<Subject 1> is the man from <Picture 1>.\n\nsummary:\nThey talk."
        close = add_layout_sentence(structured, 3, closeup=True)
        self.assertIn(layout_sentence(3, closeup=True), close)
        self.assertIn("its own closer framing", close)
        self.assertIn("exact wide shot this moment cuts back to", master_sentence(4))


class PartCutApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="h3-cuts-")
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

    def test_cut_back_job_names_the_master_frame_and_keeps_close_ups_free(self):
        files = [("reference_images", (f"p{i}.png", b"image-placeholder", "image/png")) for i in range(3)]
        prompt = "\n---\n".join(f"subject_definitions:\n<Subject 1> is the man from <Picture 1>.\n\nsummary:\npart {n}"
                                for n in range(1, 5))
        options = {"parts": 4, "part_seconds": 7, "continuity": "hard", "part_cuts": CUTBACK,
                   "ref_roles": ["face", "face", "layout"], "ref_crops": [None, None, None]}
        data = {"prompt": prompt, "mode": "reference", "engine": "singularity", "workflow_variant": "skin_god",
                "steps": "8", "attention_mode": "int8", "aspect_ratio": "16:9", "megapixels": "1.5", "duration": "28",
                "skin_options": json.dumps(options)}
        names = iter([("C:/safe/p%d.png" % i, "p%d.png" % i) for i in range(20)])

        def post(upload=None, **extra):
            return self.client.post("/api/jobs", data={**data, **extra}, files=upload or files,
                                    headers={"X-CSRF-Token": self.token})
        with patch("backend.main.singularity_ready", return_value=True), \
             patch("backend.main.save_image", new=AsyncMock(side_effect=lambda *_a, **_k: next(names))), \
             patch("backend.main.prepare_reference", side_effect=lambda src, role, crop, dest, area=None: (Path(f"C:/safe/ref_{role}_{Path(src).name}"), (400, 400))):
            text_mode = post(mode="text", attention_mode="standard", upload={"_": ("x", b"", "text/plain")},
                             skin_options=json.dumps({"parts": 4, "part_seconds": 7, "part_cuts": CUTBACK}))
            wrong = post(skin_options=json.dumps({**options, "part_cuts": CUTBACK[:3]}))
            nine = post(upload=[("reference_images", (f"q{i}.png", b"x", "image/png")) for i in range(9)],
                        skin_options=json.dumps({**options, "ref_roles": [], "ref_crops": []}))
            response = post()
        self.assertEqual(text_mode.status_code, 400, text_mode.text)
        self.assertIn("reference mode", text_mode.text)
        self.assertEqual(wrong.status_code, 400, wrong.text)
        self.assertEqual(nine.status_code, 400, nine.text)
        self.assertIn("up to 8", nine.text)
        self.assertEqual(response.status_code, 200, response.text)
        connection = sqlite3.connect(self.path)
        try:
            stored = connection.execute("SELECT prompt FROM jobs").fetchone()[0]
        finally:
            connection.close()
        parts = long_take_parts(stored)
        master = "<Picture 4> is the exact wide shot"
        self.assertEqual([master in part for part in parts], [False, False, True, True])
        self.assertEqual(["its own closer framing" in part for part in parts], [False, True, False, False])
        self.assertTrue(all("<Picture 3>" in part for part in parts))


if __name__ == "__main__":
    unittest.main()
