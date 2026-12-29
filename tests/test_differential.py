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
    """Mirror the library's convention of rounding float results to 10 decimals before comparing."""
    return round(value, 10) if isinstance(value, float) else value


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
            lambda a: compare(rounded(sum(a[v] * m for v, m in zip(variables, multipliers))), target),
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
            lambda a: compare(rounded(aggregate(a[v] for v in operands)), a[target_variable]),
            f"{cls.__name__}({target_variable!r}, {operands})",
        )
    if family.endswith("Sum") or family.endswith("Prod"):
        aggregate = sum if family.endswith("Sum") else product_of
        cls = (FIXED_SUM if family.endswith("Sum") else FIXED_PROD)[kind]
        return (
            domains,
            lambda: cls(target),
            variables,
            lambda a: compare(rounded(aggregate(a[v] for v in variables)), target),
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


# (family, domain pool, satisfiable) -> reason. Remove an entry once the referenced fix is merged.
_EMPTY_DOMAIN = "unsatisfiable sum constraints raise ValueError instead of returning no solutions (PR #122)"
_SIGNED_PROD = "fixed-bound product pruning drops valid solutions for negative or zero values (issue #118, PR #119)"
_FLOAT_SUM = "sum pruning compares unrounded floats and drops valid solutions (issue #127, PR #128)"
_FLOAT_PROD = "product pruning compares unrounded floats and drops valid solutions (no fix proposed yet)"
_FLOAT_VARIABLE_SUM = "variable-sum pruning compares unrounded floats and drops valid solutions (not in PR #128)"
_VARIABLE_SUM_MULTIPLIERS = "VariableExactSumConstraint with multipliers assumes nonnegative terms (PR #123)"
KNOWN_BUILTIN_FAILURES: dict[tuple[str, str, bool], str] = {
    ("ExactSum", "positive", False): _EMPTY_DOMAIN,
    ("ExactSum", "nonnegative", False): _EMPTY_DOMAIN,
    ("ExactSum", "signed", False): _EMPTY_DOMAIN,
    ("ExactSum", "float", False): _EMPTY_DOMAIN,
    ("ExactSum", "signed-float", False): _EMPTY_DOMAIN,
    ("MinSum", "positive", False): _EMPTY_DOMAIN,
    ("MinSum", "nonnegative", False): _EMPTY_DOMAIN,
    ("MinSum", "signed", False): _EMPTY_DOMAIN,
    ("MinSum", "float", False): _EMPTY_DOMAIN,
    ("MinSum", "signed-float", False): _EMPTY_DOMAIN,
    ("MaxSum", "positive", False): _EMPTY_DOMAIN,
    ("MaxSum", "nonnegative", False): _EMPTY_DOMAIN,
    ("MaxSum", "signed", False): _EMPTY_DOMAIN,
    ("MaxSum", "float", False): _EMPTY_DOMAIN,
    ("MaxSum", "signed-float", False): _EMPTY_DOMAIN,
    ("ExactSumMultipliers", "positive", False): _EMPTY_DOMAIN,
    ("ExactSumMultipliers", "nonnegative", False): _EMPTY_DOMAIN,
    ("ExactSumMultipliers", "signed", False): _EMPTY_DOMAIN,
    ("ExactSumMultipliers", "float", False): _EMPTY_DOMAIN,
    ("ExactSumMultipliers", "signed-float", False): _EMPTY_DOMAIN,
    ("MinSumMultipliers", "positive", False): _EMPTY_DOMAIN,
    ("MinSumMultipliers", "nonnegative", False): _EMPTY_DOMAIN,
    ("MinSumMultipliers", "signed", False): _EMPTY_DOMAIN,
    ("MinSumMultipliers", "float", False): _EMPTY_DOMAIN,
    ("MinSumMultipliers", "signed-float", False): _EMPTY_DOMAIN,
    ("MaxSumMultipliers", "positive", False): _EMPTY_DOMAIN,
    ("MaxSumMultipliers", "nonnegative", False): _EMPTY_DOMAIN,
    ("MaxSumMultipliers", "signed", False): _EMPTY_DOMAIN,
    ("MaxSumMultipliers", "float", False): _EMPTY_DOMAIN,
    ("MaxSumMultipliers", "signed-float", False): _EMPTY_DOMAIN,
    ("VariableExactSum", "positive", False): _EMPTY_DOMAIN,
    ("VariableExactSum", "nonnegative", False): _EMPTY_DOMAIN,
    ("VariableExactSum", "signed", False): _EMPTY_DOMAIN,
    ("VariableExactSum", "float", False): _EMPTY_DOMAIN,
    ("VariableExactSum", "signed-float", False): _EMPTY_DOMAIN,
    ("VariableMinSum", "signed", False): _EMPTY_DOMAIN,
    ("VariableMinSum", "float", False): _EMPTY_DOMAIN,
    ("VariableMinSum", "signed-float", False): _EMPTY_DOMAIN,
    ("VariableMaxSum", "positive", False): _EMPTY_DOMAIN,
    ("VariableMaxSum", "nonnegative", False): _EMPTY_DOMAIN,
    ("VariableMaxSum", "signed", False): _EMPTY_DOMAIN,
    ("VariableMaxSum", "float", False): _EMPTY_DOMAIN,
    ("ExactSumMultipliers", "float", True): _FLOAT_SUM,
    ("MinSumMultipliers", "float", True): _FLOAT_SUM,
    ("ExactProd", "nonnegative", True): _SIGNED_PROD,
    ("ExactProd", "signed", True): _SIGNED_PROD,
    ("ExactProd", "signed-float", True): _SIGNED_PROD,
    ("MaxProd", "nonnegative", True): _SIGNED_PROD,
    ("MaxProd", "signed", True): _SIGNED_PROD,
    ("MaxProd", "float", True): _FLOAT_PROD,
    ("VariableExactProd", "float", True): _FLOAT_PROD,
    ("VariableMaxProd", "float", True): _FLOAT_PROD,
    ("VariableExactSum", "float", True): _FLOAT_VARIABLE_SUM,
}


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
KNOWN_REPORTED_PASSING: set[str] = set()


@pytest.mark.parametrize(
    "domains, make_constraint, variables, predicate",
    [
        pytest.param(
            domains, make_constraint, variables, predicate, id=case_id,
            marks=[] if case_id in KNOWN_REPORTED_PASSING else [pytest.mark.xfail(reason=reason, strict=True)],
        )
        for case_id, domains, make_constraint, variables, predicate, reason in REPORTED_CASES
    ],
)
def test_reported_case_matches_brute_force(domains: dict, make_constraint, variables, predicate):
    """Reproductions from reported issues. Move the id to KNOWN_REPORTED_PASSING once the fix is merged."""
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
]

