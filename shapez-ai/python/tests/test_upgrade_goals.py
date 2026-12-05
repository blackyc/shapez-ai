"""Upgrade-tier goals: choosing the next shape the Hub storage still needs."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from planner.upgrades import choose_upgrade_target, is_producible, parse_requirements  # noqa: E402

PAYLOAD = {
    "currentLevels": {"belt": 1, "miner": 1, "processors": 0, "painting": 0},
    "requirements": {
        "belt": {"tier": 2, "required": [{"shape": "CuCuCuCu", "amount": 75},
                                        {"shape": "--CuCu--", "amount": 500}]},
        "miner": {"tier": 2, "required": [{"shape": "RuRuRuRu", "amount": 740},
                                         {"shape": "Cu------", "amount": 800}]},
        "processors": {"tier": 1, "required": [{"shape": "SuSuSuSu", "amount": 500}]},
        "painting": {"tier": 1, "required": [{"shape": "RbRb----", "amount": 600}]},
    },
    "storedShapes": {"CuCuCuCu": 70, "RuRuRuRu": 3833, "SuSuSuSu": 0, "RbRb----": 484},
}


class TestParseRequirements(unittest.TestCase):
    def test_flattens_every_required_shape_with_its_deficit(self):
        rows = parse_requirements(PAYLOAD)
        self.assertEqual(len(rows), 6)
        by_shape = {row["shape"]: row for row in rows}
        self.assertEqual(by_shape["CuCuCuCu"]["deficit"], 5)
        self.assertEqual(by_shape["RuRuRuRu"]["deficit"], 0)  # already stored enough
        self.assertEqual(by_shape["--CuCu--"]["deficit"], 500)
        self.assertEqual(by_shape["Cu------"]["tier"], 2)

    def test_missing_or_broken_payload_is_empty(self):
        self.assertEqual(parse_requirements(None), [])
        self.assertEqual(parse_requirements({}), [])
        self.assertEqual(parse_requirements({"requirements": {"belt": "nope"}}), [])

    def test_zero_amounts_are_dropped(self):
        rows = parse_requirements({"requirements": {"belt": {"tier": 1, "required": [
            {"shape": "CuCuCuCu", "amount": 0}]}}})
        self.assertEqual(rows, [])


class TestProducibility(unittest.TestCase):
    def test_raw_shape_needs_its_vein(self):
        self.assertTrue(is_producible("CuCuCuCu", {"CuCuCuCu"}, False))
        self.assertFalse(is_producible("CuCuCuCu", {"RuRuRuRu"}, False))

    def test_cut_shape_needs_the_raw_vein(self):
        self.assertTrue(is_producible("--CuCu--", {"CuCuCuCu"}, False))
        self.assertFalse(is_producible("--CuCu--", {"SuSuSuSu"}, False))

    def test_multi_quadrant_goal_is_not_producible_yet(self):
        self.assertFalse(is_producible("CgScScCg", {"CuCuCuCu", "SuSuSuSu"}, True))

    def test_cut_and_paint_needs_a_colour_patch(self):
        self.assertTrue(is_producible("RbRb----", {"RuRuRuRu"}, True))
        self.assertFalse(is_producible("RbRb----", {"RuRuRuRu"}, False))


class TestChooseUpgradeTarget(unittest.TestCase):
    def test_picks_the_smallest_feasible_deficit(self):
        # CuCuCuCu needs only 5 more and its vein exists -> cheapest finish.
        chosen = choose_upgrade_target(PAYLOAD, {"CuCuCuCu", "SuSuSuSu"}, True)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["shape"], "CuCuCuCu")
        self.assertEqual(chosen["deficit"], 5)

    def test_ignores_shapes_whose_vein_is_missing(self):
        chosen = choose_upgrade_target(PAYLOAD, {"SuSuSuSu"}, True)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["shape"], "SuSuSuSu")

    def test_returns_none_when_nothing_is_pending(self):
        finished = {
            "requirements": {"belt": {"tier": 2, "required": [{"shape": "CuCuCuCu", "amount": 75}]}},
            "storedShapes": {"CuCuCuCu": 999},
        }
        self.assertIsNone(choose_upgrade_target(finished, {"CuCuCuCu"}, False))

    def test_returns_none_when_no_pending_shape_is_producible(self):
        self.assertIsNone(choose_upgrade_target(PAYLOAD, {"XuXuXuXu"}, False))


if __name__ == "__main__":
    unittest.main()
