import asyncio
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.post_process import source_sound_commands
from backend.video_edit import H3_EDIT
from backend.worker import QueueWorker, post_saved_without_sound

HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def streams(path: Path) -> list[dict]:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,nb_frames",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)["streams"]


class PostSoundTests(unittest.TestCase):
    """Issue #119: post graphs save the picture alone; the bridge copies the source's sound back, so ComfyUI's AAC
    encoder (which aborts on some quiet stereo sound) never runs on it."""

    def test_which_jobs_get_the_source_sound_back(self):
        self.assertTrue(post_saved_without_sound({"method": "rife", "audio": True}))
        self.assertTrue(post_saved_without_sound({"method": "h3detail", "audio": True}))
        self.assertTrue(post_saved_without_sound({"method": H3_EDIT, "task": "motion", "audio": True}))
        self.assertFalse(post_saved_without_sound({"method": "rife", "audio": False}))
        # Change what they say mixes a new voice inside its graph and keeps that sound
        self.assertFalse(post_saved_without_sound({"method": H3_EDIT, "task": "words", "audio": True}))

    def test_the_sound_is_copied_before_any_encode_is_tried(self):
        attempts = source_sound_commands(Path("v.mp4"), Path("s.mp4"), Path("o.mp4"), 5.0)
        self.assertEqual([a[a.index("-c:a") + 1] for a in attempts], ["copy", "aac", "aac"])
        self.assertIn("fast", attempts[2])
        for attempt in attempts:
            self.assertEqual(attempt[attempt.index("-c:v") + 1], "copy")   # the picture is never re-encoded
            self.assertEqual(attempt[attempt.index("-t") + 1], "5.000000")

    def make_clips(self, temp: Path, sound_codec: str, container: str):
        video, source = temp / "picture.mp4", temp / f"source.{container}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=64x64:rate=24",
                        "-frames:v", "24", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=64x64:rate=24",
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=32000", "-ac", "2", "-t", "1.5",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", sound_codec, str(source)], check=True)
        return video, source

    @unittest.skipUnless(HAS_FFMPEG, "needs FFmpeg")
    def test_restore_copies_the_source_sound(self):
        with tempfile.TemporaryDirectory(prefix="h3-post-sound-") as temp:
            video, source = self.make_clips(Path(temp), "aac", "mp4")
            asyncio.run(QueueWorker._restore_source_sound(video, source))
            kinds = {s["codec_type"]: s for s in streams(video)}
            self.assertEqual(kinds["video"]["nb_frames"], "24")
            self.assertEqual(kinds["audio"]["codec_name"], "aac")
            self.assertFalse(any(Path(temp).glob("*_sound_part.mp4")))

    @unittest.skipUnless(HAS_FFMPEG, "needs FFmpeg")
    def test_restore_encodes_when_the_sound_cannot_be_copied(self):
        with tempfile.TemporaryDirectory(prefix="h3-post-sound-") as temp:
            video, source = self.make_clips(Path(temp), "pcm_u8", "mkv")   # MP4 cannot hold it as it is
            asyncio.run(QueueWorker._restore_source_sound(video, source))
            kinds = {s["codec_type"]: s for s in streams(video)}
            self.assertEqual(kinds["video"]["nb_frames"], "24")
            self.assertEqual(kinds["audio"]["codec_name"], "aac")   # the 320k re-encode


if __name__ == "__main__":
    unittest.main()
