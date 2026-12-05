"""Repair must rebuild the *same* pipeline, never downgrade it to a raw run.

Background: on level 8 (RbRb----, cut + paint) a cut & paint line stalled for
one reason or another; the watchdog then deleted the whole line and re-routed
it as "miner -> hub". That placed a valid belt run which delivered the raw
RuRuRuRu shape, so the goal never advanced, the stall repeated and every
repair cycle destroyed more of the factory.
"""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from bridge.protocol import EntitySpec
from planner.router import ConveyorRouter, footprint_tiles
from supervisor import watchdog
from supervisor.watchdog import FactoryWatchdog, ProductionLine


class FakeWsServer:
    """Minimal stand-in for the bridge websocket."""

    def __init__(self, entities=None):
        self.calls = []
        self.state = {"entities": entities or []}

    async def call(self, action, params=None, timeout=None):
        self.calls.append((action, params))
        if action == "get_game_state":
            return self.state
        if action == "set_hud_status":
            return {"success": True}
        if action == "delete_batch":
            return {"success": True, "deletedCount": len((params or {}).get("coords") or [])}
        if action == "preflight_check":
            return {"valid": True, "count": len((params or {}).get("entities") or [])}
        if action == "execute_batch":
            return {"success": True, "executionTimeMs": 0.5, "placedCount": len((params or {}).get("entities") or [])}
        return None


CUT_AND_PAINT_RECIPE = {
    "op": "cut_and_paint",
    "shape_patch": (6, -7),
    "color_patch": (11, 52),
    "hub_entry": (0, 2),
    "entry_dir": 0,
    "keep_half": 1,
    "rotation": 0,
}


class TestBuildFromRecipe(unittest.TestCase):
    def setUp(self):
        self.router = ConveyorRouter()

    def test_cut_and_paint_recipe_reproduces_the_same_line(self):
        first = self.router.build_from_recipe(CUT_AND_PAINT_RECIPE, set())
        second = self.router.build_from_recipe(dict(CUT_AND_PAINT_RECIPE), set())
        self.assertTrue(first)
        self.assertEqual([(e.building, e.x, e.y) for e in first], [(e.building, e.x, e.y) for e in second])
        self.assertIn("painter", {e.building for e in first})
        self.assertIn("cutter", {e.building for e in first})

    def test_recipe_never_overlaps_its_own_footprint(self):
        specs = self.router.build_from_recipe(CUT_AND_PAINT_RECIPE, set())
        seen = {}
        for spec in specs:
            for tile in footprint_tiles(spec.building, spec.x, spec.y, spec.rotation, spec.variant):
                self.assertNotIn(tile, seen, f"{tile} occupied twice: {seen.get(tile)} and {spec.building}")
                seen[tile] = spec.building

    def test_missing_ingredients_are_refused(self):
        self.assertIsNone(self.router.build_from_recipe(None, set()))
        self.assertIsNone(self.router.build_from_recipe({"op": "unknown"}, set()))
        self.assertIsNone(self.router.build_from_recipe({"op": "paint", "shape_patch": (0, 0), "hub_entry": (0, 2)}, set()))
        self.assertIsNone(
            self.router.build_from_recipe(
                {"op": "chain", "shape_patch": (0, 0), "hub_entry": (0, 2), "chain": []}, set()
            )
        )


class TestRepairUsesRecipe(unittest.TestCase):
    def setUp(self):
        self.router = ConveyorRouter()
        self.watchdog = FactoryWatchdog(self.router)

    def test_repair_without_a_recipe_refuses_to_reroute_as_raw(self):
        line = ProductionLine(
            "line_lvl_8_RbRb----", "RbRb----", (6, -7),
            [EntitySpec(building="belt", x=0, y=0, rotation=90)],
        )
        # The line's own belt is still on the map, so nothing is "missing" and the
        # repair has to fall through to the full rebuild strategy.
        ws = FakeWsServer(entities=[{"x": 0, "y": 0, "building": "belt", "rotation": 90}])
        result = asyncio.run(self.watchdog.repair_active_line(ws, line))
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "no_replan_recipe")
        executed = [c for c in ws.calls if c[0] == "execute_batch"]
        self.assertEqual(executed, [], "refusing must not place a replacement line")

    def test_repair_with_a_recipe_rebuilds_the_same_pipeline(self):
        line = ProductionLine(
            "line_lvl_8_RbRb----", "RbRb----", (6, -7),
            [EntitySpec(building="belt", x=0, y=0, rotation=90)],
            recipe=dict(CUT_AND_PAINT_RECIPE),
        )
        ws = FakeWsServer(entities=[{"x": 0, "y": 0, "building": "belt", "rotation": 90}])
        result = asyncio.run(self.watchdog.repair_active_line(ws, line))
        self.assertTrue(result["success"], result)
        self.assertEqual(result["strategy"], "full_reroute")
        placed = [p for (a, p) in ws.calls if a == "execute_batch"][-1]["entities"]
        buildings = {e["building"] for e in placed}
        self.assertIn("painter", buildings)
        self.assertIn("cutter", buildings)

class _Spec:
    def __init__(self, building: str):
        self.building = building


class TestTransitEstimate(unittest.TestCase):
    """The first item of a multi-stage line needs far longer than distance/2."""

    def test_belt_run_has_floor_estimate(self):
        self.assertEqual(watchdog.estimate_transit_seconds([_Spec("belt")] * 5), 8.0)

    def test_cutter_only(self):
        self.assertAlmostEqual(watchdog.estimate_transit_seconds([_Spec("cutter")]), 10.0)

    def test_cut_and_paint_line_exceeds_stall_threshold(self):
        specs = ([_Spec("miner"), _Spec("cutter"), _Spec("painter")] + [_Spec("belt")] * 60)
        est = watchdog.estimate_transit_seconds(specs)
        self.assertGreater(est, 18.0)
        self.assertGreater(est, 30.0)
        self.assertLess(est, 180.0)

    def test_more_machines_never_lowers_estimate(self):
        few = watchdog.estimate_transit_seconds([_Spec("belt")] * 20)
        many = watchdog.estimate_transit_seconds([_Spec("belt")] * 20 + [_Spec("painter")])
        self.assertGreater(many, few)


if __name__ == "__main__":
    unittest.main()
