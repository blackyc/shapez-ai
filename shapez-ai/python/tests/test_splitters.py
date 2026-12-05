"""Splitters and mergers (balancer variants): 1-in/2-out and 2-in/1-out routing."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from bridge.protocol import EntitySpec
from planner.route_validator import validate_route
from planner.router import (
    SPLITTER_VARIANTS,
    plan_fanout,
    plan_merger,
    plan_splitter,
    splitter_geometry,
)

HUB = {(-2, -2), (-1, -2), (0, -2), (1, -2), (-2, -1), (-1, -1), (0, -1), (1, -1),
       (-2, 0), (-1, 0), (0, 0), (1, 0), (-2, 1), (-1, 1), (0, 1), (1, 1)}


def belt(x, y, rotation=0, variant=0):
    return EntitySpec(building="belt", x=x, y=y, rotation=rotation, rotationVariant=variant)


class TestSplitterGeometry(unittest.TestCase):
    def test_front_side_ports_northwards(self):
        geo = splitter_geometry(10, 10, 0, "splitter")
        self.assertEqual(geo["back"], (10, 11))    # fed from the south
        self.assertEqual(geo["front"], (10, 9))    # out north
        self.assertEqual(geo["side"], (11, 10))    # out east
        # Calibrated live: a splitter pushes out to its side, so the belt on the
        # side tile travels AWAY from it -- east (90) for a northward splitter.
        self.assertEqual(geo["side_rotation"], 90)

    def test_inverse_splits_to_the_west(self):
        geo = splitter_geometry(10, 10, 0, "splitter-inverse")
        self.assertEqual(geo["side"], (9, 10))
        self.assertEqual(geo["side_rotation"], 270)  # belt carries items westwards

    def test_rotation_turns_the_ports(self):
        geo = splitter_geometry(10, 10, 90, "splitter")  # travel east
        self.assertEqual(geo["back"], (9, 10))
        self.assertEqual(geo["front"], (11, 10))
        self.assertEqual(geo["side"], (10, 11))

    def test_merger_ports(self):
        geo = splitter_geometry(10, 10, 0, "merger")
        self.assertEqual(geo["back"], (10, 11))
        self.assertEqual(geo["side"], (11, 10))
        self.assertEqual(geo["front"], (10, 9))
        # A merger pulls its side feed in, so that belt travels TOWARDS it (west).
        self.assertEqual(geo["side_rotation"], 270)

    def test_plan_splitter_places_one_tile_building(self):
        specs, outputs = plan_splitter((10, 11), 0)
        self.assertEqual(len(specs), 1)
        spec = specs[0]
        self.assertEqual((spec.building, spec.x, spec.y, spec.rotation), ("balancer", 10, 10, 0))
        self.assertEqual(spec.variant, "splitter")
        self.assertEqual(outputs, [(10, 9), (11, 10)])

    def test_plan_splitter_rejects_blocked_or_unknown(self):
        self.assertIsNone(plan_splitter((10, 11), 0, obstacles={(10, 10)}))
        self.assertIsNone(plan_splitter((10, 11), 0, variant="merger"))


class TestSplitterTopology(unittest.TestCase):
    def _fanout(self):
        # miner(20,20) -> belt(20,19) -> splitter(20,18) -> lanes north (20,17) and east (21,18)
        specs = [
            EntitySpec(building="miner", x=20, y=20, rotation=0),
            belt(20, 19, 0),
        ]
        split_specs, outputs = plan_splitter((20, 19), 0)
        specs.extend(split_specs)
        north, east = outputs
        specs.append(belt(north[0], north[1], 0))
        specs.append(EntitySpec(building="trash", x=north[0], y=north[1] - 1, rotation=0))
        specs.append(belt(east[0], east[1], 90))
        specs.append(EntitySpec(building="trash", x=east[0] + 1, y=east[1], rotation=0))
        return specs

    def test_fanout_route_is_accepted(self):
        report = validate_route(self._fanout(), HUB)
        self.assertTrue(report["ok"], report["errors"])

    def test_splitter_ejects_into_empty_space(self):
        specs = [EntitySpec(building="miner", x=20, y=20, rotation=0), belt(20, 19, 0)]
        split_specs, _ = plan_splitter((20, 19), 0)
        specs.extend(split_specs)
        report = validate_route(specs, HUB)
        self.assertFalse(report["ok"])
        self.assertTrue(any("unrouted output" in e for e in report["errors"]), report["errors"])

    def test_merger_route_is_accepted(self):
        # main feed from the south, side feed from the east, out north
        specs = [
            EntitySpec(building="miner", x=30, y=20, rotation=0),
            belt(30, 19, 0),
        ]
        merger_specs, out = plan_merger((30, 19), 0)
        specs.extend(merger_specs)
        specs.append(belt(31, 18, 270))   # east side belt feeding the merger westwards
        specs.append(belt(out[0], out[1], 0))
        specs.append(EntitySpec(building="trash", x=out[0], y=out[1] - 1, rotation=0))
        report = validate_route(specs, HUB)
        self.assertTrue(report["ok"], report["errors"])

    def test_merger_side_feed_from_wrong_side_is_rejected(self):
        specs = [EntitySpec(building="miner", x=30, y=20, rotation=0), belt(30, 19, 0)]
        merger_specs, out = plan_merger((30, 19), 0)
        specs.extend(merger_specs)
        specs.append(belt(29, 18, 90))    # west side belt trying to push east into the merger
        specs.append(belt(out[0], out[1], 0))
        specs.append(EntitySpec(building="trash", x=out[0], y=out[1] - 1, rotation=0))
        report = validate_route(specs, HUB)
        self.assertFalse(report["ok"])


class TestFanout(unittest.TestCase):
    def test_three_lanes_take_two_splitters(self):
        specs, branches = plan_fanout((20, 19), 0, 3)
        self.assertEqual(len(specs), 3)
        self.assertEqual([(s.building, s.x, s.y, s.rotation) for s in specs],
                         [("balancer", 20, 18, 0), ("belt", 21, 18, 90),
                          ("balancer", 22, 18, 90)])
        self.assertEqual(branches, [((20, 17), 0), ((23, 18), 90), ((22, 19), 180)])

    def test_true_count_lanes(self):
        for count in (2, 3, 4):
            specs, branches = plan_fanout((20, 19), 0, count)
            self.assertEqual(len([s for s in specs if s.building == "balancer"]), count - 1)
            self.assertEqual(len(branches), count)

    def test_blocked_side_tile_aborts(self):
        self.assertIsNone(plan_fanout((20, 19), 0, 4, obstacles={(21, 18)}))
        self.assertIsNone(plan_fanout((20, 19), 0, 1))
        self.assertIsNone(plan_fanout((20, 19), 0, 2, variant="merger"))

    def test_fanout_with_every_lane_trashed_validates(self):
        specs = [EntitySpec(building="miner", x=20, y=20, rotation=0), belt(20, 19, 0)]
        split_specs, branches = plan_fanout((20, 19), 0, 3)
        specs.extend(split_specs)
        for tile, rotation in branches:
            specs.append(belt(tile[0], tile[1], rotation))
            direction = {0: (0, -1), 90: (1, 0), 180: (0, 1), 270: (-1, 0)}[rotation]
            specs.append(EntitySpec(building="trash", x=tile[0] + direction[0],
                                    y=tile[1] + direction[1], rotation=0))
        report = validate_route(specs, HUB)
        self.assertTrue(report["ok"], report["errors"])

    def test_unclaimed_lane_is_rejected(self):
        specs = [EntitySpec(building="miner", x=20, y=20, rotation=0), belt(20, 19, 0)]
        split_specs, branches = plan_fanout((20, 19), 0, 3)
        specs.extend(split_specs)
        for tile, rotation in branches[:2]:
            specs.append(belt(tile[0], tile[1], rotation))
            direction = {0: (0, -1), 90: (1, 0), 180: (0, 1), 270: (-1, 0)}[rotation]
            specs.append(EntitySpec(building="trash", x=tile[0] + direction[0],
                                    y=tile[1] + direction[1], rotation=0))
        report = validate_route(specs, HUB)
        self.assertFalse(report["ok"])
        self.assertTrue(any("unrouted output" in e for e in report["errors"]), report["errors"])


class TestSplitterLaneDirection(unittest.TestCase):
    def test_side_belt_travelling_the_wrong_way_is_rejected(self):
        specs = [EntitySpec(building="miner", x=20, y=20, rotation=0), belt(20, 19, 0)]
        split_specs, outputs = plan_splitter((20, 19), 0)
        specs.extend(split_specs)
        north, east = outputs
        specs.append(belt(north[0], north[1], 0))
        specs.append(EntitySpec(building="trash", x=north[0], y=north[1] - 1, rotation=0))
        specs.append(belt(east[0], east[1], 270))          # wrong way: travels west
        specs.append(EntitySpec(building="trash", x=east[0] - 1, y=east[1], rotation=0))
        report = validate_route(specs, HUB)
        self.assertFalse(report["ok"])
        self.assertTrue(
            any("travels 270 instead of 90" in e for e in report["errors"]),
            report["errors"],
        )


class TestExistingRoutesStillValid(unittest.TestCase):
    def test_splitter_variants_constant(self):
        self.assertEqual(set(SPLITTER_VARIANTS), {"splitter", "splitter-inverse"})


if __name__ == "__main__":
    unittest.main()
