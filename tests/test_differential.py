"""Differential tests: compare solver output against brute-force enumeration.

Every test in this module builds a small problem, enumerates the full Cartesian product of the domains
to obtain the reference set of solutions, and checks that every solver returns exactly that set.

Known deviations are listed in the ``KNOWN_*`` dictionaries below and marked as strict expected failures.
When a fix lands, the corresponding test starts to pass unexpectedly and fails the run: remove the entry then.
"""

import itertools
import operator
import warnings
from functools import reduce

import pytest

from constraint import (
    AllDifferentConstraint,
    AllEqualConstraint,
    BacktrackingSolver,
    ExactProdConstraint,
    ExactSumConstraint,
    FunctionConstraint,
    InSetConstraint,
    MaxProdConstraint,
    MaxSumConstraint,
    MinProdConstraint,
    MinSumConstraint,
    NotInSetConstraint,
    OptimizedBacktrackingSolver,
    ParallelSolver,
    Problem,
    RecursiveBacktrackingSolver,
    SomeInSetConstraint,
    SomeNotInSetConstraint,
    VariableExactProdConstraint,
    VariableExactSumConstraint,
    VariableMaxProdConstraint,
    VariableMaxSumConstraint,
    VariableMinProdConstraint,
    VariableMinSumConstraint,
    compile_to_constraints,
)

# ----------------------------------------------------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------------------------------------------------

SOLVERS = {
    "optimized": lambda: OptimizedBacktrackingSolver(),
    "optimized-nofc": lambda: OptimizedBacktrackingSolver(forwardcheck=False),
    "backtracking": lambda: BacktrackingSolver(),
    "backtracking-nofc": lambda: BacktrackingSolver(forwardcheck=False),
    "recursive": lambda: RecursiveBacktrackingSolver(),
    "recursive-nofc": lambda: RecursiveBacktrackingSolver(forwardcheck=False),
    "parallel-threads": lambda: ParallelSolver(),
}


class Lcg:
    """Minimal deterministic pseudo-random generator, independent of the Python version's `random` module."""

    def __init__(self, seed: str):
        self.state = sum((i + 1) * ord(c) for i, c in enumerate(seed)) % 2147483647 or 1

    def below(self, n: int) -> int:
        self.state = (self.state * 48271) % 2147483647
        return self.state % n

    def randint(self, low: int, high: int) -> int:
        return low + self.below(high - low + 1)

    def choice(self, seq):
        return seq[self.below(len(seq))]

    def sample(self, seq, k: int) -> list:
        pool = list(seq)
        return [pool.pop(self.below(len(pool))) for _ in range(k)]


def product_of(values):
    return reduce(operator.mul, values, 1)


def rounded(value):
    """Mirror the library's convention of rounding floats to 14 significant digits before comparing them."""
    if not isinstance(value, float):
        return value
    return round(value, 12) if -100.0 < value < 100.0 else float(f"{value:.14g}")


def brute_force(domains: dict, predicates: list) -> set:
    names = list(domains)
    reference = set()
    for values in itertools.product(*domains.values()):
        assignment = dict(zip(names, values))
        if all(predicate(assignment) for predicate in predicates):
            reference.add(values)
    return reference


