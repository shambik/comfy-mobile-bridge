"""Issue #99: change what a person says, in their own voice (the lab recipe approved on two scenes)."""
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.db import connect
from backend.video_edit import (EDIT_FPS, WORDS_FACE_FRAMES, WORDS_FRAMES, WORDS_NODE_CLASSES, edit_input_command,
                                edit_node_classes, edit_required_files, edit_title, edit_workflow, plan_edit)
from test_post_process import ApiBase  # noqa: E402  (tests/ is on the path under discover)

WIDE = {"width": 1632, "height": 928, "fps": 24.0, "frames": 124, "duration": 5.17, "audio": True}
TALL = {"width": 928, "height": 1632, "fps": 24.0, "frames": 124, "duration": 5.17, "audio": True}
LINE = "I should have stayed with you."
WHO = "a man in his thirties with shoulder-length dark hair and a stubble beard"


def words(source=WIDE, **kw):
    args = {"line": LINE, "line_start": 1.3, "who": WHO, "person": "man", "strength": "0.9", **kw}
    return plan_edit(source, "words", None, None, "", "", "", kw.pop("photos", 0) if "photos" in kw else 0, **args)


class ChangeWordsPlanTests(unittest.TestCase):
    def test_keeps_the_source_size_and_the_tested_length(self):
        options = words()
        self.assertEqual((options["width"], options["height"], options["frames"], options["seconds"]), (1632, 928, 124, 5))
        self.assertEqual(options["words"], {"line": LINE, "who": WHO, "person": "man", "line_start": 1.3,
                                            "strength": "0.9", "face_point": None})
        self.assertIn("<d>[English] I should have stayed with you.</d>", options["prompt"])
        self.assertIn("At 00:01.500 <Subject 1> says, in his own voice", options["prompt"])
        self.assertIn("<Picture 1>, <Picture 2> and <Picture 3> (the same man)", options["prompt"])
        self.assertEqual(words(TALL, person="woman", strength="0.7")["words"]["strength"], "0.7")
        self.assertIn("in her own voice", words(TALL, person="woman")["prompt"])

    def test_refuses_what_the_lab_did_not_run(self):
        cases = [
            ({**WIDE, "width": 1920, "height": 1080}, {}, "tested on clips up to 1632x928"),
            ({**WIDE, "audio": False}, {}, "no sound"),
            ({**WIDE, "duration": 3.0, "frames": 72}, {}, "needs about 5 s"),
            (WIDE, {"line_start": 4.5}, "between 0.3 and 4 s"),
            (WIDE, {"strength": "0.8"}, "0.7 or 0.9"),
            (WIDE, {"line": " "}, "Write the new line"),
            (WIDE, {"line": "x" * 300}, "under 240"),
            (WIDE, {"who": ""}, "Describe the person"),
            (WIDE, {"person": "dog"}, "man, woman or person"),
            (WIDE, {"face_x": 1.5, "face_y": 0.2}, "outside the frame"),
        ]
        for source, change, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                words(source, **change)
        with self.assertRaisesRegex(ValueError, "takes no photos"):
            plan_edit(WIDE, "words", None, None, "", "", "", 1, line=LINE, line_start=1.3, who=WHO, person="man",
                      strength="0.9")

    def test_source_is_not_scaled(self):
        command = edit_input_command(words(), Path("in.mp4"), Path("out.mp4"))
        graph = command[command.index("-filter_complex") + 1]
        self.assertNotIn("scale=", graph)
        self.assertIn("fps=24", graph)
        self.assertEqual(command[command.index("-frames:v") + 1], "124")


