import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from planner.router import ConveyorRouter


class TestLongPathBudget(unittest.TestCase):
    """A* must reach distant patches, not just the ones beside the Hub."""

    def setUp(self):
        self.router = ConveyorRouter()

    def test_long_straight_run_succeeds_with_small_budget(self):
        # Start outside the Hub: (0, 0) itself is a Hub tile, so a route from there
        # is legitimately impossible regardless of budget.
        path = self.router.find_path((5, 5), (125, 5), set(), max_search=4000)
        self.assertIsNotNone(path)
        self.assertEqual(path[0], (5, 5))
        self.assertEqual(path[-1], (125, 5))
        self.assertEqual(len(path), 121)

    def test_far_patch_route_succeeds(self):
        # The level 9 dye veins sit ~90 tiles from the Hub; this used to return None.
        path = self.router.find_path((71, -23), (0, 2), set(), max_search=4000)
        self.assertIsNotNone(path)
        self.assertLess(len(path), 200)

    def test_walled_off_goal_still_terminates(self):
        wall = {(x, 5) for x in range(-20, 21)}
        self.assertIsNone(self.router.find_path((0, 0), (0, 10), wall, max_search=500))


if __name__ == "__main__":
    unittest.main()
