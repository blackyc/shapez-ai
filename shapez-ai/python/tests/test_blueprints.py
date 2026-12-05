import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from planner.blueprints import Blueprint, compare_blueprint
from planner.router import footprint_tiles


ENTITIES = [
    {"building": "miner", "x": 10, "y": 10, "rotation": 0},
    {"building": "belt", "x": 10, "y": 9, "rotation": 0},
    {"building": "cutter", "x": 10, "y": 8, "rotation": 0},
    {"building": "belt", "x": 10, "y": 7, "rotation": 0},
]


class TestBlueprintCapture(unittest.TestCase):
    def test_capture_is_region_relative(self):
        bp = Blueprint.capture("line", ENTITIES)
        self.assertEqual(bp.origin, (10, 7))
        self.assertEqual(len(bp.entities), 4)
        self.assertEqual(
            sorted((e["x"], e["y"]) for e in bp.entities),
            [(0, 0), (0, 1), (0, 2), (0, 3)],
        )

    def test_capture_around_radius(self):
        bp = Blueprint.capture_around("near", ENTITIES, (10, 9), radius=1)
        self.assertEqual(sorted(e["building"] for e in bp.entities),
                         ["belt", "cutter", "miner"])
        self.assertEqual(
            sorted(e["building"] for e in Blueprint.capture_around("all", ENTITIES, (10, 9), radius=99).entities),
            ["belt", "belt", "cutter", "miner"],
        )


class TestBlueprintExcludesHub(unittest.TestCase):
    def test_hub_is_dropped_from_capture(self):
        entities = ENTITIES + [
            {"building": "SkHubBuilding", "x": 0, "y": 0, "rotation": 0},
            {"building": "hub", "x": 40, "y": 40, "rotation": 0},
        ]
        bp = Blueprint.capture("line", entities)
        self.assertEqual(len(bp.entities), len(ENTITIES))
        self.assertNotIn("SkHubBuilding", {e["building"] for e in bp.entities})

    def test_capture_around_keeps_map_buildings_out(self):
        entities = ENTITIES + [{"building": "SkHubBuilding", "x": 10, "y": 6, "rotation": 0}]
        bp = Blueprint.capture_around("near", entities, (10, 8), radius=3)
        self.assertNotIn("SkHubBuilding", {e["building"] for e in bp.entities})

    def test_exclude_can_be_widened(self):
        bp = Blueprint.capture("line", ENTITIES, exclude=("miner",))
        self.assertEqual(sorted(e["building"] for e in bp.entities),
                         ["belt", "belt", "cutter"])


class TestBlueprintPaste(unittest.TestCase):
    def setUp(self):
        self.bp = Blueprint.capture("line", ENTITIES)

    def test_paste_offsets_every_entity(self):
        specs = self.bp.to_specs((100, 100))
        self.assertEqual(len(specs), 4)
        self.assertEqual(sorted((s.x, s.y) for s in specs),
                         [(100, 100), (100, 101), (100, 102), (100, 103)])

    def test_rotate_90_is_normalised_and_turns_rotations(self):
        rotated = self.bp.transformed(rotate=90)
        self.assertEqual(min(e["x"] for e in rotated.entities), 0)
        self.assertEqual(min(e["y"] for e in rotated.entities), 0)
        belt = [e for e in rotated.entities if e["building"] == "belt"][0]
        self.assertEqual(belt["rotation"], 90)

    def test_compare_detects_missing_and_wrong_rotation(self):
        specs = self.bp.to_specs((0, 0))
        pasted = [s.model_dump() for s in specs]
        self.assertTrue(compare_blueprint(self.bp, pasted)["ok"])
        broken = [e for e in pasted if e["building"] != "cutter"]
        report = compare_blueprint(self.bp, broken)
        self.assertFalse(report["ok"])
        self.assertTrue(any("cutter" in m for m in report["missing"]))
        turned = [dict(e) for e in pasted]
        turned[0]["rotation"] = (int(turned[0]["rotation"]) + 90) % 360
        report2 = compare_blueprint(self.bp, turned)
        self.assertTrue(any("rotation" in m for m in report2["mismatched"]))

    def test_save_and_load_round_trip(self):
        base = Path(__file__).resolve().parents[3] / ".scratch" / "bp-test"
        path = self.bp.save(base)
        loaded = Blueprint.load("line", base)
        self.assertEqual(loaded.to_dict()["entities"], self.bp.to_dict()["entities"])
        path.unlink()

    def test_tiles_cover_multicell_footprints(self):
        tiles = self.bp.tiles((0, 0))
        # The cutter was captured at relative (0, 1): its footprint spans two tiles.
        cutter_tiles = footprint_tiles("cutter", 0, 1, 0, None)
        self.assertTrue(cutter_tiles.issubset(set(tiles)))


if __name__ == "__main__":
    unittest.main()
