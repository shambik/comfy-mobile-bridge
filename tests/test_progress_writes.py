import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import backend.db as db_module
from backend.main import app, worker


class LateProgressWriteTests(unittest.TestCase):
    """Issue #117: a late ComfyUI progress event must not reopen a job the worker has moved on."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="h3-progress-test-")
        self.path = Path(self.temp.name) / "jobs.sqlite3"
        self.original_path = db_module.DB_PATH
        db_module.DB_PATH = self.path
        db_module.init_db()
        self.notify_patch = patch.object(worker, "notify")
        self.notify_patch.start()
        self.client = TestClient(app)
        token = self.client.get("/api/session").json()["csrf_token"]
        response = self.client.post("/api/jobs", data={"prompt": "A calm street at night", "mode": "text", "duration": "5",
                                                      "engine": "turbo", "steps": "4", "resolution": "512x288"},
                                    headers={"X-CSRF-Token": token})
        self.assertEqual(response.status_code, 200)
        self.job_id = response.json()["created"][0]

    def tearDown(self):
        self.client.close()
        self.notify_patch.stop()
        db_module.DB_PATH = self.original_path
        self.temp.cleanup()

    def set_status(self, status):
        connection = sqlite3.connect(self.path)
        try:
            connection.execute("UPDATE jobs SET status=?, phase=? WHERE id=?", (status, status, self.job_id))
            connection.commit()
        finally:
            connection.close()

    def test_progress_is_written_while_the_job_runs(self):
        for status in ("starting", "running"):
            self.set_status(status)
            self.assertTrue(db_module.update_running_job(self.job_id, status="running", phase="sampling",
                                                         progress=0.5, step=4, total_steps=8))
            job = db_module.get_job(self.job_id)
            self.assertEqual((job["status"], job["phase"], job["step"]), ("running", "sampling", 4))

    def test_late_event_cannot_reopen_a_finished_job(self):
        for status in ("verifying", "completed", "failed", "canceled", "queued"):
            self.set_status(status)
            self.assertFalse(db_module.update_running_job(self.job_id, status="running", phase="processing", progress=1))
            job = db_module.get_job(self.job_id)
            self.assertEqual((job["status"], job["phase"]), (status, status))


if __name__ == "__main__":
    unittest.main()
