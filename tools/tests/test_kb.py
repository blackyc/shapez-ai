"""Unit tests for tools/kb.py (stdlib unittest, no extra dependencies).

Run:  python -m unittest discover -s tools/tests -v
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS_DIR))
import kb  # noqa: E402


def _record():
    return kb.find_design("straight-belt-1x3")


class TransformTests(unittest.TestCase):
    def test_mirror_keeps_north_and_south(self):
        record = _record()
        layout = {
            "size": {"width": 3, "height": 1},
            "objects": [
                {"id": "b0", "kind": "conveyor", "x": 0, "y": 0, "rotation": 0, "shape": "straight"},
                {"id": "b1", "kind": "conveyor", "x": 1, "y": 0, "rotation": 180, "shape": "straight"},
                {"id": "b2", "kind": "conveyor", "x": 2, "y": 0, "rotation": 90, "shape": "straight"},
            ],
            "ports": {"inputs": [], "outputs": []},
        }
        out = kb.layout_to_entities(layout, mirror_x=True)["entities"]
        rots = {e["x"]: e["rotation"] for e in out}
        self.assertEqual(rots[2], 0, "north must stay north after mirror")
        self.assertEqual(rots[1], 180, "south must stay south after mirror")
        self.assertEqual(rots[0], 270, "east must become west after mirror")
        self.assertTrue(record)

    def test_rotate_90_turns_east_row_into_south_column(self):
        layout = {
            "size": {"width": 3, "height": 1},
            "objects": [{"id": "b", "kind": "conveyor", "x": i, "y": 0, "rotation": 90, "shape": "straight"} for i in range(3)],
            "ports": {"inputs": [], "outputs": []},
        }
        plan = kb.layout_to_entities(layout, anchor_x=10, anchor_y=5, rotate=90)
        self.assertEqual(plan["size"], {"width": 1, "height": 3})
        self.assertTrue(all(e["rotation"] == 180 for e in plan["entities"]))
        self.assertEqual(sorted(e["y"] for e in plan["entities"]), [5, 6, 7])
        self.assertTrue(all(e["x"] == 10 for e in plan["entities"]))

    def test_mirror_then_rotate_is_not_identity(self):
        layout = {
            "size": {"width": 2, "height": 2},
            "objects": [{"id": "b", "kind": "conveyor", "x": 0, "y": 1, "rotation": 270, "shape": "straight"}],
            "ports": {"inputs": [], "outputs": []},
        }
        out = kb.layout_to_entities(layout, mirror_x=True, rotate=90)["entities"][0]
        # (0,1) -> mirror (1,1) -> rotate 90 in a 2x2 box -> (0,1); W -> E -> S
        self.assertEqual((out["x"], out["y"]), (0, 1))
        self.assertEqual(out["rotation"], 180)


class ArrowTests(unittest.TestCase):
    def test_arrow_matches_layout_rotation(self):
        for rot in (0, 90, 180, 270):
            self.assertEqual(kb._arrow(rot), rot)


class CompareTests(unittest.TestCase):
    def _layout(self):
        return {
            "size": {"width": 2, "height": 1},
            "objects": [
                {"id": "b0", "kind": "conveyor", "x": 0, "y": 0, "rotation": 90, "shape": "straight"},
                {"id": "b1", "kind": "conveyor", "x": 1, "y": 0, "rotation": 90, "shape": "left"},
            ],
            "ports": {"inputs": [], "outputs": []},
        }

    def test_exact_match(self):
        live = [
            {"building": "belt", "x": 0, "y": 0, "rotation": 90, "rotationVariant": 0, "variant": "default", "layer": "regular"},
            {"building": "belt", "x": 1, "y": 0, "rotation": 90, "rotationVariant": 1, "variant": "default", "layer": "regular"},
        ]
        report = kb.compare_area(self._layout(), live, 0, 0)
        self.assertTrue(report["ok"], report)

    def test_rotation_variant_mismatch_detected(self):
        live = [
            {"building": "belt", "x": 0, "y": 0, "rotation": 90, "rotationVariant": 2, "variant": "default", "layer": "regular"},
            {"building": "belt", "x": 1, "y": 0, "rotation": 90, "rotationVariant": 1, "variant": "default", "layer": "regular"},
        ]
        report = kb.compare_area(self._layout(), live, 0, 0)
        self.assertFalse(report["ok"])
        self.assertEqual(report["mismatched"][0]["field"], "rotationVariant")

    def test_extra_building_in_area_detected(self):
        live = [
            {"building": "belt", "x": 0, "y": 0, "rotation": 90, "rotationVariant": 0, "variant": "default", "layer": "regular"},
            {"building": "belt", "x": 1, "y": 0, "rotation": 90, "rotationVariant": 1, "variant": "default", "layer": "regular"},
            {"building": "miner", "x": 1, "y": 0, "rotation": 0, "rotationVariant": 0, "variant": "default", "layer": "regular"},
        ]
        report = kb.compare_area(self._layout(), live, 0, 0)
        self.assertFalse(report["ok"])
        self.assertTrue(any(m["field"] == "building" for m in report["mismatched"]))


class FootprintTests(unittest.TestCase):
    def _layout(self, objects, w=4, h=2):
        return {
            "layout_schema_version": "1.0",
            "coordinate_system": "integer-grid-top-left-y-down",
            "size": {"width": w, "height": h},
            "objects": objects,
            "tunnel_pairs": [],
            "ports": {"inputs": [], "outputs": []},
        }

    def test_two_wide_cutter_blocks_next_tile(self):
        layout = self._layout([
            {"id": "c", "kind": "building", "x": 0, "y": 0, "building": "cutter", "rotation": 0},
            {"id": "b", "kind": "conveyor", "x": 1, "y": 0, "rotation": 90, "shape": "straight"},
        ])
        errors = kb._validate_layout(layout, 4, 2, [])
        self.assertTrue(any("overlaps" in e for e in errors), errors)

    def test_two_wide_cutter_leaves_tile_2_free(self):
        layout = self._layout([
            {"id": "c", "kind": "building", "x": 0, "y": 0, "building": "cutter", "rotation": 0},
            {"id": "b", "kind": "conveyor", "x": 2, "y": 0, "rotation": 90, "shape": "straight"},
        ])
        self.assertEqual(kb._validate_layout(layout, 4, 2, []), [])

    def test_rotated_double_painter_swaps_footprint(self):
        layout = self._layout([
            {"id": "p", "kind": "building", "x": 0, "y": 0, "building": "painter",
             "variant": "double", "rotation": 90},
            {"id": "b", "kind": "conveyor", "x": 0, "y": 1, "rotation": 90, "shape": "straight"},
        ], w=3, h=3)
        errors = kb._validate_layout(layout, 3, 3, [])
        self.assertTrue(any("overlaps" in e for e in errors), errors)


class TunnelTests(unittest.TestCase):
    def _layout(self, a_rot=0, b_rot=0, a=(0, 0), b=(0, 4)):
        return {
            "layout_schema_version": "1.0",
            "coordinate_system": "integer-grid-top-left-y-down",
            "size": {"width": 10, "height": 10},
            "objects": [
                {"id": "t0", "kind": "tunnel", "x": a[0], "y": a[1], "rotation": a_rot, "role": "entrance"},
                {"id": "t1", "kind": "tunnel", "x": b[0], "y": b[1], "rotation": b_rot, "role": "exit"},
            ],
            "tunnel_pairs": [{"entrance": "t0", "exit": "t1"}],
            "ports": {"inputs": [], "outputs": []},
        }

    def test_entrance_and_exit_map_to_rotation_variants(self):
        plan = kb.layout_to_entities(self._layout())
        rvs = [e["rotationVariant"] for e in plan["entities"]]
        self.assertEqual(rvs, [0, 1])

    def test_pair_must_share_rotation(self):
        errors = kb._validate_layout(self._layout(a_rot=0, b_rot=180), 10, 10, [])
        self.assertTrue(any("share one rotation" in e for e in errors), errors)

    def test_pair_must_follow_axis(self):
        errors = kb._validate_layout(self._layout(a=(0, 0), b=(2, 3)), 10, 10, [])
        self.assertTrue(any("vertical axis" in e for e in errors), errors)

    def test_unpaired_tunnel_is_rejected(self):
        layout = self._layout()
        layout["objects"].append(
            {"id": "t2", "kind": "tunnel", "x": 5, "y": 5, "rotation": 90, "role": "entrance"}
        )
        errors = kb._validate_layout(layout, 10, 10, [])
        self.assertTrue(any("exactly one pair" in e for e in errors), errors)

    def test_long_span_warns(self):
        warnings = []
        kb._validate_layout(self._layout(a=(0, 0), b=(0, 8)), 10, 10, warnings)
        self.assertTrue(any("spans" in w for w in warnings), warnings)


class PathSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.design_dir = self.tmp / "designs" / "evil"
        self.design_dir.mkdir(parents=True)
        (self.tmp / "secret.json").write_text('{"x": 1}', encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, rel):
        (self.design_dir / "design.json").write_text(json.dumps({
            "schema_version": "1.0", "id": "evil", "name": "evil", "category": ["utility"],
            "game": {"edition": "shapez-classic", "version_constraints": "1.5.6"},
            "purpose": "test", "footprint": {"width": 1, "height": 1},
            "requirements": {"buildings": [], "building_variants": [], "minimum_upgrade_tiers": {}, "unlock_level": None},
            "ports": {"inputs": [], "outputs": []},
            "layout": {"file": rel, "status": "encoded"},
            "performance": {"input_rate_per_second": None, "output_rate_per_second": None, "bottlenecks": [], "measurement_conditions": None},
            "source": [{"title": "t", "url": "u", "author": None, "retrieved_at": None, "license": "x"}],
            "assets": {"reference_images": []},
            "verification": {"status": "encoded_unverified", "tested_game_version": None, "tested_upgrade_tiers": {}, "test_date": None, "test_notes": []},
        }), encoding="utf-8")

    def test_parent_traversal_rejected(self):
        self._write("../secret.json")
        record = kb.load_design(self.design_dir)
        self.assertIsNone(record["layout"], "path escaping the design dir must not load")

    def test_absolute_path_rejected(self):
        self._write(str(self.tmp / "secret.json"))
        record = kb.load_design(self.design_dir)
        self.assertIsNone(record["layout"])


class PolicyTests(unittest.TestCase):
    def _record(self, status="tested", tunnel=False):
        record = _record() if not tunnel else _record()
        record = copy.deepcopy(record)
        record["design"]["verification"]["status"] = status
        record["design"]["verification"]["tested_game_version"] = "1.5.6"
        record["design"]["verification"]["test_date"] = "2026-11-29"
        record["design"]["game"]["version_constraints"] = "1.5.6"
        record["design"]["requirements"]["buildings"] = ["belt"]
        if tunnel:
            record["layout"]["objects"].append(
                {"id": "t0", "kind": "tunnel", "x": 0, "y": 0, "rotation": 90, "role": "entrance"}
            )
            record["layout"]["objects"] = record["layout"]["objects"][:1]
        return record

    def test_paused_blocks_deploy(self):
        verdict = kb.deployment_policy(self._record(), {"paused": True})
        self.assertFalse(verdict["allowed"])
        self.assertTrue(any("paused" in r for r in verdict["reasons"]))

    def test_reference_only_blocks_deploy(self):
        verdict = kb.deployment_policy(self._record("reference_only"), {"paused": False})
        self.assertFalse(verdict["allowed"])

    def test_unverified_requires_flag(self):
        rec = self._record("encoded_unverified")
        self.assertFalse(kb.deployment_policy(rec, {"paused": False})["allowed"])
        self.assertTrue(kb.deployment_policy(rec, {"paused": False}, allow_unverified=True)["allowed"])

    def test_missing_unlock_blocks(self):
        verdict = kb.deployment_policy(
            self._record(), {"paused": False, "unlocked_buildings": ["cutter"]}
        )
        self.assertFalse(verdict["allowed"])

    def test_tunnel_requires_flag(self):
        rec = self._record()
        rec["layout"]["objects"].append(
            {"id": "t0", "kind": "tunnel", "x": 0, "y": 0, "rotation": 90, "role": "entrance"}
        )
        self.assertFalse(kb.deployment_policy(rec, {"paused": False})["allowed"])
        self.assertTrue(
            kb.deployment_policy(rec, {"paused": False}, allow_tunnels=True)["allowed"]
        )

    def test_version_mismatch_blocks(self):
        rec = self._record()
        rec["design"]["game"]["version_constraints"] = ">=1.6.0"
        verdict = kb.deployment_policy(rec, {"paused": False, "game_version": "1.5.6"})
        self.assertFalse(verdict["allowed"])


if __name__ == "__main__":
    unittest.main()
