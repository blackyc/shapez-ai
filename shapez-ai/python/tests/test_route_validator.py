"""Topology validation: a plan must be a live graph, not a set of tiles."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from bridge.protocol import EntitySpec
from planner.route_validator import outbound_tile, validate_route
from planner.router import ConveyorRouter
from planner.shape_analyzer import analyze_target_goal

HUB = {(-2, -2), (-1, -2), (0, -2), (1, -2), (-2, -1), (-1, -1), (0, -1), (1, -1),
       (-2, 0), (-1, 0), (0, 0), (1, 0), (-2, 1), (-1, 1), (0, 1), (1, 1)}


def belt(x, y, rotation=0, variant=0):
    return EntitySpec(building="belt", x=x, y=y, rotation=rotation, rotationVariant=variant)


class TestOutbound(unittest.TestCase):
    def test_straight_and_turns(self):
        self.assertEqual(outbound_tile(belt(0, 0, 0)), (0, -1))       # north
        self.assertEqual(outbound_tile(belt(0, 0, 90)), (1, 0))       # east
        self.assertEqual(outbound_tile(belt(0, 0, 0, 2)), (1, 0))     # right turn from north
        self.assertEqual(outbound_tile(belt(0, 0, 90, 2)), (0, 1))    # right turn from east


class TestValidRoutes(unittest.TestCase):
    def test_chain_route_is_accepted(self):
        router = ConveyorRouter()
        chain = analyze_target_goal("Cu------").chain
        specs = router.plan_chain_and_conveyor(
            (-9, 7), (-3, -1), 90, set(), chain, spine_dir=0
        )
        report = validate_route(specs, HUB)
        self.assertTrue(report["ok"], report["errors"])

    def test_cut_and_paint_route_is_accepted(self):
        router = ConveyorRouter()
        specs = router.plan_cut_and_paint_line(
            shape_patch_tile=(6, -7), color_patch_tile=(11, 52), hub_entry_tile=(1, 2),
            entry_direction=0, obstacles=set(), keep_half=1, rotation=0,
        )
        self.assertTrue(specs)
        report = validate_route(specs, HUB)
        self.assertTrue(report["ok"], report["errors"])


class TestBrokenRoutes(unittest.TestCase):
    def test_dead_end_belt_is_an_error(self):
        report = validate_route([belt(0, 10, 0), belt(0, 9, 0)], HUB)
        self.assertFalse(report["ok"])
        self.assertTrue(any("dead end" in e for e in report["errors"]), report["errors"])

    def test_overlapping_footprints_are_an_error(self):
        cutter = EntitySpec(building="cutter", x=0, y=10, rotation=0)
        other = EntitySpec(building="cutter", x=1, y=10, rotation=0)
        report = validate_route([cutter, other], HUB)
        self.assertFalse(report["ok"])
        self.assertTrue(any("overlap" in e for e in report["errors"]))

    def test_building_inside_the_hub_is_an_error(self):
        report = validate_route([belt(0, 1, 0)], HUB)
        self.assertFalse(report["ok"])
        self.assertTrue(any("inside the Hub" in e for e in report["errors"]))

    def test_cutter_discard_side_must_be_routed(self):
        router = ConveyorRouter()
        specs = router.plan_chain_and_conveyor(
            (-9, 7), (-3, -1), 90, set(), analyze_target_goal("Cu------").chain, spine_dir=0
        )
        # Drop the trash that swallows the unused half of the first cut.
        trimmed = [s for s in specs if not (s.building == "trash" and s.x == -8 and s.y == 4)]
        report = validate_route(trimmed, HUB)
        self.assertFalse(report["ok"])
        self.assertTrue(any("unrouted output" in e for e in report["errors"]), report["errors"])

    def test_empty_plan_is_refused(self):
        self.assertFalse(validate_route([], HUB)["ok"])


if __name__ == "__main__":
    unittest.main()
