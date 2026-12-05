"""Underground belts (tunnels): pairing geometry and topology checks."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from bridge.protocol import EntitySpec
from planner.route_validator import validate_route
from planner.router import ConveyorRouter, plan_tunnel, tunnel_rotation

HUB = {(-2, -2), (-1, -2), (0, -2), (1, -2), (-2, -1), (-1, -1), (0, -1), (1, -1),
       (-2, 0), (-1, 0), (0, 0), (1, 0), (-2, 1), (-1, 1), (0, 1), (1, 1)}


def belt(x, y, rotation=0, variant=0):
    return EntitySpec(building="belt", x=x, y=y, rotation=rotation, rotationVariant=variant)


class TestTunnelGeometry(unittest.TestCase):
    def test_rotation_follows_travel_direction(self):
        self.assertEqual(tunnel_rotation((0, 0), (4, 0)), 90)     # east
        self.assertEqual(tunnel_rotation((0, 0), (-4, 0)), 270)   # west
        self.assertEqual(tunnel_rotation((0, 0), (0, -4)), 0)     # north
        self.assertEqual(tunnel_rotation((0, 0), (0, 4)), 180)    # south
        self.assertIsNone(tunnel_rotation((0, 0), (2, 2)))        # diagonal
        self.assertIsNone(tunnel_rotation((0, 0), (0, 0)))        # zero length

    def test_pair_uses_same_rotation_and_variant_flag(self):
        specs = plan_tunnel((10, 10), (14, 10))
        self.assertEqual(len(specs), 2)
        sender, receiver = specs
        self.assertEqual(sender.building, "underground_belt")
        self.assertEqual((sender.x, sender.y), (10, 10))
        self.assertEqual(sender.rotation, 90)
        self.assertEqual(sender.rotationVariant, 0)
        self.assertEqual((receiver.x, receiver.y), (14, 10))
        self.assertEqual(receiver.rotation, 90)          # same rotation, not 270
        self.assertEqual(receiver.rotationVariant, 1)

    def test_length_limits(self):
        self.assertIsNotNone(plan_tunnel((0, 0), (5, 0)))     # tier 0 max is 5
        self.assertIsNone(plan_tunnel((0, 0), (6, 0)))
        self.assertIsNotNone(plan_tunnel((0, 0), (9, 0), tier=1))
        self.assertIsNone(plan_tunnel((0, 0), (10, 0), tier=1))


class TestTunnelTopology(unittest.TestCase):
    def _line(self, tunnel_specs, tail_rotation=90):
        # miner(20,20) -> belt(21,20) -> tunnel(22,20)..(26,20) -> belt(27,20) -> trash(28,20)
        specs = [
            EntitySpec(building="miner", x=20, y=20, rotation=90),
            belt(21, 20, 90),
        ]
        specs.extend(tunnel_specs)
        specs.append(belt(27, 20, tail_rotation))
        specs.append(EntitySpec(building="trash", x=28, y=20, rotation=0))
        return specs

    def test_paired_tunnel_route_is_accepted(self):
        report = validate_route(self._line(plan_tunnel((22, 20), (26, 20))), HUB)
        self.assertTrue(report["ok"], report["errors"])

    def test_unpaired_sender_is_rejected(self):
        specs = self._line(plan_tunnel((22, 20), (26, 20)))[:3]  # drop receiver + tail
        specs.extend([belt(23, 20, 90), belt(24, 20, 90)])
        report = validate_route(specs, HUB)
        self.assertFalse(report["ok"])
        self.assertTrue(any("unpaired tunnel" in e for e in report["errors"]), report["errors"])

    def test_tunnel_exit_pushing_into_empty_space_is_rejected(self):
        specs = [
            EntitySpec(building="miner", x=20, y=20, rotation=90),
            belt(21, 20, 90),
        ]
        specs.extend(plan_tunnel((22, 20), (26, 20)))
        report = validate_route(specs, HUB)
        self.assertFalse(report["ok"])
        self.assertTrue(any("unrouted tunnel" in e for e in report["errors"]), report["errors"])

    def test_belt_feeding_a_receiver_is_rejected(self):
        specs = [
            EntitySpec(building="miner", x=30, y=20, rotation=90),
            belt(31, 20, 90),
            belt(32, 20, 90),
        ]
        specs.extend(plan_tunnel((33, 20), (37, 20)))
        specs.extend([belt(38, 20, 90), EntitySpec(building="trash", x=39, y=20, rotation=0)])
        # Extra belt trying to feed the receiver tile (37,20) directly.
        specs.append(belt(37, 21, 0))
        report = validate_route(specs, HUB)
        self.assertFalse(report["ok"])
        self.assertTrue(any("wrong side" in e or "neither carries" in e
                            for e in report["errors"]), report["errors"])


class TestRouterStillRoutes(unittest.TestCase):
    def test_cut_and_paint_route_unaffected(self):
        router = ConveyorRouter()
        specs = router.plan_cut_and_paint_line(
            shape_patch_tile=(6, -7), color_patch_tile=(11, 52),
            hub_entry_tile=(1, 2), entry_direction=0, obstacles=set(),
            keep_half=1, rotation=0,
        )
        self.assertTrue(specs)
        self.assertTrue(validate_route(specs, HUB)["ok"])


if __name__ == "__main__":
    unittest.main()
