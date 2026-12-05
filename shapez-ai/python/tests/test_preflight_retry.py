"""Preflight rejection recovery: the bridge names the offending tile, the
orchestrator turns it into an obstacle and replans instead of giving up."""

import asyncio
import inspect
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from main import ShapezAiOrchestrator, _ReplanRequest


class TestBlockedTileParsing(unittest.TestCase):
    def test_parses_the_tile_out_of_a_bridge_rejection(self):
        res = {"valid": False, "failedIndex": 1,
               "reason": "Tile occupied or invalid at (7, 6) for miner"}
        self.assertEqual(ShapezAiOrchestrator._blocked_tile_from_preflight(res), (7, 6))

    def test_parses_negative_coordinates(self):
        res = {"valid": False, "reason": "Tile occupied or invalid at (-12, -5) for cutter"}
        self.assertEqual(ShapezAiOrchestrator._blocked_tile_from_preflight(res), (-12, -5))

    def test_unparsable_reason_yields_none(self):
        self.assertIsNone(ShapezAiOrchestrator._blocked_tile_from_preflight({"valid": False}))
        self.assertIsNone(ShapezAiOrchestrator._blocked_tile_from_preflight(None))

    def test_retry_budget_is_bounded(self):
        self.assertGreaterEqual(ShapezAiOrchestrator.MAX_PREFLIGHT_RETRIES, 1)
        self.assertLessEqual(ShapezAiOrchestrator.MAX_PREFLIGHT_RETRIES, 5)

class TestExecuteBatchRecovery(unittest.TestCase):
    """preflight can accept a tile that execute_batch then refuses."""

    def test_parses_the_tile_out_of_a_placement_failure(self):
        detail = "Placement returned null at index 86 (belt at 1, 2)"
        self.assertEqual(
            ShapezAiOrchestrator._blocked_tile_from_preflight({"reason": detail}), (1, 2)
        )


class TestReplanRequest(unittest.TestCase):
    def test_carries_the_tiles(self):
        req = _ReplanRequest([(1, 2)])
        self.assertEqual(req.tiles, {(1, 2)})


class TestNoDeadlock(unittest.TestCase):
    """The retry must not recurse: the body holds a non-reentrant asyncio.Lock."""

    def test_inner_cycle_never_calls_the_public_entry_point(self):
        source = inspect.getsource(ShapezAiOrchestrator._plan_and_build_once)
        self.assertNotIn("self.plan_and_build_factory(", source)
        self.assertIn("_ReplanRequest", source)

    def test_wrapper_does_not_take_the_lock(self):
        source = inspect.getsource(ShapezAiOrchestrator.plan_and_build_factory)
        self.assertNotIn("async with self.planning_lock", source)
        self.assertIn("_plan_and_build_once", source)

class TestAdoption(unittest.TestCase):
    """An AI restart must not duplicate a factory that is already delivering."""

    def _bare(self):
        orch = object.__new__(ShapezAiOrchestrator)
        orch.adopted_level = None
        orch._adopted_last_delivered = 0
        orch._adopted_last_change = 0.0
        orch.state = "IDLE"
        orch.plan_build_calls = 0

        async def _fake_plan(*a, **k):
            orch.plan_build_calls += 1

        orch.plan_and_build_factory = _fake_plan
        return orch

    def test_adopts_a_level_that_already_delivers(self):
        orch = self._bare()
        orch._adopt_existing_production(8, "RbRb----", {"delivered": 64, "required": 480})
        self.assertEqual(orch.adopted_level, 8)
        self.assertEqual(orch._adopted_last_delivered, 64)
        self.assertEqual(orch.state, "VERIFYING_PRODUCTION")

    def test_progress_keeps_the_adopted_factory(self):
        orch = self._bare()

        async def run():
            orch._adopt_existing_production(8, "RbRb----", {"delivered": 64, "required": 480})
            await orch._track_adopted_production(8, 70, 480)

        asyncio.run(run())
        self.assertEqual(orch.adopted_level, 8)
        self.assertEqual(orch._adopted_last_delivered, 70)
        self.assertEqual(orch.state, "MONITORING_PROGRESS")
        self.assertEqual(orch.plan_build_calls, 0)

    def test_a_real_stall_drops_adoption_and_replans(self):
        orch = self._bare()

        async def run():
            orch._adopt_existing_production(8, "RbRb----", {"delivered": 64, "required": 480})
            orch._adopted_last_change = time.time() - (orch.ADOPTION_STALL_SECONDS + 5)
            await orch._track_adopted_production(8, 64, 480)
            await asyncio.sleep(0)

        asyncio.run(run())
        self.assertIsNone(orch.adopted_level)
        self.assertEqual(orch.plan_build_calls, 1)


if __name__ == "__main__":
    unittest.main()