# case id -> reason. Remove an entry once the referenced fix is merged.
KNOWN_STRING_FAILURES: dict[str, str] = {
    "sub-mixed-var": "'-' between variables is dropped, compiled as a sum (PR #124)",
    "div-le-var-signed": "division is rewritten to a product, wrong for negative divisors (issue #120, PR #121)",
    "modulo": "'%' is not recognized, compiled as a variable sum",
    "floor-division": "'//' is rewritten to a product (PR #121, PR #124)",
    "power-eq": "'**' is compiled as a product (PR #124)",
    "power-le": "'**' is compiled as a product (PR #124)",
    "unary-minus-left": "unary minus is dropped (PR #124)",
    "unary-minus-right": "unary minus is dropped (PR #124)",
    "unary-minus-eq": "unary minus is dropped (PR #124)",
    "builtin-min": "function names are treated as unknown variables",
    "builtin-abs": "function names are treated as unknown variables",
    "keyword-not": "keywords are treated as unknown variables",
    "keyword-in": "keywords are treated as unknown variables",
    "strict-lt-large": "the 1e-12 offset for strict comparisons is lost in float rounding from 16384 upwards",
    "strict-gt-large": "the 1e-12 offset for strict comparisons is lost in float rounding from 16384 upwards",
    "strict-gt-large-reversed": "the 1e-12 offset for strict comparisons is lost in float rounding from 16384 upwards",
    "strict-prod-lt-large": "the 1e-12 offset for strict comparisons is lost in float rounding from 16384 upwards",
    "strict-sum-lt-large": "the 1e-12 offset for strict comparisons is lost in float rounding from 16384 upwards",
    "chain-unspaced": "chained comparisons are split assuming a space after each comparator",
    "chain-unspaced-expressions": "chained comparisons are split assuming a space after each comparator",
    "chain-unspaced-long": "chained comparisons are split assuming a space after each comparator",
    "chain-ne": "'x != y != z' is compiled to AllDifferentConstraint, which also enforces x != z",
    "chain-mixed-ne": "'!=' is dropped when splitting chained comparisons",
    "unsatisfiable-single-variable": "unsatisfiable sum constraints raise ValueError (PR #122)",
    "unsatisfiable-sum-var": "unsatisfiable sum constraints raise ValueError (PR #122)",
}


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


def test_repeated_solves_are_stable():
    """Solving the same problem repeatedly must give the same solutions."""
    problem = make_string_problem()
    first = problem.getSolutions()
    assert problem.getSolutions() == first
    assert list(problem.getSolutionIter()) == first


@pytest.mark.xfail(reason="every solve re-parses the string constraints and appends them again", strict=True)
def test_repeated_solves_do_not_accumulate_constraints():
    """Solving must not grow the stored constraints."""
    problem = make_string_problem()
    problem.getSolutions()
    stored = len(problem._constraints)
    problem.getSolutions()
    assert len(problem._constraints) == stored


@pytest.mark.xfail(reason="reset() does not clear string constraints (PR #126)", strict=True)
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