def solve(domains: dict, constraints: list, solver) -> list:
    """Solve with string, callable, or Constraint instances given as (constraint, variables) tuples."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        problem = Problem(solver)
    for name, domain in domains.items():
        problem.addVariable(name, list(domain))
    for constraint, variables in constraints:
        problem.addConstraint(constraint, variables)
    return [tuple(solution[name] for name in domains) for solution in problem.getSolutions()]


def describe_mismatch(reference: set, found: list) -> str | None:
    found_set = set(found)
    if found_set == reference and len(found) == len(found_set):
        return None
    return (
        f"missing={sorted(reference - found_set)[:3]} extra={sorted(found_set - reference)[:3]} "
        f"duplicates={len(found) - len(found_set)} (expected {len(reference)}, got {len(found)})"
    )


# ----------------------------------------------------------------------------------------------------------------------
# Built-in constraints
# ----------------------------------------------------------------------------------------------------------------------

DOMAIN_POOLS = {
    "positive": list(range(1, 8)),
    "nonnegative": list(range(0, 7)),
    "signed": list(range(-4, 5)),
    "float": [0.5, 1.0, 1.5, 2.0, 2.5, 0.1, 0.2, 0.3],
    "signed-float": [-2.0, -1.5, -0.5, 0.0, 0.5, 1.5, 2.0],
}
COMPARE = {"Exact": operator.eq, "Min": operator.ge, "Max": operator.le}
FIXED_SUM = {"Exact": ExactSumConstraint, "Min": MinSumConstraint, "Max": MaxSumConstraint}
FIXED_PROD = {"Exact": ExactProdConstraint, "Min": MinProdConstraint, "Max": MaxProdConstraint}
VARIABLE_SUM = {"Exact": VariableExactSumConstraint, "Min": VariableMinSumConstraint, "Max": VariableMaxSumConstraint}
VARIABLE_PROD = {
    "Exact": VariableExactProdConstraint,
    "Min": VariableMinProdConstraint,
    "Max": VariableMaxProdConstraint,
}
FAMILIES = (
    [f"{kind}Sum" for kind in COMPARE]
    + [f"{kind}SumMultipliers" for kind in COMPARE]
    + [f"{kind}Prod" for kind in COMPARE]
    + [f"Variable{kind}Sum" for kind in COMPARE]
    + [f"Variable{kind}Prod" for kind in COMPARE]
    + ["AllDifferent", "AllEqual", "InSet", "NotInSet", "SomeInSet", "SomeNotInSet"]
)
CASES_PER_COMBINATION = 120


def make_case(family: str, pool_name: str, rng: Lcg):
    """Create a random small problem with one built-in constraint.

    Returns (domains, make_constraint, variables, predicate, description).
    The constraint is returned as a factory, because constraint instances keep state between problems.
    """
    pool = DOMAIN_POOLS[pool_name]
    names = [f"v{i}" for i in range(rng.randint(2, 4))]
    domains = {name: rng.sample(pool, rng.randint(1, 4)) for name in names}
    # variable-target constraints need a target and at least one operand, the others also work on a single variable
    variables = rng.sample(names, rng.randint(2 if family.startswith("Variable") else 1, len(names)))
    values = [value for domain in domains.values() for value in domain]
    target = rng.choice(
        [rng.choice(values), rng.choice(values) + rng.choice(values), rng.choice(values) * rng.choice(values), 0, 1, -1]
    )

    kind = next((k for k in COMPARE if k in family), None)
    compare = COMPARE.get(kind)
    if family.endswith("SumMultipliers"):
        multipliers = [rng.choice([-2, -1, 1, 2, 3, 0.5]) for _ in variables]
        return (
            domains,
            lambda: FIXED_SUM[kind](target, multipliers),
            variables,
            lambda a: compare(rounded(sum(a[v] * m for v, m in zip(variables, multipliers))), rounded(target)),
            f"{kind}SumConstraint({target}, {multipliers}) on {variables}",
        )
    if family.startswith("Variable"):
        target_variable, operands = variables[0], variables[1:]
        aggregate = sum if family.endswith("Sum") else product_of
        cls = (VARIABLE_SUM if family.endswith("Sum") else VARIABLE_PROD)[kind]
        return (
            domains,
            lambda: cls(target_variable, operands),
            variables,
            lambda a: compare(rounded(aggregate(a[v] for v in operands)), rounded(a[target_variable])),
            f"{cls.__name__}({target_variable!r}, {operands})",
        )
    if family.endswith("Sum") or family.endswith("Prod"):
        aggregate = sum if family.endswith("Sum") else product_of
        cls = (FIXED_SUM if family.endswith("Sum") else FIXED_PROD)[kind]
        return (
            domains,
            lambda: cls(target),
            variables,
            lambda a: compare(rounded(aggregate(a[v] for v in variables)), rounded(target)),
            f"{cls.__name__}({target}) on {variables}",
        )
    if family == "AllDifferent":
        predicate = lambda a: len({a[v] for v in variables}) == len(variables)  # noqa: E731
        return domains, AllDifferentConstraint, variables, predicate, f"AllDifferentConstraint() on {variables}"
    if family == "AllEqual":
        predicate = lambda a: len({a[v] for v in variables}) == 1  # noqa: E731
        return domains, AllEqualConstraint, variables, predicate, f"AllEqualConstraint() on {variables}"

    members = set(rng.sample(values, rng.randint(1, len(values))))
    if family == "InSet":
        predicate = lambda a: all(a[v] in members for v in variables)  # noqa: E731
        return domains, lambda: InSetConstraint(members), variables, predicate, f"InSetConstraint({members})"
    if family == "NotInSet":
        predicate = lambda a: all(a[v] not in members for v in variables)  # noqa: E731
        return domains, lambda: NotInSetConstraint(members), variables, predicate, f"NotInSetConstraint({members})"
    n, exact = rng.randint(0, len(variables)), bool(rng.below(2))
    count_compare = operator.eq if exact else operator.ge
    if family == "SomeInSet":
        predicate = lambda a: count_compare(sum(a[v] in members for v in variables), n)  # noqa: E731
        cls = SomeInSetConstraint
    else:
        predicate = lambda a: count_compare(sum(a[v] not in members for v in variables), n)  # noqa: E731
        cls = SomeNotInSetConstraint
    return domains, lambda: cls(members, n, exact), variables, predicate, f"{cls.__name__}({members}, {n}, {exact})"


# Descriptions of the bugs behind the cases below. The ones marked as fixed are kept as regression tests.
_EMPTY_DOMAIN = "unsatisfiable sum constraints raised ValueError instead of returning no solutions (fixed in #122)"
_SIGNED_PROD = "fixed-bound product pruning dropped valid solutions for negative or zero values (#118, fixed in #119)"
_FLOAT_SUM = "sum pruning compared unrounded floats and dropped valid solutions (#127, fixed in #128)"
_VARIABLE_SUM_MULTIPLIERS = "VariableExactSumConstraint with multipliers assumed nonnegative terms (fixed in #123)"
# (family, domain pool, satisfiable) -> reason. Add an entry to mark a combination as a strict expected failure.
KNOWN_BUILTIN_FAILURES: dict[tuple[str, str, bool], str] = {}


def builtin_parameters():
    for family in FAMILIES:
        for pool_name in DOMAIN_POOLS:
            for satisfiable in (True, False):
                marks = []
                reason = KNOWN_BUILTIN_FAILURES.get((family, pool_name, satisfiable))
                if reason:
                    marks.append(pytest.mark.xfail(reason=reason, strict=True))
                test_id = f"{family}-{pool_name}-{'satisfiable' if satisfiable else 'unsatisfiable'}"
                yield pytest.param(family, pool_name, satisfiable, marks=marks, id=test_id)


@pytest.mark.parametrize("family, pool_name, satisfiable", builtin_parameters())
def test_builtin_constraint_matches_brute_force(family: str, pool_name: str, satisfiable: bool):
    """Each built-in constraint must yield exactly the brute-force solutions, with every solver."""
    rng = Lcg(f"{family}/{pool_name}")
    failures = []
    for _ in range(CASES_PER_COMBINATION):
        domains, make_constraint, variables, predicate, description = make_case(family, pool_name, rng)
        reference = brute_force(domains, [predicate])
        if bool(reference) != satisfiable:
            continue
        for solver_name, make_solver in SOLVERS.items():
            try:
                found = solve(domains, [(make_constraint(), variables)], make_solver())
                mismatch = describe_mismatch(reference, found)
            except Exception as error:  # noqa: BLE001
                mismatch = f"{type(error).__name__}: {error}"
            if mismatch:
                failures.append(f"[{solver_name}] {description} with {domains}: {mismatch}")
    assert not failures, f"{len(failures)} mismatches, first: {failures[0]}"


# Minimal reproductions from reported issues, kept explicit so they do not depend on the generated cases above.
REPORTED_CASES = [
    ("issue-118-exact-prod", {"a": [-2, -1], "b": [1, 2]}, lambda: ExactProdConstraint(-2), None,
     lambda a: a["a"] * a["b"] == -2, _SIGNED_PROD),
    ("issue-118-max-prod", {"a": [-2, -1], "b": [1, 2]}, lambda: MaxProdConstraint(-2), None,
     lambda a: a["a"] * a["b"] <= -2, _SIGNED_PROD),
    ("max-prod-zero", {"a": [2], "b": [6], "c": [3, 0]}, lambda: MaxProdConstraint(4), None,
     lambda a: a["a"] * a["b"] * a["c"] <= 4, _SIGNED_PROD),
    ("issue-127-exact-sum", {"a": [0.1], "b": [0.2]}, lambda: ExactSumConstraint(0.3), None,
     lambda a: rounded(a["a"] + a["b"]) == 0.3, _FLOAT_SUM),
    ("issue-127-max-sum", {"a": [0.1], "b": [0.2]}, lambda: MaxSumConstraint(0.3), None,
     lambda a: rounded(a["a"] + a["b"]) <= 0.3, _FLOAT_SUM),
    ("issue-127-min-sum", {"a": [0.1], "b": [0.7]}, lambda: MinSumConstraint(0.8), None,
     lambda a: rounded(a["a"] + a["b"]) >= 0.8, _FLOAT_SUM),
    ("pr-123-variable-exact-sum-multipliers", {"x": [-1, 0, 1], "y": [-1, 0, 1], "c": [0]},
     lambda: VariableExactSumConstraint("c", ["x", "y"], [1, 1, 1]), ["x", "y", "c"],
     lambda a: a["x"] + a["y"] == a["c"], _VARIABLE_SUM_MULTIPLIERS),
    ("pr-122-unsatisfiable-max-sum", {"a": [3], "b": [2]}, lambda: MaxSumConstraint(1), ["b"],
     lambda a: a["b"] <= 1, _EMPTY_DOMAIN),
]
# Add a case id here to mark it as a strict expected failure until its fix is merged.
KNOWN_REPORTED_FAILING: set[str] = set()


@pytest.mark.parametrize(
    "domains, make_constraint, variables, predicate",
    [
        pytest.param(
            domains, make_constraint, variables, predicate, id=case_id,
            marks=[pytest.mark.xfail(reason=reason, strict=True)] if case_id in KNOWN_REPORTED_FAILING else [],
        )
        for case_id, domains, make_constraint, variables, predicate, reason in REPORTED_CASES
    ],
)
def test_reported_case_matches_brute_force(domains: dict, make_constraint, variables, predicate):
    """Reproductions from reported issues, kept as regression tests now that their fixes are merged."""
    reference = brute_force(domains, [predicate])
    failures = []
    for solver_name, make_solver in SOLVERS.items():
        try:
            mismatch = describe_mismatch(reference, solve(domains, [(make_constraint(), variables)], make_solver()))
        except Exception as error:  # noqa: BLE001
            mismatch = f"{type(error).__name__}: {error}"
        if mismatch:
            failures.append(f"[{solver_name}] {mismatch}")
    assert not failures, "; ".join(failures)


# ----------------------------------------------------------------------------------------------------------------------
# String constraints
# ----------------------------------------------------------------------------------------------------------------------

D_POS = {"x": [1, 2, 3, 4], "y": [1, 2, 3, 4], "z": [1, 2, 3, 4, 8, 16]}
D_SIGNED = {"x": [-2, -1, 1, 2], "y": [-2, -1, 1, 2], "z": [-4, -2, -1, 1, 2, 4]}
D_ZERO = {"x": [0, 1, 2], "y": [0, 1, 2], "z": [0, 1, 2, 4]}
D_LARGE = {"x": [16384, 20000, 30000], "y": [1, 2]}
D_HUGE = {"x": [3000000, 4000000, 2**60, 2**60 + 1], "y": [1, 2]}
D_FLOAT = {"x": [1.5, 2.5, 3.0], "y": [0.1, 0.2, 0.3], "z": [0.3, 0.5, 3.2]}
D_TEXT = {"s": ["a", "b"], "t": ["a", "c"], "n": [1, 2]}
D_BOOL = {"b": [True, False], "n": [1, 2]}
D_NAMES = {"x1": [1, 2, 3], "x_2": [1, 2, 3]}

STRING_CASES: list[tuple[str, dict, list[str]]] = [
    # sums
    ("sum-eq-const", D_SIGNED, ["x + y + z == 0"]),
    ("sum-le-const", D_SIGNED, ["x + y <= 1"]),
    ("sum-ge-const", D_SIGNED, ["x + y >= 1"]),
    ("sum-eq-var", D_SIGNED, ["x + y == z"]),
    ("sum-le-var", D_SIGNED, ["x + y <= z"]),
    ("sum-ge-var", D_SIGNED, ["x + y >= z"]),
    ("sum-var-left", D_POS, ["z >= x + y"]),
    ("sum-float", D_FLOAT, ["x + y <= z"]),
    ("sum-both-sides", D_POS, ["x + y == y + z"]),
    ("sum-with-constant", D_POS, ["x + 1 <= y"]),
    ("sum-repeated-variable", D_POS, ["x + x <= z"]),
    # products
    ("prod-eq-const", D_POS, ["x * y == 4"]),
    ("prod-le-const", D_POS, ["x * y <= 4.5"]),
    ("prod-eq-const-negative", D_SIGNED, ["x * y == -2"]),
    ("prod-le-const-signed", D_SIGNED, ["x * y * z <= -2"]),
    ("prod-ge-const-signed", D_SIGNED, ["x * y >= 2"]),
    ("prod-eq-zero", D_ZERO, ["x * y == 0"]),
    ("prod-le-const-zero", D_ZERO, ["x * y * z <= 1"]),
    ("prod-eq-var", D_SIGNED, ["x * y == z"]),
    ("prod-le-var", D_SIGNED, ["x * y <= z"]),
    ("prod-ge-var-zero", D_ZERO, ["x * y >= z"]),
    ("prod-with-constant", D_POS, ["2 * x <= y"]),
    ("prod-repeated-variable", D_POS, ["x * x <= z"]),
    ("prod-both-sides", D_POS, ["x * y >= y * z"]),
    # subtraction and division
    ("sub-le-var", D_SIGNED, ["x - y <= z"]),
    ("sub-eq-var", D_SIGNED, ["x - y == z"]),
    ("sub-chain", D_SIGNED, ["x - y - z <= 0"]),
    ("sub-mixed", D_SIGNED, ["x + y - z == 0"]),
    ("sub-mixed-var", {"a": [0, 1], "b": [0, 1], "c": [0, 1], "d": [0, 1]}, ["a + b - c == d"]),
    ("div-le-var-signed", D_SIGNED, ["x / y <= z"]),
    ("div-eq-var-signed", D_SIGNED, ["x / y == z"]),
    ("div-var-right", D_SIGNED, ["z == x / y"]),
    ("div-le-var-positive", D_POS, ["z / x <= y"]),
    # other operators
    ("modulo", D_POS, ["x % y == z"]),
    ("floor-division", D_POS, ["x // y == z"]),
    ("power-eq", D_POS, ["x ** y == z"]),
    ("power-le", D_POS, ["x ** y <= z"]),
    ("unary-minus-left", D_SIGNED, ["-x <= y"]),
    ("unary-minus-right", D_SIGNED, ["x <= -y"]),
    ("unary-minus-eq", D_SIGNED, ["-x == y"]),
    ("builtin-min", D_POS, ["min(x, y) <= z"]),
    ("builtin-abs", D_POS, ["abs(x - y) <= z"]),
    ("keyword-not", D_POS, ["not x == y"]),
    ("keyword-in", D_POS, ["x in [1, 2]"]),
    ("conditional-expression", D_POS, ["x == 2 if y == 1 else x != 2"]),
    # strict comparisons
    ("strict-lt-small", D_POS, ["x < 3"]),
    ("strict-gt-var", D_POS, ["x > y"]),
    ("strict-lt-large", D_LARGE, ["x < 20000"]),
    ("strict-gt-large", D_LARGE, ["x > 16384"]),
    ("strict-gt-large-reversed", D_LARGE, ["30000 > x"]),
    ("strict-prod-lt-large", D_LARGE, ["x * y < 20000"]),
    ("strict-sum-lt-large", D_LARGE, ["x + y < 20001"]),
    # chained comparisons
    ("chain-spaced", D_POS, ["x < y < z"]),
    ("chain-const-spaced", D_POS, ["1 < x <= y < 4"]),
    ("chain-unspaced", D_POS, ["3>=x>=y"]),
    ("chain-unspaced-expressions", D_POS, ["x*y<=z<=x+y"]),
    ("chain-unspaced-long", D_POS, ["x<=y<=z<=3"]),
    ("chain-eq", D_POS, ["x == y == z"]),
    ("chain-ne", D_POS, ["x != y != z"]),
    ("chain-mixed-ne", D_POS, ["x <= y != z"]),
    ("chain-mixed-eq", D_POS, ["x == y <= z"]),
    # brackets and whitespace
    ("brackets-side", D_POS, ["(x + y) <= z"]),
    ("brackets-nested", D_POS, ["((x + y)) <= z"]),
    ("brackets-terms", D_POS, ["(x) + (y) <= z"]),
    ("brackets-product", D_POS, ["(x + y) * z <= 8"]),
    ("no-whitespace", D_POS, ["x+y<=z"]),
    ("extra-whitespace", D_POS, ["  x <=  y  "]),
    # logic
    ("logic-and", D_POS, ["x <= y and y <= z"]),
    ("logic-or", D_POS, ["x <= y or y >= z"]),
    # non-numeric values and variable names
    ("text-eq", D_TEXT, ["s == t"]),
    ("text-ne", D_TEXT, ["s != t"]),
    ("text-literal", D_TEXT, ["s == 'a' or n > 1"]),
    ("bool-value", D_BOOL, ["b or n > 1"]),
    ("bool-sum", D_BOOL, ["b + n <= 2"]),
    ("names-with-digits", D_NAMES, ["x1 + x_2 <= 3"]),
    ("names-with-digits-prod", D_NAMES, ["x1 * x_2 >= 4"]),
    # multiple constraints and unsatisfiable problems
    ("multiple", D_POS, ["z == 16", "x * y == z"]),
    ("multiple-single-variable", D_POS, ["x <= 2", "x >= 2", "y == x"]),
    ("unsatisfiable-single-variable", D_POS, ["x >= 5"]),
    ("unsatisfiable-sum-var", {"x": [5], "y": [5], "z": [1, 2]}, ["x + y == z"]),
    ("unsatisfiable-combination", D_POS, ["x >= 3", "x + y <= 3"]),
    ("unsatisfiable-product", D_POS, ["x * y == 7"]),
    # variations on the cases above
    ("modulo-single-variable", D_POS, ["x % 2 == 0"]),
    ("modulo-const", D_POS, ["(x + y) % 3 == 0"]),
    ("builtin-max", D_POS, ["max(x, y) == z"]),
    ("keyword-not-in", D_POS, ["x not in (1, 2) and y > 1"]),
    ("keyword-is", D_BOOL, ["b is True"]),
    ("conditional", D_POS, ["x <= y if z > 4 else x >= y"]),
    ("strict-lt-large-float", D_LARGE, ["x < 20000.5"]),
    ("strict-gt-large-float-domain", {"x": [16384.0, 16384.5, 20000.0], "y": [1, 2]}, ["x > 16384"]),
    ("strict-lt-large-negative", {"x": [-30000, -20000, -16384], "y": [1, 2]}, ["x < -20000"]),
    ("strict-prod-gt-large", D_LARGE, ["x * y > 32768"]),
    ("strict-sum-gt-large-reversed", D_LARGE, ["20001 > x + y"]),
    ("strict-lt-small", D_POS, ["x < 3"]),
    ("strict-gt-float", D_FLOAT, ["x + y > 2.7"]),
    ("chain-brackets", D_POS, ["(x + y) <= z < 10"]),
    ("chain-const-unspaced", D_POS, ["1<x<4"]),
    ("chain-eq-ne", D_POS, ["x == y != z"]),
    ("chain-ne-two-variables", {"x": [1, 2], "y": [1, 2]}, ["x != y"]),
    ("chain-ne-unspaced", D_POS, ["x!=y!=z"]),
    ("chain-in-logic", D_POS, ["1<x<4 and y<=z"]),
    ("chain-nested", D_POS, ["(x < y) == (y < z)"]),
    ("chain-single-variable", D_POS, ["1 < x < 4"]),
    # forms that are rewritten before being mapped to a built-in constraint, and forms close to these
    ("moved-number", D_SIGNED, ["x - 1 >= 0"]),
    ("moved-numbers", D_SIGNED, ["x + y - 1 <= 2 + 1"]),
    ("moved-parameter", D_SIGNED, ["1 - y >= x"]),
    ("moved-parameter-var", D_SIGNED, ["z - y <= x"]),
    ("moved-strict", D_SIGNED, ["1 - y > x"]),
    ("constant-expression", D_POS, ["x * y <= 2 * 3 - 1"]),
    ("brackets-right-product", D_POS, ["x * (y * z) <= 8"]),
    ("brackets-right-sum", D_SIGNED, ["x - (y - z) == 1"]),
    ("repeated-variable-sum-min", D_FLOAT, ["x + x >= z"]),
    ("repeated-variable-prod-min", D_SIGNED, ["y * y >= x"]),
    ("repeated-target", D_ZERO, ["x == x + y"]),
    ("repeated-target-prod", D_SIGNED, ["x * y >= x"]),
    ("cancelling-variable", D_SIGNED, ["x + y - x <= 1"]),
    ("multiplier", D_SIGNED, ["2 * x - y <= z"]),
    ("no-variables-true", D_ZERO, ["1 < 2"]),
    ("no-variables-false", D_ZERO, ["1 > 2"]),
    ("no-variables-in-chain", D_ZERO, ["x <= 1 < 2"]),
    ("strict-lt-huge", D_HUGE, ["x < 4000000"]),
    ("strict-gt-huge", D_HUGE, ["x > 3000000"]),
    ("strict-prod-lt-huge", D_HUGE, ["x * y < 4000000"]),
    ("strict-lt-huge-float", {"x": [3000000.5, 4000000.0, 4000000.5], "y": [1, 2]}, ["x < 4000000"]),
]

# case id -> reason. Add an entry to mark a case as a strict expected failure.
KNOWN_STRING_FAILURES: dict[str, str] = {}


def string_parameters():
    for case_id, domains, expressions in STRING_CASES:
        marks = []
        if case_id in KNOWN_STRING_FAILURES:
            marks.append(pytest.mark.xfail(reason=KNOWN_STRING_FAILURES[case_id], strict=True))
        yield pytest.param(domains, expressions, marks=marks, id=case_id)


def evaluates_true(expressions: list[str], assignment: dict) -> bool:
    try:
        return all(eval(expression, {}, dict(assignment)) for expression in expressions)  # noqa: S307
    except ZeroDivisionError:
        return False


@pytest.mark.parametrize("domains, expressions", string_parameters())
def test_string_constraint_matches_brute_force(domains: dict, expressions: list[str]):
    """String constraints must yield exactly the assignments for which the expression evaluates to True."""
    reference = brute_force(domains, [lambda assignment: evaluates_true(expressions, assignment)])
    solvers = dict(SOLVERS, **{"parallel-processes": lambda: ParallelSolver(process_mode=True)})
    failures = []
    for solver_name, make_solver in solvers.items():
        try:
            found = solve(domains, [(expression, None) for expression in expressions], make_solver())
            mismatch = describe_mismatch(reference, found)
        except Exception as error:  # noqa: BLE001
            mismatch = f"{type(error).__name__}: {error}"
        if mismatch:
            failures.append(f"[{solver_name}] {mismatch}")
    assert not failures, f"{expressions} with {domains}: {'; '.join(failures)}"


# ----------------------------------------------------------------------------------------------------------------------
# Problem state
# ----------------------------------------------------------------------------------------------------------------------


def make_string_problem() -> Problem:
    problem = Problem()
    problem.addVariables(["a", "b"], [1, 2, 3])
    problem.addConstraint("a < b")
    problem.addConstraint("a * b >= 2 or a == 1")
    return problem


def test_solution_apis_agree():
    """getSolutions, getSolutionIter and getSolution must be consistent with each other."""
    for make_solver in (BacktrackingSolver, OptimizedBacktrackingSolver, RecursiveBacktrackingSolver):
        problem = Problem(make_solver())
        problem.addVariables(["a", "b", "c"], [1, 2, 3])
        problem.addConstraint("a < b")
        problem.addConstraint(lambda b, c: b != c, ["b", "c"])
        solutions = problem.getSolutions()
        key = lambda s: sorted(s.items())  # noqa: E731
        assert sorted(solutions, key=key) == sorted(problem.getSolutionIter(), key=key)
        assert problem.getSolution() in solutions
        assert len(solutions) == 6
        ordered = problem.getSolutionsOrderedList(order=["c", "a", "b"])
        assert sorted(ordered) == sorted((s["c"], s["a"], s["b"]) for s in solutions)
        # without an order, the tuples follow the order in which the variables were added
        assert sorted(problem.getSolutionsOrderedList()) == sorted((s["a"], s["b"], s["c"]) for s in solutions)
        assert list(problem.getSolution()) == ["a", "b", "c"]
        assert sorted(problem.getSolutionsOrderedList(order=["b"])) == sorted((s["b"],) for s in solutions)
        as_list, as_dict, size = problem.getSolutionsAsListDict(order=["c", "a", "b"])
        assert as_list == list(as_dict) and size == len(solutions)
        assert all(as_list[index] == solution for solution, index in as_dict.items())


def test_repeated_solves_are_stable():
    """Solving the same problem repeatedly must give the same solutions."""
    problem = make_string_problem()
    first = problem.getSolutions()
    assert problem.getSolutions() == first
    assert list(problem.getSolutionIter()) == first


def test_repeated_solves_do_not_accumulate_constraints():
    """Solving must not grow the stored constraints."""
    problem = make_string_problem()
    problem.getSolutions()
    stored = len(problem._constraints)
    problem.getSolutions()
    assert len(problem._constraints) == stored


def test_solver_can_be_switched_between_solves():
    """The same problem must be solvable with another solver, including one that runs in other processes."""
    problem = make_string_problem()
    problem.addConstraint("a % 2 == 1")
    expected = sorted(problem.getSolutions(), key=lambda s: sorted(s.items()))
    assert len(expected) == 2
    for make_solver in (lambda: ParallelSolver(process_mode=True), OptimizedBacktrackingSolver, BacktrackingSolver):
        problem.setSolver(make_solver())
        assert sorted(problem.getSolutions(), key=lambda s: sorted(s.items())) == expected


def test_reset_clears_string_constraints():
    """After reset(), earlier string constraints must not apply to a new problem definition."""
    problem = make_string_problem()
    assert len(problem.getSolutions()) == 3
    problem.reset()
    problem.addVariables(["a", "b"], [1, 2, 3])
    assert len(problem.getSolutions()) == 9


def test_reset_clears_regular_constraints():
    """After reset(), earlier callable constraints must not apply to a new problem definition."""
    problem = Problem()
    problem.addVariables(["a", "b"], [1, 2, 3])
    problem.addConstraint(lambda a, b: a < b, ["a", "b"])
    assert len(problem.getSolutions()) == 3
    problem.reset()
    assert problem.getSolutions() == []
    problem.addVariables(["a", "b"], [1, 2, 3])
    assert len(problem.getSolutions()) == 9


def test_constraint_instance_reused_across_problems():
    """A constraint instance used in two problems must not carry preprocessing state between them."""
    constraint = MaxSumConstraint(3)
    first, second = Problem(), Problem()
    first.addVariables(["a", "b"], [1, 2, 3])
    second.addVariables(["a", "b"], [0, 1])
    first.addConstraint(constraint)
    second.addConstraint(constraint)
    assert len(first.getSolutions()) == 3
    assert len(second.getSolutions()) == 4
    assert len(first.getSolutions()) == 3


def test_unsatisfiable_callable_constraint_gives_no_solutions():
    """An unsatisfiable problem yields empty results from all three solution APIs."""
    problem = Problem()
    problem.addVariables(["a", "b"], [1, 2, 3])
    problem.addConstraint(lambda a: a > 5, ["a"])
    assert problem.getSolutions() == []
    assert problem.getSolution() is None
    assert list(problem.getSolutionIter()) == []


FLOAT_FORMS = [
    # (domains, restriction mapped to a built-in constraint, the same restriction evaluated as a function, satisfied)
    ({"a": [0.1], "b": [0.2]}, "a + b == 0.3", "1.0 * a + b == 0.3", True),
    ({"a": [0.1], "b": [0.2]}, "a + b <= 0.3", "1.0 * a + b <= 0.3", True),
    ({"a": [0.1], "b": [0.2]}, "a + b < 0.3", "1.0 * a + b < 0.3", False),
    ({"a": [0.1], "b": [0.7]}, "a + b >= 0.8", "1.0 * a + b >= 0.8", True),
    ({"a": [0.1], "b": [0.7]}, "a + b > 0.8", "1.0 * a + b > 0.8", False),
    ({"a": [0.1], "b": [3.0]}, "a * b == 0.3", "1.0 * a * b == 0.3", True),
    ({"a": [0.1], "b": [0.2], "c": [0.3]}, "a + b == c", "1.0 * a + b == c", True),
    ({"a": [0.1], "b": [0.2], "c": [0.3]}, "a + b <= c", "1.0 * a + b <= c", True),
    ({"a": [0.1], "b": [3.0], "c": [0.3]}, "a * b >= c", "1.0 * a * b >= c", True),
    ({"a": [1 / 3], "c": [1 / 3]}, "a == c", "1.0 * a == c", True),
    ({"a": [1 / 3], "c": [1 / 3]}, "a <= c", "1.0 * a <= c", True),
    ({"a": [1 / 3], "c": [1 / 3]}, "a >= c", "1.0 * a >= c", True),
    ({"a": [1 / 6], "b": [1 / 6], "c": [1 / 3]}, "a + b == c", "1.0 * a + b == c", True),
    ({"a": [2 / 3]}, f"a == {2 / 3!r}", f"1.0 * a == {2 / 3!r}", True),
    ({"a": [2 / 3]}, f"a >= {2 / 3!r}", f"1.0 * a >= {2 / 3!r}", True),
    ({"a": [2 / 3]}, f"a < {2 / 3!r}", f"1.0 * a < {2 / 3!r}", False),
    ({"a": [1.00000000001], "b": [1.0]}, "a + b > 2", "1.0 * a + b > 2", True),
    ({"a": [1.00000000001], "b": [1.0]}, "a + b == 2", "1.0 * a + b == 2", False),
    ({"a": [0.99999999999]}, "a < 1", "1.0 * a < 1", True),
    ({"a": [0.9999999999999]}, "a < 1", "1.0 * a < 1", False),
    ({"a": [0.9999999]}, "a < 1", "1.0 * a < 1", True),
    ({"a": [1, 2], "b": [1.5]}, "a < b", "1.0 * a < b", None),
    ({"a": [1]}, "a <= 0.9999999999999", "1.0 * a <= 0.9999999999999", True),
    ({"a": [1]}, "a == 0.9999999999999", "1.0 * a == 0.9999999999999", True),
    ({"a": [2.0**40]}, "a == 1099511627776", "1.0 * a == 1099511627776", True),
    ({"a": [2**40], "b": [2.0**40]}, "a >= b", "1.0 * a >= b", True),
    ({"a": [1000000.1], "b": [0.2]}, "a + b == 1000000.3", "1.0 * a + b == 1000000.3", True),
    ({"a": [1000000.1], "b": [0.2], "c": [1000000.3]}, "a + b == c", "1.0 * a + b == c", True),
    ({"a": [1000000.1], "b": [0.2], "c": [1000000.3]}, "a + b < c", "1.0 * a + b < c", False),
    ({"a": [1e-11], "b": [2e-11]}, "a < b", "1.0 * a < b", True),
    ({"a": [1e-11], "b": [1e-11], "c": [3e-11]}, "a + b < c", "1.0 * a + b < c", True),
    ({"a": [1e-11], "b": [1e-11]}, "a + b > 0", "1.0 * a + b > 0", True),
    ({"a": [123456.7], "b": [10.0]}, "a * b == 1234567", "1.0 * a * b == 1234567", True),
    ({"a": [3e7], "b": [1 / 3]}, "a * b <= 1e7", "1.0 * a * b <= 1e7", True),
    ({"a": [0.1], "b": [0.2], "c": [0.3]}, "a + b - c == 0", "1.0 * a + b - c == 0", True),
    ({"a": [1], "b": [2]}, "a + b >= 3.0000000000001", "1.0 * a + b >= 3.0000000000001", True),
    ({"a": [0.1], "b": [0.2], "c": [0.3]}, "a + b >= c", "1.0 * a + b >= c", True),
]


@pytest.mark.parametrize("domains, mapped, function, satisfied", FLOAT_FORMS)
def test_float_comparisons_do_not_depend_on_the_form(domains: dict, mapped: str, function: str, satisfied):
    """Floats are compared at the same precision, whether a restriction is mapped to a built-in constraint or not."""
    assert isinstance(compile_to_constraints([function], domains)[0][0], FunctionConstraint)
    solvers = dict(SOLVERS, **{"parallel-processes": lambda: ParallelSolver(process_mode=True)})
    results = {}
    for restriction in (mapped, function):
        for solver_name, make_solver in solvers.items():
            problem = Problem(make_solver())
            for variable, values in domains.items():
                problem.addVariable(variable, values)
            problem.addConstraint(restriction)
            results[restriction, solver_name] = sorted(tuple(s[v] for v in domains) for s in problem.getSolutions())
    assert len({tuple(result) for result in results.values()}) == 1, results
    if satisfied is not None:
        assert bool(next(iter(results.values()))) == satisfied


def test_float_bounds_of_builtin_constraints_are_rounded():
    """A built-in constraint must accept a float that equals its bound, also with more digits than are compared."""
    for value in (1 / 3, 2 / 3, 0.1 + 0.2, 1e-11, 123456.123456789012):
        for constraint in (ExactSumConstraint, MinSumConstraint, MaxSumConstraint):
            for domains in ({"a": [value]}, {"a": [value], "b": [0.0]}, {"a": [0.0], "b": [value]}):
                found = solve(domains, [(constraint(value), list(domains))], OptimizedBacktrackingSolver())
                assert len(found) == 1, (constraint.__name__, value, domains)
        for constraint in (ExactProdConstraint, MinProdConstraint, MaxProdConstraint):
            for domains in ({"a": [value], "b": [1.0]}, {"a": [1.0], "b": [value]}):
                found = solve(domains, [(constraint(value), list(domains))], OptimizedBacktrackingSolver())
                assert len(found) == 1, (constraint.__name__, value, domains)
