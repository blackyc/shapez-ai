"""
Unit tests for multi-stage cut/rotate pipelines (op_type="chain").

Level 6 ("Cu------") needs cut -> rotate CW -> cut: a single cutter can only ever
produce two of the four quadrants, which is why the AI used to mine the raw shape
straight into the Hub and deliver 0/270.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from planner.router import ConveyorRouter, ROTATION_TO_DIR, footprint_tiles
from planner.shape_analyzer import analyze_target_goal, apply_chain, plan_shape_chain


class TestChainAnalysis(unittest.TestCase):
    def test_level6_goal_is_a_chain_not_raw(self):
        req = analyze_target_goal("Cu------")
        self.assertEqual(req.op_type, "chain")
        self.assertEqual(req.raw_shape, "CuCuCuCu")
        self.assertEqual(
            req.chain,
            [
                {"op": "cut", "keep_half": 0},
                {"op": "rotate", "degrees": 90},
                {"op": "cut", "keep_half": 1},
            ],
        )

    def test_chain_replay_produces_the_goal(self):
        req = analyze_target_goal("Cu------")
        self.assertEqual(apply_chain(req.raw_shape, req.chain), "Cu------")

    def test_single_cut_targets_keep_the_old_path(self):
        # Regression guard: single-cutter goals must NOT be promoted to a chain.
        self.assertEqual(analyze_target_goal("----CuCu").op_type, "cut")
        self.assertEqual(analyze_target_goal("CuCu----").op_type, "cut")
        self.assertEqual(analyze_target_goal("CuCuCuCu").op_type, "raw")

    def test_painted_targets_are_not_cut_chains(self):
        # Painting needs a painter; the cut/rotate chain must decline instead of guessing.
        self.assertIsNone(plan_shape_chain("RrRr----"))

    def test_cw_only_offer(self):
        raw, ops = plan_shape_chain("Cu------", allow_ccw=False)
        self.assertEqual(raw, "CuCuCuCu")
        self.assertTrue(all(op["op"] == "cut" or op["degrees"] == 90 for op in ops))


def outbound_tile(spec):
    """Tile a belt pushes its item into, derived from rotation + rotationVariant."""
    turn = {0: 0, 1: -90, 2: 90}.get(spec.rotationVariant, 0)
    direction = ROTATION_TO_DIR[(spec.rotation + turn) % 360]
    return (spec.x + direction[0], spec.y + direction[1])


class TestChainRouting(unittest.TestCase):
    def setUp(self):
        self.router = ConveyorRouter()

    def _plan(self, patch=(-9, 7), hub=(-3, -1), entry=90, obstacles=None, chain=None):
        if chain is None:
            chain = analyze_target_goal("Cu------").chain
        return self.router.plan_chain_and_conveyor(
            patch, hub, entry, obstacles or set(), chain, spine_dir=0
        )

    def test_layout_on_the_verified_column(self):
        specs = self._plan()
        self.assertIsNotNone(specs)
        tiles = {(s.x, s.y) for s in specs}
        self.assertEqual(len(tiles), len(specs), "two parts must never share a tile")

        by_building = {}
        for spec in specs:
            by_building.setdefault(spec.building, []).append(spec)

        self.assertEqual(len(by_building["miner"]), 1)
        self.assertEqual((by_building["miner"][0].x, by_building["miner"][0].y), (-9, 7))
        self.assertEqual(
            sorted((s.x, s.y) for s in by_building["cutter"]), [(-9, 1), (-9, 5)]
        )
        self.assertEqual(sorted((s.x, s.y) for s in by_building["trash"]), [(-9, 0), (-8, 4)])
        self.assertEqual([(s.x, s.y) for s in by_building["rotater"]], [(-9, 3)])
        self.assertEqual(by_building["rotater"][0].variant, "default")  # CW

        # The pipeline terminates in a belt that pushes east into the Hub slot.
        hub_belt = [s for s in by_building["belt"] if (s.x, s.y) == (-3, -1)]
        self.assertEqual(len(hub_belt), 1)
        self.assertEqual(hub_belt[0].rotation, 90)

    def test_every_belt_has_a_receiver(self):
        """A belt whose item has nowhere to go saturates after ~4 s and stalls the line."""
        specs = self._plan()
        tiles = {(s.x, s.y) for s in specs}
        for spec in specs:
            if spec.building != "belt":
                continue
            target = outbound_tile(spec)
            self.assertTrue(
                target in tiles or self.router.is_blocked(target, set()),
                f"belt {spec.x},{spec.y} dead-ends on {target}",
            )

    def test_no_part_inside_the_hub(self):
        specs = self._plan()
        for spec in specs:
            self.assertFalse(
                -2 <= spec.x <= 1 and -2 <= spec.y <= 1,
                f"{spec.building} at {spec.x},{spec.y} is inside the Hub",
            )

    def test_blocked_area_yields_no_plan(self):
        obstacles = {
            (x, y) for x in range(-14, -2) for y in range(-2, 12)
        }
        self.assertIsNone(self._plan(obstacles=obstacles))

    def test_other_spines_are_valid_too(self):
        for spine in (90, 180, 270):
            specs = self.router.plan_chain_and_conveyor(
                (-9, 7), (-3, -1), 90, set(),
                analyze_target_goal("Cu------").chain, spine_dir=spine,
            )
            if specs is None:
                continue  # that direction may legitimately run into the Hub
            tiles = {(s.x, s.y) for s in specs}
            self.assertEqual(len(tiles), len(specs))
            self.assertEqual(len([s for s in specs if s.building == "miner"]), 1)
            self.assertEqual(len([s for s in specs if s.building == "cutter"]), 2)


class TestHubSlots(unittest.TestCase):
    """A design can only enter the hub from the edge its last belt faces."""

    def setUp(self):
        self.router = ConveyorRouter()

    def test_sixteen_entry_slots_one_per_edge_tile(self):
        slots = self.router.hub_entry_slots()
        self.assertEqual(len(slots), 16)
        self.assertEqual(len({tile for tile, _ in slots}), 16)

    def test_slot_rotation_matches_the_edge_it_feeds(self):
        by_rot = {}
        for tile, rot in self.router.hub_entry_slots():
            by_rot.setdefault(rot, set()).add(tile)
        self.assertEqual({y for _, y in by_rot[0]}, {2})     # south edge, heading north
        self.assertEqual({y for _, y in by_rot[180]}, {-3})  # north edge, heading south
        self.assertEqual({x for x, _ in by_rot[90]}, {-3})   # west edge, heading east
        self.assertEqual({x for x, _ in by_rot[270]}, {2})   # east edge, heading west

    def test_find_hub_slot_for_rotation_picks_that_side(self):
        slot = self.router.find_hub_slot_for_rotation(0, from_pos=(0, 0))
        self.assertEqual(slot[1], 0)
        self.assertEqual(slot[0][1], 2)
        self.assertEqual(self.router.find_hub_slot_for_rotation(270)[0][0], 2)
        self.assertIsNone(self.router.find_hub_slot_for_rotation(45))

    def test_nearest_free_slot_wins(self):
        self.assertEqual(self.router.find_hub_slot_for_rotation(0, from_pos=(9, 9))[0], (1, 2))
        blocked = {(-2, 2), (-1, 2), (0, 2)}
        self.assertEqual(
            self.router.find_hub_slot_for_rotation(0, from_pos=(0, 0), obstacles=blocked)[0],
            (1, 2),
        )


class TestFootprints(unittest.TestCase):
    """Footprints measured in the live game via StaticMapEntity.getTileSpaceBounds()."""

    def test_cutter_rotations_match_the_measured_bounds(self):
        self.assertEqual(footprint_tiles("cutter", 60, 60, 0), {(60, 60), (61, 60)})
        self.assertEqual(footprint_tiles("cutter", 60, 64, 90), {(60, 64), (60, 65)})
        self.assertEqual(footprint_tiles("cutter", 60, 68, 180), {(59, 68), (60, 68)})
        self.assertEqual(footprint_tiles("cutter", 60, 72, 270), {(60, 71), (60, 72)})

    def test_painter_270_covers_the_tile_that_blocked_preflight(self):
        # Observed live: a painter at (7,7) rot 270 occupies (7,6) as well, and the
        # bridge rejected a miner planned on (7,6).
        self.assertEqual(footprint_tiles("painter", 7, 7, 270), {(7, 6), (7, 7)})
        self.assertIn((7, 6), ConveyorRouter().obstacles_from_entities(
            [{"building": "painter", "x": 7, "y": 7, "rotation": 270}]
        ))

    def test_unknown_building_falls_back_to_one_tile(self):
        self.assertEqual(footprint_tiles("mystery", 3, 4, 0), {(3, 4)})

    def test_obstacles_are_deduplicated(self):
        blocked = ConveyorRouter().obstacles_from_entities([
            {"building": "belt", "x": 1, "y": 1, "rotation": 0},
            {"building": "belt", "x": 1, "y": 1, "rotation": 90},
        ])
        self.assertEqual(blocked, {(1, 1)})


if __name__ == "__main__":
    unittest.main()