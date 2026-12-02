"""Unit tests for planner.objectives (stdlib unittest)."""
import unittest

from planner.objectives import detect_objectives, summarize


STATE = {
    "level": 6,
    "goal": {"shape": "Cu------", "required": 270, "delivered": 30},
    "unlockedBuildings": ["belt", "cutter", "rotater"],
}

UPGRADES = {
    "currentLevels": {"belt": 1, "miner": 1, "processors": 0, "painting": 0},
    "canUnlock": {"belt": True, "miner": False, "processors": False, "painting": False},
    "requirements": {
        "belt": {"tier": 2, "required": [{"shape": "CuCuCuCu", "amount": 75}], "improvement": 0.5},
        "miner": {"tier": 2, "required": [{"shape": "RuRuRuRu", "amount": 300}], "improvement": 0.5},
        "processors": {"tier": 1, "required": [{"shape": "CuCuCuCu", "amount": 100}], "improvement": 0.5},
    },
}


class ObjectiveTests(unittest.TestCase):
    def test_level_objective_has_remaining_and_progress(self):
        result = detect_objectives(STATE, UPGRADES)
        level = result["primary"]
        self.assertEqual(level["type"], "level")
        self.assertEqual(level["remaining"], 240)
        self.assertAlmostEqual(level["progress"], 30 / 270, places=3)
        self.assertFalse(level["throughput_only"])

    def test_upgrades_are_detected_with_requirements(self):
        result = detect_objectives(STATE, UPGRADES)
        upgrades = [o for o in result["objectives"] if o["type"] == "upgrade"]
        self.assertEqual(len(upgrades), 3)
        belt = next(o for o in upgrades if o["key"] == "belt")
        self.assertEqual(belt["tier"], 2)
        self.assertEqual(belt["total_amount"], 75)
        self.assertTrue(belt["unlockable"])
        self.assertEqual([o["priority"] for o in result["objectives"]], [0, 1, 2, 3])

    def test_missing_upgrade_payload_is_tolerated(self):
        result = detect_objectives(STATE)
        self.assertEqual(len(result["objectives"]), 1)
        self.assertIsNone(result["suggested_next_upgrade"])

    def test_summary_line(self):
        self.assertEqual(summarize(detect_objectives(STATE, UPGRADES)), "第 6 关：Cu------ 30/270")

    def test_throughput_only_flag(self):
        state = {"level": 14, "goal": {"shape": "--Cg----", "required": 8, "delivered": 0, "throughputOnly": True}}
        result = detect_objectives(state)
        self.assertTrue(result["primary"]["throughput_only"])


if __name__ == "__main__":
    unittest.main()
