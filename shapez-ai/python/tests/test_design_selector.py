"""
Unit tests for planner.design_selector (audit F1 / Phase 1).

The selector must turn the local knowledge base into a real planner input: search
compatible designs, explain both a match and a mismatch, and only fall back to the
procedural generator when nothing fits.
"""

import json
import shutil
import sys
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from planner import design_selector as ds
from planner.shape_analyzer import analyze_target_goal

KB = ds.KB


def write_design(root: Path, category: str, design_id: str, *, buildings, output_item="any",
                 status="tested", edition="shapez-classic", version="1.5.6",
                 minimum_upgrade_tiers=None, layout_objects=None, size=None,
                 input_item="any", output_direction="east"):
    design_dir = root / category / design_id
    design_dir.mkdir(parents=True, exist_ok=True)
    size = size or {"width": 3, "height": 1}
    layout = {
        "size": size,
        "objects": layout_objects if layout_objects is not None else [
            {"kind": "conveyor", "x": 0, "y": 0, "rotation": 90, "shape": "straight"},
            {"kind": "conveyor", "x": 1, "y": 0, "rotation": 90, "shape": "straight"},
            {"kind": "conveyor", "x": 2, "y": 0, "rotation": 90, "shape": "straight"},
        ],
    }
    (design_dir / "layout.json").write_text(json.dumps(layout), encoding="utf-8")
    design = {
        "schema_version": "1.0",
        "id": design_id,
        "name": design_id,
        "category": [category],
        "game": {"edition": edition, "version_constraints": version},
        "purpose": "unit test fixture",
        "footprint": size,
        "requirements": {
            "buildings": buildings,
            "building_variants": [],
            "minimum_upgrade_tiers": minimum_upgrade_tiers or {},
            "unlock_level": 1,
        },
        "ports": {
            "inputs": [{"role": "input", "item": input_item, "x": 0, "y": 0, "direction": "west"}],
            "outputs": [{"role": "output", "item": output_item, "x": 2, "y": 0,
                         "direction": output_direction}],
        },
        "layout": {"file": "layout.json", "status": "encoded"},
        "performance": {"input_rate_per_second": None, "output_rate_per_second": None,
                        "bottlenecks": [], "measurement_conditions": None},
        "source": [{"title": "fixture", "url": "internal", "author": "tests",
                    "retrieved_at": "2026-12-05", "license": "internal"}],
        "assets": {"reference_images": []},
        "verification": {"status": status, "tested_game_version": version,
                         "tested_upgrade_tiers": {}, "test_date": "2026-12-05",
                         "test_notes": []},
    }
    (design_dir / "design.json").write_text(json.dumps(design), encoding="utf-8")
    return design_dir


