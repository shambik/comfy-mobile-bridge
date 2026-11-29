"""Issue #86: small reference pictures (face crops, layout picture) and RAM-aware long-take batches."""
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from backend.generation import normalize_skin_options
from backend.reference_prep import (ROLE_AREA, add_layout_sentence, crop_box, layout_sentence, prepare_reference,
                                    scaled_size)
from backend.workflows import (LONG_TAKE_RAM_LIMIT_MIB, LONG_TAKE_PART_SECONDS, long_take_batch_last, long_take_batches,
                               long_take_parts, long_take_rest_after, long_take_workflow, singularity_workflow)


class ReferencePrepTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="h3-refs-")
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def sheet(self, size=(1344, 768)):
        path = self.root / "sheet.png"
        image = Image.new("RGB", size, (20, 20, 20))
        image.paste((200, 50, 50), (100, 100, 400, 500))  # the "face view" the user marks
        image.save(path)
        return path

    def test_face_crop_is_the_marked_area_at_about_0_3_mp(self):
        crop = [100 / 1344, 100 / 768, 300 / 1344, 400 / 768]
        path, size = prepare_reference(self.sheet(), "face", crop, self.root / "out")
        self.assertEqual(size, (300, 400))  # 0.12 MP: smaller than the target, so never scaled up
        with Image.open(path) as image:
            self.assertEqual(image.getpixel((150, 200)), (200, 50, 50))  # only the marked area
        big, big_size = prepare_reference(self.sheet((3000, 3000)), "face", None, self.root / "out")
        self.assertLessEqual(big_size[0] * big_size[1], ROLE_AREA["face"])
        self.assertEqual((big_size[0] % 2, big_size[1] % 2), (0, 0))
        self.assertTrue(big.name.startswith("ref_face_"))

    def test_layout_is_scaled_to_the_lab_still_and_full_is_left_alone(self):
        _, size = prepare_reference(self.sheet((1920, 1080)), "layout", None, self.root / "out")
        self.assertLessEqual(size[0] * size[1], ROLE_AREA["layout"])
        self.assertAlmostEqual(size[0] / size[1], 16 / 9, delta=0.02)
        _, full = prepare_reference(self.sheet((1920, 1080)), "full", [0, 0, 0.5, 1], self.root / "out")
        self.assertEqual(full, (960, 1080))  # a crop on a full picture: cropped, not scaled

    def test_crop_and_scale_helpers(self):
        self.assertEqual(crop_box(1000, 500, None), (0, 0, 1000, 500))
        self.assertEqual(crop_box(1000, 500, [0.1, 0.2, 0.5, 0.5]), (100, 100, 600, 350))
        with self.assertRaises(ValueError):
            crop_box(1000, 500, [0, 0, 0.01, 0.5])  # under 32 px wide
        self.assertEqual(scaled_size(400, 300, 300_000), (400, 300))
        width, height = scaled_size(2000, 1000, 300_000)
        self.assertLessEqual(width * height, 300_000)
        with self.assertRaises(ValueError):
            prepare_reference(self.sheet(), "portrait", None, self.root)

    def test_layout_sentence_goes_into_subject_definitions_once(self):
        structured = ("r34l1sm\n\nsubject_definitions:\n<Subject 1> is the man from <Picture 1>.\n\n"
                      "summary:\nThey talk.")
        added = add_layout_sentence(structured, 3)
        self.assertIn("<Picture 1>.\n" + layout_sentence(3) + "\n\nsummary:", added)
        self.assertEqual(add_layout_sentence(added, 3), added)  # already names <Picture 3>
        self.assertEqual(add_layout_sentence("A café scene.", 2), layout_sentence(2) + "\n\nA café scene.")
        named = "Keep the room as in <Picture 2>."
        self.assertEqual(add_layout_sentence(named, 2), named)

    def test_options_validate_roles_and_areas(self):
        options = normalize_skin_options(json.dumps({"ref_roles": ["face", "face", "layout"],
                                                     "ref_crops": [[0.1, 0.1, 0.3, 0.4], None, None]}))
        self.assertEqual(options["ref_roles"], ["face", "face", "layout"])
        self.assertEqual(options["ref_crops"][0], [0.1, 0.1, 0.3, 0.4])
        self.assertEqual(normalize_skin_options(None)["ref_roles"], ())
        self.assertEqual(normalize_skin_options("{}")["ref_roles"], [])
        for bad in ({"ref_roles": ["portrait"]}, {"ref_roles": ["layout", "layout"]},
                    {"ref_roles": ["face"], "ref_crops": [None, None]}, {"ref_roles": ["face"], "ref_crops": [[0.8, 0, 0.5, 1]]},
                    {"ref_roles": ["face"], "ref_crops": [[0, 0, 0, 1]]}, {"ref_roles": "face"}):
            with self.subTest(bad), self.assertRaises(ValueError):
                normalize_skin_options(json.dumps(bad))


class RamAwareBatchTests(unittest.TestCase):
    PROMPT = "\n---\n".join(f"r34l1sm\n\nsummary:\npart {n}" for n in range(1, 10))

    def build(self):
        parts = long_take_parts(self.PROMPT)
        base = singularity_workflow(self.PROMPT, LONG_TAKE_PART_SECONDS, 7, "h3_bridge_x", "skin_god", 1344, 768,
                                    ["ref.png"], mode="reference", steps=8)
        return long_take_workflow(base, parts, 7, 8, 1344, 768, "bridge_x", part_seconds=7)

    def test_a_heavy_batch_makes_the_rest_two_parts_per_batch(self):
        graph = self.build()
        batches = long_take_batches(graph, 9, "h3_bridge_x")
        self.assertEqual([long_take_batch_last(b) for b in batches], [3, 6, 9])
        self.assertIsNone(long_take_rest_after(graph, batches, 0, LONG_TAKE_RAM_LIMIT_MIB - 1, 9, "h3_bridge_x"))
        rest = long_take_rest_after(graph, batches, 0, LONG_TAKE_RAM_LIMIT_MIB, 9, "h3_bridge_x")
        self.assertEqual([b["303"]["inputs"]["scene_range"] for b in rest], ["4:5", "6:7", "8:9"])
        self.assertEqual([b["311"]["inputs"]["delete_checkpoints_after_assembly"] for b in rest], [False, False, True])
        saves = [[n["inputs"]["filename_prefix"] for n in b.values() if n["class_type"] == "SaveVideo"] for b in rest]
        self.assertEqual(saves, [["h3_bridge_x_batch2"], ["h3_bridge_x_batch3"], ["h3_bridge_x"]])
        # after the last batch, or when 2-part batches would not be smaller, nothing changes
        self.assertIsNone(long_take_rest_after(graph, batches, 2, 60_000, 9, "h3_bridge_x"))
        four = long_take_batches(graph, 4, "h3_bridge_x")  # 1:3, then 4:4 alone
        self.assertIsNone(long_take_rest_after(graph, four, 0, 60_000, 4, "h3_bridge_x"))


if __name__ == "__main__":
    unittest.main()
