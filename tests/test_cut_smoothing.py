"""Issue #43: cut-aware smoothing (RIFE/FILM never blend across a hard cut), and issue #93's stored options."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_post_process import ApiBase  # noqa: E402  (the post-process API fixture)

from backend.post_process import (CUT_CHECK_FAILED, chunk_join_command, chunk_keep, chunk_plan, detect_cuts,
                                  find_cuts, note_cut_check, plan_post_process, smoothing_cuts)

TAKE = {"width": 1632, "height": 928, "fps": 24.0, "frames": 653, "duration": 27.208, "audio": True}
TAKE_CUTS = [175, 350]   # the app's cut-back take of 2026-11-30 (wide -> close-up -> back -> continue)


def signals(frames: int, cuts: dict[int, tuple[float, float]]) -> tuple[list[float], list[float]]:
    """Scene scores and PSNR for a clip with these (scene, PSNR) values at the given frames, calm elsewhere."""
    scores, psnr = [0.0] + [0.01] * (frames - 1), [40.0] * frames
    for frame, (scene, value) in cuts.items():
        scores[frame], psnr[frame - 1] = scene, value
    return scores, psnr


class FindCutsTests(unittest.TestCase):
    def test_the_measured_rule(self):
        # issue #43's table: cuts 0.24-0.50 / 10.8-13.8; no-cut fast moves 0.01-0.07 / 17.6-24.7
        self.assertEqual(find_cuts(*signals(124, {65: (0.38, 12.7)})), [65])
        self.assertEqual(find_cuts(*signals(124, {85: (0.50, 10.8)})), [85])
        self.assertEqual(find_cuts(*signals(124, {38: (0.06, 17.6), 31: (0.07, 20.3)})), [])
        self.assertEqual(find_cuts(*signals(124, {50: (0.30, 15.5)})), [], "both signals must agree")
        self.assertEqual(find_cuts(*signals(124, {50: (0.19, 10.0)})), [])

    def test_fast_motion_jumping_every_four_frames_is_not_a_cut(self):
        # the sweep's false runs: the VAE's 4-frame steps on a sprint (lab 9ca374d1), then a real cut at 61
        run = {frame: (0.27, 13.5) for frame in range(20, 45, 4)}
        self.assertEqual(find_cuts(*signals(124, {**run, 61: (0.37, 9.8)})), [61])
        self.assertEqual(find_cuts(*signals(124, {41: (0.48, 9.0), 42: (0.25, 12.2)})), [])

    def test_no_shot_shorter_than_four_frames_at_the_ends(self):
        self.assertEqual(find_cuts(*signals(124, {2: (0.5, 10.0), 122: (0.5, 10.0)})), [])

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
    def test_detects_a_real_cut_in_a_video(self):
        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "cut.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=2",
                            "-f", "lavfi", "-i", "mandelbrot=s=320x180:r=24", "-filter_complex",
                            "[1:v]trim=end_frame=48,setpts=PTS-STARTPTS[b];[0:v][b]concat=n=2:v=1[v]", "-map", "[v]",
                            "-r", "24", "-pix_fmt", "yuv420p", str(clip)], check=True)
            self.assertEqual(detect_cuts(clip), [48])
            self.assertEqual(smoothing_cuts(clip, "interpolate", "rife"), [48])
            self.assertEqual(smoothing_cuts(clip, "interpolate", "fsr3"), [48])   # FSR 3 ghosts at a cut too
            self.assertEqual(smoothing_cuts(clip, "upscale", "gan"), [])
            broken = Path(folder) / "broken.mp4"
            broken.write_bytes(b"not a video")
            self.assertIsNone(smoothing_cuts(broken, "interpolate", "rife"))
        self.assertEqual(note_cut_check({}, None)["warnings"], [CUT_CHECK_FAILED])
        self.assertNotIn("warnings", note_cut_check({}, []))


class CutPlanTests(unittest.TestCase):
    def test_every_shot_is_smoothed_on_its_own(self):
        chunks = chunk_plan("rife", "interpolate", 653, 1632, 928, cuts=TAKE_CUTS)
        self.assertEqual([(c["start"], c["count"], c["borrow"], c.get("cut", False)) for c in chunks],
                         [(0, 175, False, True), (175, 175, False, True),
                          (350, 152, True, False), (502, 151, False, False)])   # 303 frames > one 1632x928 run
        self.assertEqual(chunk_plan("rife", "interpolate", 124, 1632, 928), [])   # a 5 s shot, no cut: one run
        self.assertEqual(len(chunk_plan("rife", "interpolate", 124, 1632, 928, cuts=[65])), 2)

    def test_frame_count_and_sound_stay_as_one_run(self):
        options = plan_post_process(TAKE, "interpolate", "rife", cuts=TAKE_CUTS)
        self.assertEqual(options["cuts"], TAKE_CUTS)
        self.assertEqual(options["frames"], 2 * 653 - 1)
        self.assertEqual(sum(chunk_keep(options, c) for c in options["chunks"]), options["frames"])
        film = plan_post_process(TAKE, "interpolate", "film", cuts=TAKE_CUTS)
        self.assertEqual(sum(chunk_keep(film, c) for c in film["chunks"]), film["frames"])

    def test_long_shots_still_chunk_inside_the_shot(self):
        long = {**TAKE, "width": 2560, "height": 1440, "frames": 1300, "duration": 54.2}
        options = plan_post_process(long, "interpolate", "rife", cuts=[700])
        chunks = options["chunks"]
        self.assertTrue(all(c["start"] + c["count"] <= 700 or c["start"] >= 700 for c in chunks))
        self.assertEqual([c for c in chunks if c.get("cut")], [c for c in chunks if c["start"] + c["count"] == 700])
        self.assertTrue(all(c["borrow"] for c in chunks if not c.get("cut") and c["start"] + c["count"] < 1300))
        self.assertEqual(sum(chunk_keep(options, c) for c in chunks), options["frames"])

    def test_60_and_120_fps(self):
        options = plan_post_process(TAKE, "interpolate", "rife", fps_target=120, cuts=TAKE_CUTS)
        self.assertEqual(options["cuts"], TAKE_CUTS)
        self.assertTrue(any(c.get("cut") for c in options["chunks"]))
        self.assertEqual(sum(chunk_keep(options, c) for c in options["chunks"]), (653 - 1) * 5 + 1)

    def test_fsr3_runs_once_per_shot_and_holds_the_cut_by_itself(self):
        self.assertNotIn("chunks", plan_post_process(TAKE, "interpolate", "fsr3"))     # no cut: one run, any length
        options = plan_post_process(TAKE, "interpolate", "fsr3", cuts=TAKE_CUTS)
        self.assertEqual([(c["start"], c["count"], c["borrow"], c.get("cut", False)) for c in options["chunks"]],
                         [(0, 175, False, True), (175, 175, False, True), (350, 303, False, False)])
        self.assertEqual(sum(chunk_keep(options, c) for c in options["chunks"]), options["frames"])   # 2N
        command = ";".join(chunk_join_command(options, [Path(f"c{i}.mp4") for i in range(3)], Path("s.mp4"),
                                              Path("o.mp4")))
        self.assertNotIn("tpad", command)   # its own last frame is already a copy of the shot's last frame

    def test_other_methods_ignore_cuts(self):
        upscale = plan_post_process(TAKE, "upscale", "lanczos", long_side=2560, cuts=TAKE_CUTS)
        self.assertNotIn("cuts", upscale)
        self.assertFalse(any(c.get("cut") for c in upscale.get("chunks", [])))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_join_holds_the_last_frame_of_a_shot(self):
        options = plan_post_process({**TAKE, "frames": 30, "duration": 1.25, "width": 64, "height": 112},
                                    "interpolate", "rife", cuts=[12])
        self.assertEqual([(c["count"], c.get("cut", False)) for c in options["chunks"]], [(12, True), (18, False)])
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = folder / "source.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=64x112:r=24:d=1.25", "-f",
                            "lavfi", "-i", "sine=d=1.25", "-shortest", "-pix_fmt", "yuv420p", str(source)], check=True)
            parts = []
            for i, (chunk, colour) in enumerate(zip(options["chunks"], ("red", "blue"))):   # RIFE: 2n-1 per shot
                parts.append(folder / f"c{i}.mp4")
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color={colour}:s=64x112:r=48",
                                "-frames:v", str(2 * chunk["count"] - 1), "-pix_fmt", "yuv420p", str(parts[-1])],
                               check=True)
            out = folder / "out.mp4"
            command = chunk_join_command(options, parts, source, out)
            self.assertIn("[0:v]tpad=stop_mode=clone:stop=1,trim=start_frame=0:end_frame=24", ";".join(command))
            subprocess.run(command, check=True)
            frames = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v",
                                     "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(out)],
                                    capture_output=True, text=True).stdout.strip()
            # frame 23 (the held one) is still red: the first 24 frames are shot 1, then blue
            colours = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-vf",
                                      "select='between(n,22,25)',scale=1:1,format=rgb24", "-fps_mode", "passthrough",
                                      "-f", "rawvideo", "-"], capture_output=True).stdout
        self.assertEqual(frames, str(2 * 30 - 1))
        reds = [colours[i] > colours[i + 2] for i in range(0, len(colours), 3)]
        self.assertEqual(reds, [True, True, False, False])


class CutApiTests(ApiBase):
    def test_the_api_finds_cuts_before_queueing(self):
        api = self
        if True:
            api.add_job("src")
            with patch("backend.main.smoothing_cuts", return_value=[60]) as found:
                response = api.post("src", {"operation": "interpolate", "method": "rife"})
            self.assertEqual(response.status_code, 200, response.text)
            found.assert_called_once()
            job = next(j for j in api.client.get("/api/jobs").json()["jobs"] if j["id"] == response.json()["created"][0])
            self.assertEqual(job["post_options"]["cuts"], [60])
            self.assertEqual([c.get("cut", False) for c in job["post_options"]["chunks"]], [True, False])
            unread = api.post("src", {"operation": "interpolate", "method": "rife"})   # fake bytes: check fails
            job = next(j for j in api.client.get("/api/jobs").json()["jobs"] if j["id"] == unread.json()["created"][0])
            self.assertEqual(job["post_options"].get("warnings"), [CUT_CHECK_FAILED])
            self.assertNotIn("cuts", job["post_options"])


if __name__ == "__main__":
    unittest.main()
