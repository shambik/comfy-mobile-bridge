"""Issue #98: find results by job ID, output file name or words, across the whole job table."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import backend.db as db_module
from backend.db import find_terms
from backend.main import app, worker


class FindTermsTests(unittest.TestCase):
    def test_ids_file_names_and_words(self):
        ids, words = find_terms("b2b42b20, h3_bridge_36b96028019540ceb58252f89ca830c9_00001_.mp4 embroidered forest")
        self.assertEqual(ids, ["b2b42b20", "36b96028019540ceb58252f89ca830c9"])
        self.assertEqual(words, ["embroidered", "forest"])

    def test_hex_words_without_digits_stay_words(self):
        # "dabce" and "facade" are hex letters only: treat them as words, not IDs.
        self.assertEqual(find_terms("dabce facade"), ([], ["dabce", "facade"]))

    def test_short_or_quoted_tokens(self):
        self.assertEqual(find_terms("`02d08506` 3d76"), (["02d08506"], ["3d76"]))
        self.assertEqual(find_terms("   "), ([], []))


class FindApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="h3-find-test-")
        self.path = Path(self.temp.name) / "jobs.sqlite3"
        self.original_path = db_module.DB_PATH
        db_module.DB_PATH = self.path
        db_module.init_db()
        self.notify_patch = patch.object(worker, "notify")
        self.notify_patch.start()
        self.client = TestClient(app)
        self.token = self.client.get("/api/session").json()["csrf_token"]
        self.ids = []
        for prompt in ("A calm cinematic forest", "A singer in an embroidered jacket", "100% real_test forest"):
            response = self.client.post("/api/jobs", data={"prompt": prompt, "mode": "text", "duration": "5",
                                                          "engine": "turbo", "steps": "4", "resolution": "512x288"},
                                        headers={"X-CSRF-Token": self.token})
            self.assertEqual(response.status_code, 200)
            self.ids.append(response.json()["created"][0])
        connection = sqlite3.connect(self.path)
        try:
            connection.execute("UPDATE jobs SET status='completed', finished_at=created_at")
            connection.commit()
        finally:
            connection.close()

    def tearDown(self):
        self.client.close()
        self.notify_patch.stop()
        db_module.DB_PATH = self.original_path
        self.temp.cleanup()

    def find(self, text):
        response = self.client.get("/api/jobs", params={"find": text, "include_library": "false",
                                                        "include_sequences": "false"})
        self.assertEqual(response.status_code, 200)
        return [job["id"] for job in response.json()["jobs"]]

    def test_finds_by_id_prefix_beyond_the_loaded_page(self):
        # ?limit=1 would show one job; the search still finds any of them by its 8-character prefix.
        prefixes = " ".join(job_id[:8] for job_id in self.ids[:2])
        self.assertEqual(set(self.find(prefixes)), set(self.ids[:2]))

    def test_finds_by_output_file_name(self):
        self.assertEqual(self.find(f"h3_bridge_{self.ids[1]}_00001_.mp4"), [self.ids[1]])

    def test_words_must_all_match(self):
        self.assertEqual(self.find("embroidered singer"), [self.ids[1]])
        self.assertEqual(set(self.find("forest")), {self.ids[0], self.ids[2]})
        self.assertEqual(self.find("embroidered forest"), [])

    def test_like_wildcards_are_literal(self):
        self.assertEqual(self.find("100%"), [self.ids[2]])
        self.assertEqual(self.find("real_test"), [self.ids[2]])
        self.assertEqual(self.find("_"), [self.ids[2]])

    def test_empty_search_finds_nothing(self):
        self.assertEqual(self.find("  "), [])


if __name__ == "__main__":
    unittest.main()