class SelectorTestCase(unittest.TestCase):
    def setUp(self):
        if KB is None:
            self.skipTest("tools/kb.py is not importable")
        # Keep fixtures inside the workspace: the host temp dir is not writable here,
        # and mkdtemp() children inherit an ACL that refuses nested mkdir on this host.
        base = Path(__file__).resolve().parents[3] / ".scratch"
        base.mkdir(parents=True, exist_ok=True)
        self.tmp = base / f"kb-fixture-{uuid.uuid4().hex[:8]}"
        self.tmp.mkdir(parents=True, exist_ok=False)
        self._saved = (KB.KB_ROOT, KB.DESIGNS_ROOT, KB.INDEX_FILE)
        KB.KB_ROOT = self.tmp
        KB.DESIGNS_ROOT = self.tmp / "designs"
        KB.DESIGNS_ROOT.mkdir(parents=True, exist_ok=True)
        KB.INDEX_FILE = self.tmp / "index.json"
        self.selector = ds.DesignSelector(kb_module=KB)
        self.compat = ds.RuntimeCompatibility.from_game_state({
            "entities": [{"x": 100, "y": 100}],
            "unlockedBuildings": ["belt", "miner", "cutter", "rotater", "trash", "painter"],
            "goal": {"shape": "Cu------"},
            "hub": {"x": -2, "y": -2, "width": 4, "height": 4},
            "level": 6,
        })

    def tearDown(self):
        if KB is not None and hasattr(self, "_saved"):
            KB.KB_ROOT, KB.DESIGNS_ROOT, KB.INDEX_FILE = self._saved
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestSelection(SelectorTestCase):
    def test_compatible_tested_design_is_reused(self):
        write_design(KB.DESIGNS_ROOT, "routing", "belt-run-1x3",
                     buildings=["belt"], output_item="Cu------")
        result = self.selector.select("Cu------", self.compat, requirement=analyze_target_goal("Cu------"),
                                      anchor=(-40, 40))
        self.assertTrue(result.used_knowledge_base, result.fallback_reason)
        self.assertEqual(result.chosen.design_id, "belt-run-1x3")
        self.assertIn("输出端口声明 item=Cu------", result.chosen.matched)
        self.assertEqual(result.chosen.status, "tested")
        self.assertTrue(result.chosen.hashes.get("design.json"), "design hash must be recorded")
        self.assertTrue(result.chosen.hashes.get("layout.json"))

    def test_mismatch_reports_concrete_reasons(self):
        write_design(KB.DESIGNS_ROOT, "routing", "belt-only", buildings=["belt"])
        result = self.selector.select("Cu------", self.compat,
                                      requirement=analyze_target_goal("Cu------"), anchor=(-40, 40))
        self.assertFalse(result.used_knowledge_base)
        self.assertIn("belt-only", result.fallback_reason)
        rejected = result.candidates[0].rejected
        self.assertTrue(any("chain" in r for r in rejected), rejected)
        self.assertTrue(any("cutter" in r for r in rejected), rejected)

    def test_locked_building_blocks_deployment(self):
        write_design(KB.DESIGNS_ROOT, "cutting", "cut-line", buildings=["miner", "cutter", "rotater"])
        compat = ds.RuntimeCompatibility.from_game_state({
            "unlockedBuildings": ["belt", "miner"],
            "goal": {"shape": "Cu------"},
        })
        result = self.selector.select("Cu------", compat,
                                      requirement=analyze_target_goal("Cu------"), anchor=(-40, 40))
        self.assertFalse(result.used_knowledge_base)
        self.assertTrue(any("missing buildings" in r for r in result.candidates[0].rejected))

    def test_paused_ai_blocks_every_candidate(self):
        write_design(KB.DESIGNS_ROOT, "routing", "belt-run-1x3",
                     buildings=["belt"], output_item="Cu------")
        self.compat.paused = True
        result = self.selector.select("Cu------", self.compat, anchor=(-40, 40))
        self.assertFalse(result.used_knowledge_base)
        self.assertTrue(any("paused" in r for r in result.candidates[0].rejected))

    def test_concrete_output_shape_mismatch_is_refused(self):
        # level-7 goal is painted circles; a chain that only emits Cu------ must be
        # rejected on its declared output instead of being treated as "covers raw".
        write_design(KB.DESIGNS_ROOT, "chain", "cut-chain",
                     buildings=["miner", "cutter", "rotater"], output_item="Cu------")
        result = self.selector.select("CrCrCrCr", self.compat,
                                      requirement=analyze_target_goal("CrCrCrCr"), anchor=(-40, 40))
        self.assertFalse(result.used_knowledge_base)
        rejected = result.candidates[0].rejected
        self.assertTrue(any("输出形状不符" in r for r in rejected), rejected)
        self.assertTrue(any("CrCrCrCr" in r for r in rejected), rejected)

    def test_any_output_port_does_not_conflict_with_goal(self):
        write_design(KB.DESIGNS_ROOT, "routing", "belt-run-1x3", buildings=["belt"])
        result = self.selector.select("Cu------", self.compat, anchor=(-40, 40))
        self.assertFalse(any("输出形状不符" in r for r in result.candidates[0].rejected))

    def test_occupied_anchor_is_refused(self):
        write_design(KB.DESIGNS_ROOT, "routing", "belt-run-1x3",
                     buildings=["belt"], output_item="Cu------")
        self.compat.occupied = {(40, 40), (41, 40)}
        result = self.selector.select("Cu------", self.compat, anchor=(40, 40))
        self.assertFalse(result.used_knowledge_base)
        self.assertTrue(any("冲突" in r for r in result.candidates[0].rejected),
                        result.candidates[0].rejected)

    def test_hub_overlap_is_refused(self):
        write_design(KB.DESIGNS_ROOT, "routing", "belt-run-1x3",
                     buildings=["belt"], output_item="Cu------")
        result = self.selector.select("Cu------", self.compat, anchor=(-2, -2))
        self.assertFalse(result.used_knowledge_base)
        self.assertTrue(any("Hub" in r for r in result.candidates[0].rejected))

    def test_empty_knowledge_base_falls_back(self):
        result = self.selector.select("Cu------", self.compat, anchor=(-40, 40))
        self.assertFalse(result.used_knowledge_base)
        self.assertIn("知识库为空", result.fallback_reason)

    def test_history_payload_records_design_and_verification_surface(self):
        write_design(KB.DESIGNS_ROOT, "routing", "belt-run-1x3",
                     buildings=["belt"], output_item="Cu------")
        result = self.selector.select("Cu------", self.compat, anchor=(-40, 40))
        payload = result.history_payload()
        self.assertEqual(payload["source"], "kb")
        self.assertEqual(payload["design_id"], "belt-run-1x3")
        self.assertIn("design.json", payload["design_hash"])
        self.assertEqual(payload["footprint"], {"width": 3, "height": 1})