class ChangeWordsWorkflowTests(unittest.TestCase):
    def test_graph_is_the_lab_recipe(self):
        options = words(face_x=0.5, face_y=0.4)
        g = edit_workflow(options, "src.mp4", "prefix", 123)
        classes = {node["class_type"] for node in g.values()}
        self.assertEqual(classes, WORDS_NODE_CLASSES)
        self.assertEqual(edit_node_classes(options), WORDS_NODE_CLASSES)
        by_id = {key: node["inputs"] for key, node in g.items()}
        self.assertEqual(by_id["30"]["unet_name"], "Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8.safetensors")
        self.assertEqual(by_id["AT"]["attention"], "comfy kitchen attention")
        self.assertEqual((by_id["DC"]["steps"], by_id["DC"]["scheduler"], by_id["SD"]["denoise"]), (8, "beta", 0.9))
        self.assertEqual((by_id["163"]["canvas_width"], by_id["163"]["select"], by_id["163"]["X"], by_id["163"]["Y"]),
                         (1024, "closest_to_xy", 816, 371))
        self.assertEqual(by_id["234"]["text"], "man's face")
        refs = {k: v for k, v in by_id["164"].items() if k.startswith(("ref_images.", "ref_audios."))}
        self.assertEqual(set(refs), {"ref_images.ref_image_0", "ref_images.ref_image_1", "ref_images.ref_image_2",
                                     "ref_audios.ref_audio_0"})
        self.assertEqual([by_id[f"P{i}a"]["batch_index"] for i in range(3)], list(WORDS_FACE_FRAMES))
        # the person's own voice = vocals of the part being replaced; audio stream starts from silence
        self.assertEqual((by_id["VT"]["start_index"], by_id["RS"]["volume"], by_id["251"]["value"]), (1.3, -100, 1.0))
        # sound: original background + original voices until 1.3 s + the new voice from 1.05 s (0.25 s overlap, #103)
        self.assertEqual(by_id["v0"]["duration"], 1.3)
        self.assertEqual((by_id["o1"]["start_index"], by_id["om"]["volume"]), (1.3, -100))
        self.assertEqual((by_id["n0"]["duration"], by_id["nm"]["volume"]), (1.05, -100))
        self.assertEqual(by_id["v1"]["start_index"], 1.05)
        total = WORDS_FRAMES / EDIT_FPS
        self.assertAlmostEqual(by_id["v0"]["duration"] + by_id["o1"]["duration"], total, places=3)
        self.assertAlmostEqual(by_id["n0"]["duration"] + by_id["v1"]["duration"], total, places=3)
        self.assertEqual((by_id["vc"]["audio1"], by_id["vc"]["audio2"]), (["vo", 0], ["vn", 0]))
        self.assertEqual((by_id["mx"]["audio1"], by_id["193"]["audio"]), (["so", 1], ["mx", 0]))
        self.assertEqual(by_id["183"]["tile_size"], 512)   # tiled decode (one piece stalled at 1024 in the lab)
        self.assertNotIn("VOSR2Upscale", classes)

    def test_largest_face_without_a_tap_and_every_link_resolves(self):
        g = edit_workflow(words(), "src.mp4", "prefix", 7)
        self.assertEqual(g["163"]["inputs"]["select"], "largest_face")
        for key, node in g.items():
            for name, value in node["inputs"].items():
                if isinstance(value, list) and len(value) == 2 and isinstance(value[0], str):
                    self.assertIn(value[0], g, f"{key}.{name}")

    def test_required_files_and_title(self):
        options = words()
        names = {path.name for path in edit_required_files(options)}
        self.assertTrue({"MelBandRoformer_fp16.safetensors", "sam3.1_multiplex_fp16.safetensors", "face_yolov8m.pt",
                         "h3-realism-people-t2v-i2v-r2v.safetensors"} <= names)
        self.assertTrue(edit_title(options, "").startswith("Change what they say · strength 0.9 · 1632x928 · 5 s"))


class ChangeWordsApiTests(ApiBase):
    def fake_ffmpeg(self, command, **_):
        Path(command[-1]).write_bytes(b"prepared")
        return subprocess.CompletedProcess(command, 0, "", "")

    def edit(self, data):
        return self.client.post("/api/edit", data=data, headers={"X-CSRF-Token": self.token})

    def test_queues_with_the_line_and_the_face_point(self):
        self.add_job("src")
        with patch("backend.main.probe_video", return_value=dict(WIDE)), \
                patch("backend.main.subprocess.run", side_effect=self.fake_ffmpeg):
            response = self.edit({"source_job_id": "src", "task": "words", "line": LINE, "line_start": "1.3",
                                  "who": WHO, "person": "man", "strength": "0.7", "face_x": "0.5", "face_y": "0.4"})
        self.assertEqual(response.status_code, 200, response.text)
        with connect() as db:
            row = dict(db.execute("SELECT * FROM jobs WHERE id=?", (response.json()["created"][0],)).fetchone())
        options = json.loads(row["post_options_json"])
        self.assertEqual((row["engine"], row["mode"], row["workflow_variant"], row["width"], row["height"]),
                         ("post", "edit", "h3edit", 1632, 928))
        self.assertEqual((options["task"], options["words"]["strength"], options["words"]["face_point"]),
                         ("words", "0.7", [0.5, 0.4]))
        self.assertTrue(row["prompt"].startswith("Change what they say · strength 0.7"))

    def test_refusal_says_why_and_leaves_no_files(self):
        self.add_job("src")
        with patch("backend.main.probe_video", return_value={**WIDE, "audio": False}), \
                patch("backend.main.subprocess.run", side_effect=self.fake_ffmpeg):
            response = self.edit({"source_job_id": "src", "task": "words", "line": LINE, "line_start": "1.3",
                                  "who": WHO, "person": "man", "strength": "0.9"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("no sound", response.json()["detail"])
        self.assertEqual(list(self.input.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
