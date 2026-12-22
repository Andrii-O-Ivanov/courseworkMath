"""Модульні тести розв'язувача. Запуск: python -m unittest discover -s tests -v"""

import os
import sys
import unittest
from fractions import Fraction

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from simplex import LinearProblem, solve, OPTIMAL, INFEASIBLE, UNBOUNDED  # noqa: E402
from model import MechanismTask, solve_task, variant_task  # noqa: E402
from fraction_utils import to_fraction  # noqa: E402


class VariantTest(unittest.TestCase):
    def test_variant_optimal_plan(self):
        plan, solution = solve_task(variant_task())
        self.assertEqual(solution.status, OPTIMAL)
        self.assertEqual(plan.total_volume, 47800)
        self.assertEqual(plan.hours, [[0, 0, 400], [0, 0, 300], [280, 0, 0]])
        self.assertEqual(plan.total_cost, 4100)
        self.assertEqual(plan.dual_prices, [40, 50, 60])
        self.assertEqual(len(solution.steps), 4)

    def test_min_volume_constraints(self):
        task = variant_task()
        task.min_volume = [Fraction(3000), Fraction(4000), Fraction(5000)]
        plan, solution = solve_task(task)
        self.assertEqual(solution.status, OPTIMAL)
        for j, need in enumerate(task.min_volume):
            done = sum(plan.volume[i][j] for i in range(task.m))
            self.assertGreaterEqual(done, need)
        self.assertEqual(plan.total_volume, 45800)

    def test_budget_constraint(self):
        task = variant_task()
        task.budget = Fraction(3000)
        plan, _ = solve_task(task)
        self.assertLessEqual(plan.total_cost, 3000)

    def test_infeasible_volumes(self):
        task = variant_task()
        task.min_volume = [Fraction(20000), Fraction(20000), Fraction(20000)]
        plan, solution = solve_task(task)
        self.assertIsNone(plan)
        self.assertEqual(solution.status, INFEASIBLE)

    def test_negative_data_rejected(self):
        with self.assertRaises(ValueError):
            MechanismTask([[1, -2]], [[1, 1]], [10])


class GeneralLpTest(unittest.TestCase):
    def test_two_variables(self):
        # max 3x1 + 5x2;  x1 <= 4;  2x2 <= 12;  3x1 + 2x2 <= 18  ->  x = (2, 6), F = 36
        p = LinearProblem([3, 5], [[1, 0], [0, 2], [3, 2]], ["<="] * 3, [4, 12, 18])
        s = solve(p)
        self.assertEqual((s.values["x1"], s.values["x2"], s.objective_value), (2, 6, 36))

    def test_minimization_with_ge(self):
        # min 2x1 + 3x2;  x1 + x2 >= 4;  x1 + 3x2 >= 6  ->  x = (3, 1), F = 9
        p = LinearProblem([2, 3], [[1, 1], [1, 3]], [">=", ">="], [4, 6], "min")
        s = solve(p)
        self.assertEqual(s.objective_value, 9)
        self.assertEqual((s.values["x1"], s.values["x2"]), (3, 1))

    def test_equality_and_negative_rhs(self):
        # max x1 + x2;  x1 - x2 = -2  (x2 = x1 + 2);  x1 + x2 <= 6  ->  F = 6
        p = LinearProblem([1, 1], [[1, -1], [1, 1]], ["=", "<="], [-2, 6])
        s = solve(p)
        self.assertEqual(s.objective_value, 6)
        self.assertEqual(s.values["x2"] - s.values["x1"], 2)

    def test_unbounded(self):
        p = LinearProblem([1, 1], [[1, -1]], ["<="], [1])
        self.assertEqual(solve(p).status, UNBOUNDED)

    def test_fraction_parsing(self):
        self.assertEqual(to_fraction("2,5"), Fraction(5, 2))
        self.assertEqual(to_fraction("3/4"), Fraction(3, 4))
        with self.assertRaises(ValueError):
            to_fraction("abc")


if __name__ == "__main__":
    unittest.main()
