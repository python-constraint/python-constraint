"""Bounds for variable-target products with signed domains."""

from itertools import product
from math import prod

import pytest

from constraint import Domain, VariableExactProdConstraint, VariableMaxProdConstraint, VariableMinProdConstraint


@pytest.mark.parametrize(
    "constraint", [VariableExactProdConstraint, VariableMinProdConstraint, VariableMaxProdConstraint]
)
def test_product_extrema(constraint):
    """Check the bounds used for pruning against complete enumeration."""
    domains = {"x": [-3, 2], "y": [-2, 0, 5], "z": [-7, -4]}
    variables = list(domains)
    rule = constraint("t", variables)
    for exclude in [None, *variables]:
        factors = [domain for name, domain in domains.items() if name != exclude]
        values = [prod(row) for row in product(*factors)]
        assert rule._get_product_bounds(domains, exclude) == (min(values), max(values))


def test_forward_check_with_negative_assigned_factor():
    """An assigned negative factor reverses the order of the two bounds."""
    for constraint, expected in [(VariableMinProdConstraint, [-3]), (VariableMaxProdConstraint, [1])]:
        rule = constraint("t", ["x", "y", "z"])
        domains = {"x": Domain([-2]), "y": Domain([-3, 1]), "z": Domain([1, 5])}
        assert rule(["t", "x", "y", "z"], domains, {"t": 2, "x": -2}, forwardcheck=True)
        assert list(domains["y"]) == expected


def test_partial_product_work():
    """Bound the multiplication count without relying on timing."""
    class Factor(int):
        calls = 0

        def __rmul__(self, other):
            Factor.calls += 1
            return other * int(self)

    domains = {i: [Factor(-2), Factor(3)] for i in range(10)}
    rule = VariableExactProdConstraint("t", list(domains))
    assert rule(list(domains), domains, {"t": 1})
    assert Factor.calls <= 4 * len(domains)