class TestDeployment(SelectorTestCase):
    def test_build_entities_places_layout_at_anchor(self):
        write_design(KB.DESIGNS_ROOT, "routing", "belt-run-1x3",
                     buildings=["belt"], output_item="Cu------")
        result = self.selector.select("Cu------", self.compat, anchor=(-40, 40))
        self.assertTrue(result.used_knowledge_base)
        built = self.selector.build_entities(result.chosen, (-40, 40))
        coords = sorted((e["x"], e["y"]) for e in built["entities"])
        self.assertEqual(coords, [(-40, 40), (-39, 40), (-38, 40)])
        self.assertTrue(all(e["building"] == "belt" for e in built["entities"]))

    def test_verify_placement_detects_missing_parts(self):
        write_design(KB.DESIGNS_ROOT, "routing", "belt-run-1x3",
                     buildings=["belt"], output_item="Cu------")
        result = self.selector.select("Cu------", self.compat, anchor=(-40, 40))
        built = self.selector.build_entities(result.chosen, (-40, 40))
        ok = self.selector.verify_placement(result.chosen, built["entities"], (-40, 40))
        self.assertTrue(ok.get("ok"), ok)
        partial = self.selector.verify_placement(result.chosen, built["entities"][:-1], (-40, 40))
        self.assertFalse(partial.get("ok"))


if __name__ == "__main__":
    unittest.main()


class TestRuntimeSnapshot(SelectorTestCase):
    """Game-state parsing: hub bounds and ore patches drive anchoring."""

    def test_nested_hub_bounds_and_patch_expansion(self):
        compat = ds.RuntimeCompatibility.from_game_state({
            "entities": [{"x": 5, "y": 5}],
            "hub": {"bounds": {"x": -2, "y": -2, "w": 4, "h": 4}},
            "patches": [{"tileX": 10, "tileY": 20, "item": "CuCuCuCu", "size": 2}],
            "level": 6,
        })
        self.assertEqual(compat.hub, (-2, -2, 4, 4))
        self.assertEqual(
            compat.patches["CuCuCuCu"], {(10, 20), (11, 20), (10, 21), (11, 21)}
        )

    def test_output_port_reports_belt_rotation(self):
        write_design(KB.DESIGNS_ROOT, "routing", "east-run", buildings=["belt"],
                     output_item="Cu------", output_direction="east")
        result = self.selector.select("Cu------", self.compat,
                                      requirement=analyze_target_goal("Cu------"))
        port = self.selector.output_port(result.chosen)
        self.assertIsNotNone(port)
        self.assertEqual(port["rotation"], 90)
        self.assertEqual((port["x"], port["y"]), (2, 0))

    def test_output_port_missing_or_unknown_direction(self):
        write_design(KB.DESIGNS_ROOT, "routing", "odd-port", buildings=["belt"],
                     output_item="Cu------", output_direction="sideways")
        result = self.selector.select("Cu------", self.compat,
                                      requirement=analyze_target_goal("Cu------"))
        self.assertIsNone(self.selector.output_port(result.chosen))


class TestMinerAnchoring(SelectorTestCase):
    """A design with a miner may only be anchored where its ore actually is."""

    LAYOUT = [
        {"kind": "building", "building": "miner", "x": 0, "y": 0, "rotation": 90},
        {"kind": "conveyor", "x": 1, "y": 0, "rotation": 90, "shape": "straight"},
        {"kind": "conveyor", "x": 2, "y": 0, "rotation": 90, "shape": "straight"},
    ]

    def setUp(self):
        super().setUp()
        write_design(KB.DESIGNS_ROOT, "chain", "miner-line", buildings=["belt", "miner"],
                     output_item="Cu------", input_item="CuCuCuCu",
                     layout_objects=self.LAYOUT, size={"width": 3, "height": 1})
        self.ore_compat = ds.RuntimeCompatibility.from_game_state({
            "entities": [{"x": 100, "y": 100}],
            "unlockedBuildings": ["belt", "miner", "cutter", "rotater", "trash"],
            "goal": {"shape": "Cu------"},
            "hub": {"bounds": {"x": -2, "y": -2, "w": 4, "h": 4}},
            "patches": [{"tileX": 0, "tileY": 5, "item": "CuCuCuCu", "size": 2}],
            "level": 6,
        })

    def test_miner_off_ore_is_rejected(self):
        result = self.selector.select("Cu------", self.ore_compat,
                                      requirement=analyze_target_goal("Cu------"),
                                      anchor=(0, 0))
        self.assertFalse(result.used_knowledge_base)
        candidate = result.candidates[0]
        self.assertTrue(
            any("矿工未落在矿点上" in reason for reason in candidate.rejected),
            candidate.rejected,
        )

    def test_miner_on_ore_is_accepted(self):
        result = self.selector.select("Cu------", self.ore_compat,
                                      requirement=analyze_target_goal("Cu------"),
                                      anchor=(0, 5))
        self.assertTrue(result.used_knowledge_base, result.fallback_reason)
        built = self.selector.build_entities(result.chosen, (0, 5))
        miners = [(e["x"], e["y"]) for e in built["entities"] if e["building"] == "miner"]
        self.assertEqual(miners, [(0, 5)])
