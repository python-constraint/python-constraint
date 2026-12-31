"""Compare weighted sum constraints with exhaustive enumeration."""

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
)


@pytest.mark.parametrize(
    "constraint_type, predicate",
    [(ExactSumConstraint, operator.eq), (MinSumConstraint, operator.ge), (MaxSumConstraint, operator.le)],
)
@pytest.mark.parametrize("multipliers", [(-1, 1), (-1, -2), (-0.5, 1), (0, -1), (1, 2)])
@pytest.mark.parametrize("bound", [-2, 0, 2])
@pytest.mark.parametrize("solver_type", [BacktrackingSolver, OptimizedBacktrackingSolver])
@pytest.mark.parametrize("forwardcheck", [False, True])
def test_weighted_sum_matches_exhaustive_search(constraint_type, predicate, multipliers, bound, solver_type, forwardcheck):
    values = [-2, 0, 1, 2]
    problem = Problem(solver_type(forwardcheck=forwardcheck))
    problem.addVariables(["x", "y"], values)
    problem.addConstraint(constraint_type(bound, multipliers), ["x", "y"])

    expected = {
        (x, y) for x, y in product(values, repeat=2) if predicate(x * multipliers[0] + y * multipliers[1], bound)
    }
    actual = {(solution["x"], solution["y"]) for solution in problem.getSolutions()}
    assert actual == expected


@pytest.mark.parametrize("constraint_type", [ExactSumConstraint, MinSumConstraint, MaxSumConstraint])
def test_integer_preprocessing_uses_bounded_passes(constraint_type):
    """Count variable visits so the check is independent of machine speed."""
    class Variables(list):
        visits = 0

        def __iter__(self):
            for variable in super().__iter__():
                self.visits += 1
                yield variable

    variables = Variables(range(128))
    domains = {i: [0, 1] for i in range(128)}
    rule = constraint_type(64, [1, -1] * 64)
    rule.preProcess(variables, domains, [], {})
    assert variables.visits < 20 * len(variables)
    if constraint_type is MaxSumConstraint:
        assert all(domain == [0, 1] for domain in domains.values())
    else:
        assert all(domain == [1 - i % 2] for i, domain in domains.items())


def test_excluding_large_float_keeps_small_terms():
    """Total minus the large coefficient would lose the other contribution."""
    domains = {"x": [0, 1], "y": [0, 1]}
    MinSumConstraint(1, [1e20, 1]).preProcess(["x", "y"], domains, [], {})
    assert domains["x"] == [0, 1]
