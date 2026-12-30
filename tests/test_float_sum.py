"""Compare sum constraints on floats with exhaustive enumeration."""

import operator
from itertools import product

import pytest

from constraint import (
    BacktrackingSolver,
    ExactSumConstraint,
    MaxSumConstraint,
    MinSumConstraint,
    OptimizedBacktrackingSolver,
    Problem,
    RecursiveBacktrackingSolver,
)


@pytest.mark.parametrize(
    "constraint_type, predicate",
    [(ExactSumConstraint, operator.eq), (MinSumConstraint, operator.ge), (MaxSumConstraint, operator.le)],
)
@pytest.mark.parametrize(
    "values, bounds",
    [([0.1, 0.2, 0.7], [0.3, 0.4, 0.8, 0.9, 1]), ([-0.3, 0.1, 0.2], [-0.1, 0, 0.3]), ([1 / 3, 1 / 6, 1 / 7], [0.5, 1])],
)
@pytest.mark.parametrize("multipliers", [None, (1, 1, 1), (3, 1, -1), (0.1, 1, 2)])
@pytest.mark.parametrize("solver_type", [BacktrackingSolver, OptimizedBacktrackingSolver, RecursiveBacktrackingSolver])
@pytest.mark.parametrize("forwardcheck", [False, True])
def test_float_sum_matches_exhaustive_search(
    constraint_type, predicate, values, bounds, multipliers, solver_type, forwardcheck
):
    for bound in bounds:
        problem = Problem(solver_type(forwardcheck=forwardcheck))
        problem.addVariables(["x", "y", "z"], values)
        problem.addConstraint(constraint_type(bound, multipliers), ["x", "y", "z"])

        expected = {
            combination
            for combination in product(values, repeat=3)
            if predicate(round(sum(v * m for v, m in zip(combination, multipliers or (1, 1, 1))), 10), bound)
        }
        actual = {(solution["x"], solution["y"], solution["z"]) for solution in problem.getSolutions()}
        assert actual == expected, bound


def test_float_sum_strict_comparison():
    """The offset that the parser uses for strict comparisons must not be lost in the rounding tolerance."""
    values = [0.1, 0.2, 0.3]
    for restriction, expected in [
        ("a + b < 0.3", {(0.1, 0.1)}),
        ("a + b <= 0.3", {(0.1, 0.1), (0.1, 0.2), (0.2, 0.1)}),
        ("a + b > 0.5", {(0.3, 0.3)}),
        ("a + b >= 0.5", {(0.2, 0.3), (0.3, 0.2), (0.3, 0.3)}),
    ]:
        problem = Problem()
        problem.addVariables(["a", "b"], values)
        problem.addConstraint(restriction)
        assert {(solution["a"], solution["b"]) for solution in problem.getSolutions()} == expected, restriction
