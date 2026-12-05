"""Tests for tools/ingest_inbox.py (the design screenshot catalog merger)."""
import json
import shutil
import sys
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ingest_inbox as ingest


def write_batch(folder, name, designs, game="shapez"):
    payload = {"schema_version": "1.0", "game": game, "designs": designs}
    path = Path(folder) / name
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


class IngestTestCase(unittest.TestCase):
    # tempfile is unusable under the DSH Windows sandbox (mkdir inside the host temp
    # directory is denied), so fixtures live under the repo's own .scratch directory.
    def setUp(self):
        base = Path(__file__).resolve().parents[2] / ".scratch"
        base.mkdir(parents=True, exist_ok=True)
        self.dir = base / ("inbox-fixture-" + uuid.uuid4().hex[:8])
        self.dir.mkdir(parents=True, exist_ok=False)
        self.addCleanup(shutil.rmtree, self.dir, True)

    @property
    def tmp(self):
        class _Dir:
            name = str(self.dir)
        return _Dir()

    def test_merge_sorts_by_category_and_computes_tiles(self):
        write_batch(self.tmp.name, "b1.json", [
            {"id": "002", "file": "b.png", "category": "stacker", "size": {"width": 6, "height": 2}},
            {"id": "001", "file": "a.png", "category": "mixer", "size": {"width": 5, "height": 2}},
        ])
        batches = ingest.load_batches(Path(self.tmp.name))
        rows = ingest.merge(batches)
        self.assertEqual([row["id"] for row in rows], ["001", "002"])
        self.assertEqual(rows[1]["tiles"], 12)
        self.assertFalse(rows[1]["is_duplicate"])

    def test_duplicate_marker_survives_the_merge(self):
        write_batch(self.tmp.name, "b1.json", [
            {"id": "001", "file": "a.png", "category": "mixer", "size": {"width": 5, "height": 2}},
        ])
        write_batch(self.tmp.name, "b2.json", [
            {"id": "001-2", "file": "a_2.png", "duplicate_of": "a.png",
             "category": "mixer", "size": {"width": 5, "height": 2}},
        ])
        rows = ingest.merge(ingest.load_batches(Path(self.tmp.name)))
        self.assertTrue([row for row in rows if row["id"] == "001-2"][0]["is_duplicate"])

    def test_validation_reports_missing_fields_and_duplicate_ids(self):
        write_batch(self.tmp.name, "b1.json", [
            {"id": "000", "category": "mixer", "size": {"width": 5, "height": 2}},
            {"id": "001", "file": "a.png", "category": "mixer", "size": {"width": 5, "height": 2}},
            {"id": "001", "file": "b.png", "category": "mixer", "size": {"width": 5, "height": 2}},
        ])
        problems = ingest.validate(ingest.load_batches(Path(self.tmp.name)))
        self.assertTrue(any("missing" in problem for problem in problems))
        self.assertTrue(any("already defined" in problem for problem in problems))

    def test_clean_batches_produce_no_problems(self):
        write_batch(self.tmp.name, "b1.json", [
            {"id": "001", "file": "a.png", "category": "mixer", "size": {"width": 5, "height": 2}},
        ])
        self.assertEqual(ingest.validate(ingest.load_batches(Path(self.tmp.name))), [])


if __name__ == "__main__":
    unittest.main()
