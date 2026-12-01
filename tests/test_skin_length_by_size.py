"""Issue #97: single Singularity jobs run longer at lower sizes (7 s at 1.5 MP, 10 s at 1 MP, 15 s at 0.8 MP), and jobs
over 7 s get the memory nodes the long-take parts of that length were measured with."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import backend.db as db_module
from backend.generation import SKIN_MAX_SECONDS, SKIN_SIZES, single_job_needs_memory_nodes


class LengthBySizeRuleTests(unittest.TestCase):
    def test_measured_lengths(self):
        self.assertEqual(SKIN_MAX_SECONDS, {1.5: 7.0, 1.0: 10.0, 0.8: 15.0})
        self.assertEqual(set(SKIN_MAX_SECONDS), set(SKIN_SIZES))

    def test_memory_nodes_over_7_s_only(self):
        self.assertFalse(single_job_needs_memory_nodes(False, 1, 7))
        self.assertTrue(single_job_needs_memory_nodes(False, 1, 7.5))
        self.assertTrue(single_job_needs_memory_nodes(False, 1, 15))
        self.assertFalse(single_job_needs_memory_nodes(True, 1, 10))    # Pika stays at 2-7 s
        self.assertFalse(single_job_needs_memory_nodes(False, 3, 30))   # long takes add them per part (issue #84)


class LengthBySizeApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="h3-97-")
        self.path = Path(self.temp.name) / "jobs.sqlite3"
        self.original = db_module.DB_PATH
        db_module.DB_PATH = self.path
        db_module.init_db()
        from backend.main import app, worker
        self.notify = patch.object(worker, "notify")
        self.notify.start()
        self.client = TestClient(app)
        self.token = self.client.get("/api/session").json()["csrf_token"]

    def tearDown(self):
        self.notify.stop()
        db_module.DB_PATH = self.original
        self.temp.cleanup()

    def post(self, megapixels, duration):
        data = {"prompt": "A man sings to the camera in a fabric forest.", "mode": "text", "engine": "singularity",
                "workflow_variant": "skin_god", "steps": "8", "attention_mode": "int8", "aspect_ratio": "16:9",
                "megapixels": str(megapixels), "duration": str(duration)}
        with patch("backend.main.singularity_ready", return_value=True):
            return self.client.post("/api/jobs", data=data, headers={"X-CSRF-Token": self.token})

    def test_lengths_per_size(self):
        accepted = [(1.5, 7), (1.0, 10), (0.8, 15), (0.8, 5), (1.0, 2)]
        refused = [(1.5, 7.5), (1.0, 10.5), (0.8, 15.5), (1.0, 1.5)]
        for megapixels, duration in accepted:
            response = self.post(megapixels, duration)
            self.assertEqual(response.status_code, 200, f"{megapixels} MP {duration} s: {response.text}")
        for megapixels, duration in refused:
            response = self.post(megapixels, duration)
            self.assertEqual(response.status_code, 400, f"{megapixels} MP {duration} s should be refused")
            self.assertIn("7 s at 1.5 MP, 10 s at 1 MP, 15 s at 0.8 MP", response.text)
        connection = sqlite3.connect(self.path)
        try:
            rows = connection.execute("SELECT width, height, duration FROM jobs ORDER BY position").fetchall()
        finally:
            connection.close()
        self.assertEqual(rows, [(1632, 928, 7.0), (1344, 768, 10.0), (1184, 672, 15.0), (1184, 672, 5.0),
                                (1344, 768, 2.0)])


if __name__ == "__main__":
    unittest.main()
