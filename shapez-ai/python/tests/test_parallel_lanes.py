"""Parallel production lanes: several miners and machines feeding one hub.

Throughput is capped by the slowest machine, so capacity comes from repeating the
line over the tiles of a vein rather than from a faster belt. These tests pin the
two properties that matter: lanes never share a tile, and a repair replays every
lane instead of silently rebuilding a fraction of the factory.
"""

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from planner.router import ConveyorRouter, footprint_tiles, patch_tiles


HUB = {(-2, -2), (-1, -2), (0, -2), (1, -2),
       (-2, -1), (-1, -1), (0, -1), (1, -1),
       (-2, 0), (-1, 0), (0, 0), (1, 0),
       (-2, 1), (-1, 1), (0, 1), (1, 1)}


def miner_line(patch_tile, hub_entry, entry_dir, obstacles):
    return ConveyorRouter().plan_miner_and_conveyor(patch_tile, hub_entry, entry_dir, obstacles)


def tiles_of(specs):
    out = set()
    for spec in specs:
        out |= footprint_tiles(spec.building, spec.x, spec.y, spec.rotation, spec.variant)
    return out


class TestPatchTiles(unittest.TestCase):
    def test_two_by_two_vein_offers_four_miner_tiles(self):
        self.assertEqual(patch_tiles({"tileX": 10, "tileY": 20, "size": 2}),
                         [(10, 20), (11, 20), (10, 21), (11, 21)])

    def test_single_tile_and_broken_entries(self):
        self.assertEqual(patch_tiles({"tileX": -3, "tileY": 4}), [(-3, 4)])
        self.assertEqual(patch_tiles({}), [])


class TestParallelLines(unittest.TestCase):
    def setUp(self):
        self.router = ConveyorRouter()

    def test_lanes_never_share_a_tile(self):
        plan = self.router.plan_parallel_lines(
            miner_line, [(0, 14), (1, 14), (0, 15), (1, 15)], max_lanes=3
        )
        self.assertIsNotNone(plan)
        specs, lanes = plan
        self.assertEqual(len(lanes), 3)
        self.assertEqual(len(tiles_of(specs)), len(specs) * 1, "lanes overlap")
        hub_entries = [tuple(l["hub_entry"]) for l in lanes]
        self.assertEqual(len(set(hub_entries)), 3, "two lanes target one hub slot")
        self.assertFalse(tiles_of(specs) & HUB)

    def test_max_lanes_is_respected(self):
        plan = self.router.plan_parallel_lines(
            miner_line, [(0, 14), (1, 14)], max_lanes=1
        )
        self.assertIsNotNone(plan)
        self.assertEqual(len(plan[1]), 1)

    def test_obstacles_skip_a_vein_tile(self):
        plan = self.router.plan_parallel_lines(
            miner_line, [(0, 14), (1, 14)], obstacles={(0, 14)}, max_lanes=2
        )
        self.assertIsNotNone(plan)
        self.assertEqual(plan[1][0]["shape_patch"], [1, 14])

    def test_no_route_at_all_returns_none(self):
        blocked = {(x, y) for x in range(-6, 7) for y in range(-6, 7)}
        self.assertIsNone(
            self.router.plan_parallel_lines(miner_line, [(0, 0)], obstacles=blocked)
        )


class TestRecipeReplaysEveryLane(unittest.TestCase):
    def setUp(self):
        self.router = ConveyorRouter()

    def test_lane_recipe_rebuilds_the_same_layout(self):
        specs, lanes = self.router.plan_parallel_lines(
            miner_line, [(0, 14), (1, 14), (0, 15)], max_lanes=3
        )
        recipe = {
            "op": "raw",
            "shape_patch": [0, 14],
            "hub_entry": lanes[0]["hub_entry"],
            "entry_dir": lanes[0]["entry_dir"],
            "lanes": lanes,
        }
        rebuilt = self.router.build_from_recipe(recipe, set())
        self.assertIsNotNone(rebuilt)
        self.assertEqual([(s.building, s.x, s.y) for s in rebuilt],
                         [(s.building, s.x, s.y) for s in specs])

    def test_single_lane_recipe_still_works(self):
        rebuilt = self.router.build_from_recipe(
            {"op": "raw", "shape_patch": [0, 14], "hub_entry": [0, 2], "entry_dir": 0}, set()
        )
        self.assertTrue(rebuilt)


class TestHubSlotUtilization(unittest.TestCase):
    """The Hub accepts deliveries on all four sides: 4 slots per side, 16 in total."""

    def setUp(self):
        self.router = ConveyorRouter()

    def test_all_sixteen_slots_are_distinct_tiles(self):
        slots = self.router.hub_entry_slots()
        self.assertEqual(len(slots), 16)
        self.assertEqual(len({slot for slot, _ in slots}), 16)

    def test_eight_lanes_take_eight_distinct_slots(self):
        from bridge.protocol import EntitySpec

        def build_one(tile, slot, entry_dir, obstacles):
            if slot in obstacles:
                return None
            return [EntitySpec(building="belt", x=slot[0], y=slot[1], rotation=entry_dir)]

        tiles = [(40, 40 + 3 * index) for index in range(10)]
        plan = self.router.plan_parallel_lines(build_one, tiles, max_lanes=8)
        self.assertIsNotNone(plan)
        specs, lanes = plan
        self.assertEqual(len(lanes), 8)
        self.assertEqual(len({tuple(lane["hub_entry"]) for lane in lanes}), 8)
        self.assertEqual(len({tuple(lane["shape_patch"]) for lane in lanes}), 8)
        self.assertEqual(len(specs), 8)


if __name__ == "__main__":
    unittest.main()
