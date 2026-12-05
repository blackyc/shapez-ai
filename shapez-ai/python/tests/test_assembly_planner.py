"""Tests for the stacker assembly compiler (quadrant decomposition + stack order)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from planner.shape_analyzer import (  # noqa: E402
    analyze_target_goal,
    apply_chain,
    paint_shape_code,
    plan_shape_assembly,
    single_quadrant_code,
    stack_shape_codes,
)


class TestQuadrantCodes(unittest.TestCase):
    def test_single_quadrant_positions(self):
        # Layer code order is TR, BR, BL, TL.
        self.assertEqual(single_quadrant_code("C", 0), "Cu------")
        self.assertEqual(single_quadrant_code("C", 1), "--Cu----")
        self.assertEqual(single_quadrant_code("C", 2), "----Cu--")
        self.assertEqual(single_quadrant_code("C", 3), "------Cu")

    def test_single_quadrant_rejects_bad_index(self):
        with self.assertRaises(ValueError):
            single_quadrant_code("C", 4)

    def test_paint_only_fills_occupied_quadrants(self):
        self.assertEqual(paint_shape_code("Cu------", "g"), "Cg------")
        self.assertEqual(paint_shape_code("Cu------", "u"), "Cu------")


class TestStackSimulation(unittest.TestCase):
    def test_top_fills_free_quadrants_of_base(self):
        merged = stack_shape_codes("Cg------", "------Sc")
        # TR green + TL cyan in the same layer, nothing stacked above anything.
        self.assertEqual(merged, "Cg----Sc")
        self.assertIn("Cg", merged)
        self.assertIn("Sc", merged)

    def test_top_goes_above_occupied_quadrant(self):
        merged = stack_shape_codes("Cg------", "Cg------")
        # Same quadrant stacked twice -> two layers.
        self.assertEqual(merged, "Cg------:Cg------")

    def test_layers_stack_in_order(self):
        base = "CgCgCgCg"
        top = "ScScScSc"
        self.assertEqual(stack_shape_codes(base, top), "CgCgCgCg:ScScScSc")

    def test_more_than_four_layers_is_refused(self):
        deep = ":".join(["CgCgCgCg"] * 4)
        self.assertIsNone(stack_shape_codes(deep, "CgCgCgCg"))


class TestAssemblyPlan(unittest.TestCase):
    def test_level11_decomposes_into_four_painted_quadrants(self):
        plan = plan_shape_assembly("CgScScCg")
        self.assertIsNotNone(plan)
        self.assertEqual(len(plan["atoms"]), 4)
        self.assertEqual(len(plan["merge_order"]), 3)
        quadrants = [(a["layer"], a["quadrant"]) for a in plan["atoms"]]
        self.assertEqual(quadrants, [(0, 0), (0, 1), (0, 2), (0, 3)])
        colors = {a["quadrant"]: a["color_code"] for a in plan["atoms"]}
        self.assertEqual(colors, {0: "g", 1: "c", 2: "c", 3: "g"})

    def test_every_atom_chain_reproduces_its_quadrant(self):
        plan = plan_shape_assembly("CgScScCg")
        for atom in plan["atoms"]:
            self.assertEqual(apply_chain(atom["raw"], atom["chain"]), atom["shape_code"])
            if atom["needs_painter"]:
                self.assertEqual(
                    paint_shape_code(atom["shape_code"], atom["color_code"]),
                    atom["colored_code"],
                )

    def test_level12_decomposes_into_eight_atoms(self):
        plan = plan_shape_assembly("CbCbCbRb:CwCwCwCw")
        self.assertIsNotNone(plan)
        self.assertEqual(len(plan["atoms"]), 8)
        self.assertEqual(len(plan["merge_order"]), 7)
        self.assertEqual(plan["atoms"][0]["layer"], 0)
        self.assertEqual(plan["atoms"][-1]["layer"], 1)

    def test_single_atom_goal_is_not_an_assembly(self):
        self.assertIsNone(plan_shape_assembly("Cu------"))

    def test_bad_code_is_refused(self):
        self.assertIsNone(plan_shape_assembly("nonsense"))


class TestAnalyzerRoutesAssembly(unittest.TestCase):
    def test_level11_is_assemble(self):
        req = analyze_target_goal("CgScScCg")
        self.assertEqual(req.op_type, "assemble")
        self.assertIsNotNone(req.assembly)

    def test_level12_is_assemble(self):
        self.assertEqual(analyze_target_goal("CbCbCbRb:CwCwCwCw").op_type, "assemble")

    def test_existing_branches_unchanged(self):
        self.assertEqual(analyze_target_goal("ScScScSc").op_type, "mix_and_paint")
        self.assertEqual(analyze_target_goal("Cu------").op_type, "chain")
        self.assertEqual(analyze_target_goal("RbRb----").op_type, "cut_and_paint")
        self.assertEqual(analyze_target_goal("CuCuCuCu").op_type, "raw")


if __name__ == "__main__":
    unittest.main()
