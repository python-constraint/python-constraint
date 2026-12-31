import constraint

from examples.abc import abc
from examples.coins import coins

# from examples.crosswords import crosswords
from examples.einstein import einstein
from examples.queens import queens
from examples.rooks import rooks
from examples.studentdesks import studentdesks

# from examples.sudoku import sudoku
# from examples.wordmath import (seisseisdoze, sendmoremoney, twotwofour)
# from examples.xsum import xsum


def test_abc():
    solutions = abc.solve()
    minvalue, minsolution = solutions
    assert minvalue == 10.473684210526315
    assert minsolution == {'a': 1, 'b': 9, 'c': 9}


def test_coins():
    solutions = coins.solve()
    assert len(solutions) == 2


def test_einstein():
    solutions = einstein.solve()
    expected_solutions = [
        {
            "nationality2": "dane",
            "nationality3": "brit",
            "nationality1": "norwegian",
            "nationality4": "german",
            "nationality5": "swede",
            "color1": "yellow",
            "color3": "red",
            "color2": "blue",
            "color5": "white",
            "color4": "green",
            "drink4": "coffee",
            "drink5": "beer",
            "drink1": "water",
            "drink2": "tea",
            "drink3": "milk",
            "smoke5": "bluemaster",
            "smoke4": "prince",
            "smoke3": "pallmall",
            "smoke2": "blends",
            "smoke1": "dunhill",
            "pet5": "dogs",
            "pet4": "fish",
            "pet1": "cats",
            "pet3": "birds",
            "pet2": "horses",
        }
    ]
    assert solutions == expected_solutions


def test_queens():
    solutions, size = queens.solve()
    assert size == 8
    for solution in solutions:
        queens.showSolution(solution, size)


def test_rooks():
    size = 8
    solutions = rooks.solve(size)
    assert len(solutions) == rooks.factorial(size)


def test_studentdesks():
    solutions = studentdesks.solve()
    expected_solutions = {
        1: "A",
        2: "E",
        3: "D",
        4: "E",
        5: "D",
        6: "A",
        7: "C",
        8: "B",
        9: "C",
        10: "B",
        11: "E",
        12: "D",
        13: "E",
        14: "D",
        15: "A",
        16: "C",
        17: "B",
        18: "C",
        19: "B",
        20: "A",
    }
    assert solutions == expected_solutions


def test_constraint_without_variables():
    problem = constraint.Problem()
    problem.addVariable("a", [1, 2, 3])
    problem.addConstraint(lambda a: a * 2 == 6)
    solutions = problem.getSolutions()
    assert solutions == [{"a": 3}]


def test_multipliers():
    """Test the multiplier functionality in the constraints."""
    from constraint import MaxSumConstraint, ExactSumConstraint, MinSumConstraint

    problem = constraint.Problem()
    problem.addVariable("x", [-1, 0, 1, 2])
    problem.addVariable("y", [1, 2])
    problem.addConstraint(MaxSumConstraint(4, [2, 1]), ["x", "y"])
    problem.addConstraint(ExactSumConstraint(4, [1, 2]), ["x", "y"])
    problem.addConstraint(MinSumConstraint(0, [0.5, 1]), ["x"])

    possible_solutions = [{"y": 2, "x": 0}, {"y": 1, "x": 2}]

    # get the solutions
    solutions = problem.getSolutions()
    for solution in solutions:
        assert solution in possible_solutions

def test_pruning_constraint():
    """Test that the VariableExactSumConstraint prunes the domain correctly."""
    from constraint import VariableExactSumConstraint

    problem = constraint.Problem()
    problem.addVariable("a", [1, 2, -1, 3])
    problem.addVariable("b", [1, 2, -1, 3])
    problem.addVariable("c", [3])
    problem.addConstraint(VariableExactSumConstraint("c", ["a", "b"]))

    possible_solutions = [{"a": 2, "b": 1, "c": 3}, {"a": 1, "b": 2, "c": 3}]

    # get the solutions
    solutions = problem.getSolutions()
    assert len(solutions) == len(possible_solutions)
    for solution in solutions:
        assert solution in possible_solutions


def test_variable_sum_constraints_with_multipliers():
    """VariableMinSumConstraint / VariableMaxSumConstraint must support weighted sums to another variable.

    Regression test: the weighted-extremum estimate previously used
    ``domains[var] * multiplier`` (a list repetition, since Domain is a list
    subclass). That crashed on float multipliers and, for integer multipliers
    != 1, mis-estimated the bound and silently dropped valid solutions.
    """
    import itertools

    from constraint import (
        VariableMaxSumConstraint,
        VariableMinSumConstraint,
    )

    cases = [
        (VariableMinSumConstraint, lambda s, c: s >= c),
        (VariableMaxSumConstraint, lambda s, c: s <= c),
    ]
    values = [-2, 0, 1, 2]
    for constraint_cls, ok in cases:
        for multipliers in [(1, 1, 1), (2, 2, 1), (0.5, 1.0, 1.0), (-1, 2, 1)]:
            # Give the target variable a tight domain so it is assigned first,
            # which exercises the partial-estimate path of the constraint.
            problem = constraint.Problem()
            problem.addVariables(["x", "y"], values)
            problem.addVariable("c", [3])
            problem.addConstraint(constraint_cls("c", ["x", "y"], multipliers=list(multipliers)))

            expected = {
                (x, y)
                for x, y in itertools.product(values, repeat=2)
                if ok(x * multipliers[0] + y * multipliers[1], 3)
            }
            actual = {(solution["x"], solution["y"]) for solution in problem.getSolutions()}
            assert actual == expected, (constraint_cls.__name__, multipliers)



def test_variable_exact_sum_constraint_with_multipliers():
    """VariableExactSumConstraint with multipliers must keep solutions whose weighted terms are negative."""
    import itertools

    from constraint import BacktrackingSolver, OptimizedBacktrackingSolver, RecursiveBacktrackingSolver, VariableExactSumConstraint

    values = [-2, -1, 0, 0.5, 1, 2]
    for multipliers in [(1, 1, 1), (2, 1, 1), (1, -2, 1), (-1, -1, 1), (0.5, -1, 1)]:
        expected = {
            (x, y, c)
            for x, y, c in itertools.product(values, repeat=3)
            if x * multipliers[0] + y * multipliers[1] == c
        }
        for solver in [BacktrackingSolver(), BacktrackingSolver(forwardcheck=False), OptimizedBacktrackingSolver(), RecursiveBacktrackingSolver()]:  # noqa: E501
            problem = constraint.Problem(solver)
            problem.addVariables(["x", "y", "c"], values)
            problem.addConstraint(VariableExactSumConstraint("c", ["x", "y"], multipliers=list(multipliers)))
            actual = {(s["x"], s["y"], s["c"]) for s in problem.getSolutions()}
            assert actual == expected, (multipliers, type(solver).__name__)
def test_sum_constraints_with_emptied_domain():
    """Fixed-bound sum constraints must not fail when a domain is emptied before their preprocessing."""
    from constraint import ExactSumConstraint, InSetConstraint, MaxSumConstraint, MinSumConstraint

    for sum_constraint in [ExactSumConstraint(3), MinSumConstraint(3), MaxSumConstraint(3)]:
        problem = constraint.Problem()
        problem.addVariables(["a", "b"], [1, 2])
        problem.addConstraint(InSetConstraint([5]), ["a"])
        problem.addConstraint(sum_constraint, ["a", "b"])
        assert problem.getSolutions() == []

    for sum_constraint in [ExactSumConstraint(10), MinSumConstraint(10), MaxSumConstraint(-10)]:
        problem = constraint.Problem()
        problem.addVariable("a", [1, 2])
        problem.addConstraint(sum_constraint, ["a"])
        assert problem.getSolutions() == []

    problem = constraint.Problem()
    problem.addVariables(["a", "b"], [1, 2])
    problem.addConstraint(InSetConstraint([5]), ["a"])
    problem.addConstraint("a + b == 3")
    assert problem.getSolutions() == []

    variable_constraints = [
        constraint.VariableExactSumConstraint("c", ["a", "b"]),
        constraint.VariableMinSumConstraint("c", ["a", "b"]),
        constraint.VariableMaxSumConstraint("c", ["a", "b"]),
        constraint.VariableExactProdConstraint("c", ["a", "b"]),
        constraint.VariableMinProdConstraint("c", ["a", "b"]),
        constraint.VariableMaxProdConstraint("c", ["a", "b"]),
    ]
    for variable_constraint in variable_constraints:
        problem = constraint.Problem()
        problem.addVariables(["a", "b", "c"], [1, 2])
        problem.addConstraint(InSetConstraint([5]), ["c"])
        problem.addConstraint(variable_constraint, ["a", "b", "c"])
        assert problem.getSolutions() == []

    problem = constraint.Problem()
    problem.addVariable("c", [-1])
    problem.addVariable("a", [2])
    problem.addVariable("b", [0.5])
    problem.addVariable("d", [-2, -1, 2])
    problem.addConstraint(constraint.VariableExactSumConstraint("c", ["a", "b", "d"]))
    assert problem.getSolutions() == []


ALL_SOLVERS = [
    lambda: constraint.OptimizedBacktrackingSolver(),
    lambda: constraint.OptimizedBacktrackingSolver(forwardcheck=False),
    lambda: constraint.BacktrackingSolver(),
    lambda: constraint.BacktrackingSolver(forwardcheck=False),
    lambda: constraint.RecursiveBacktrackingSolver(),
    lambda: constraint.RecursiveBacktrackingSolver(forwardcheck=False),
]


def solve(domains: dict, *constraints) -> list:
    """The solutions as sorted tuples in the order of the domains, which must be the same with every solver."""
    results = []
    for solver in ALL_SOLVERS:
        problem = constraint.Problem(solver())
        for variable, values in domains.items():
            problem.addVariable(variable, values)
        for constraint_and_variables in constraints:
            if isinstance(constraint_and_variables, tuple):
                problem.addConstraint(*constraint_and_variables)
            else:
                problem.addConstraint(constraint_and_variables)
        results.append(sorted(tuple(solution[v] for v in domains) for solution in problem.getSolutions()))
    assert all(result == results[0] for result in results), results
    return results[0]


def test_variable_listed_more_than_once_in_sum_constraint():
    """A variable that is listed more than once in a sum counts as often as it is listed."""
    from constraint import ExactSumConstraint, MaxSumConstraint, MinSumConstraint
    from constraint import VariableExactSumConstraint, VariableMaxSumConstraint, VariableMinSumConstraint

    domains = {"a": [1, 2, 3], "b": [1, 2]}
    assert solve(domains, (ExactSumConstraint(4), ["a", "a"])) == [(2, 1), (2, 2)]
    assert solve(domains, (ExactSumConstraint(5), ["a", "b", "a"])) == [(2, 1)]
    assert solve(domains, (MinSumConstraint(5), ["a", "a", "b"])) == [(2, 1), (2, 2), (3, 1), (3, 2)]
    assert solve(domains, (MaxSumConstraint(5), ["a", "b", "a"])) == [(1, 1), (1, 2), (2, 1)]
    # the multipliers of a repeated variable add up, here to 3 * a - b and to 0 * a + b
    assert solve(domains, (ExactSumConstraint(5, [1, -1, 2]), ["a", "b", "a"])) == [(2, 1)]
    assert solve(domains, (MaxSumConstraint(1, [1, 1, -1]), ["a", "b", "a"])) == [(1, 1), (2, 1), (3, 1)]
    assert solve({"a": [0.1, 0.2], "b": [0.3, 0.4]}, (ExactSumConstraint(0.5), ["a", "a", "b"])) == [(0.1, 0.3)]
    # the constraint object can be used again, and is not changed by the solve
    repeated = MinSumConstraint(5)
    assert solve(domains, (repeated, ["a", "a", "b"])) == solve(domains, (repeated, ["a", "a", "b"]))
    assert solve(domains, (repeated, ["a", "b"])) == [(3, 2)]

    domains = {"a": [1, 2, 3], "c": [3, 4, 6]}
    assert solve(domains, VariableExactSumConstraint("c", ["a", "a"])) == [(2, 4), (3, 6)]
    assert solve(domains, VariableExactSumConstraint("c", ["a", "a"], [1, 2, 1])) == [(1, 3), (2, 6)]
    assert solve(domains, VariableMinSumConstraint("c", ["a", "a"])) == [(2, 3), (2, 4), (3, 3), (3, 4), (3, 6)]
    assert solve(domains, VariableMaxSumConstraint("c", ["a", "a"])) == [(1, 3), (1, 4), (1, 6), (2, 4), (2, 6), (3, 6)]
    assert solve(domains, VariableMaxSumConstraint("c", ["a", "a"], [2, 2, 1])) == [(1, 4), (1, 6)]
    domains = {"a": [1, 2], "b": [1, 2], "c": [4, 5]}
    assert solve(domains, VariableExactSumConstraint("c", ["a", "b", "a"])) == [(1, 2, 4), (2, 1, 5)]
    # without repeated variables, the variables and multipliers are kept as they were given
    sum_vars, multipliers = ["a", "b"], [2, 3, 1]
    unchanged = VariableExactSumConstraint("c", sum_vars, multipliers)
    assert unchanged.sum_vars is sum_vars and unchanged._multipliers is multipliers


def test_large_integers_next_to_floats():
    """Integers are compared exactly at any magnitude, also when a float is involved (15 digits and more)."""
    import constraint as c
    from constraint import ExactSumConstraint, MaxProdConstraint, MaxSumConstraint, MinSumConstraint

    big = 10**15
    assert solve({"a": [big], "b": [1, 2]}, ExactSumConstraint(float(big + 1))) == [(big, 1)]
    assert solve({"a": [big], "b": [1, 2]}, "a + b == 1000000000000001.0") == [(big, 1)]
    assert solve({"a": [big], "b": [0.5, 1.0, 2.0]}, "a + b <= 1000000000000001") == [(big, 0.5), (big, 1.0)]
    assert solve({"a": [big], "b": [0.5, 1.0, 2.0]}, MaxSumConstraint(big + 1)) == [(big, 0.5), (big, 1.0)]
    assert solve({"a": [big], "b": [1.0, 2.0, 3.0]}, MinSumConstraint(float(big + 2))) == [(big, 2.0), (big, 3.0)]
    assert solve({"a": [big + 1], "b": [float(big + 1), float(big)]}, "a == b") == [(big + 1, float(big + 1))]
    assert solve({"a": [big + 1], "b": [float(big + 1), float(big)], "c": [1]}, "a != b") == [(big + 1, float(big), 1)]
    assert solve({"a": [big + 1, big + 3], "b": [1.0, 3.0]}, MaxProdConstraint(float(big + 2))) == [(big + 1, 1.0)]
    assert solve({"a": [big + 1, big + 3], "b": [1.0]}, "2 * a - b <= 2000000000000001") == [(big + 1, 1.0)]

    # beyond 2 ** 53 a float can not hold every integer, which the pruning on partial sums and products allows for
    huge = 10**17
    assert solve({"a": [huge + 1], "b": [1.0, 2]}, c.ExactProdConstraint(1e17)) == [(huge + 1, 1.0)]
    assert solve({"a": [huge + 1], "b": [1.0, 2]}, MaxProdConstraint(1e17)) == [(huge + 1, 1.0)]
    domains = {"a": [0, 0.5, 1.0], "b": [huge + 2], "c": [-huge], "d": [0]}
    assert solve(domains, c.VariableMaxSumConstraint("d", ["a", "b", "c"])) == [
        (0.5, huge + 2, -huge, 0), (1.0, huge + 2, -huge, 0),
    ]
    assert solve(domains, c.VariableExactSumConstraint("d", ["a", "b", "c"])) == [
        (0.5, huge + 2, -huge, 0), (1.0, huge + 2, -huge, 0),
    ]
    domains = {"a": [0, -0.5, -1.0], "b": [-huge - 2], "c": [huge], "d": [0]}
    assert solve(domains, c.VariableMinSumConstraint("d", ["a", "b", "c"])) == [
        (-1.0, -huge - 2, huge, 0), (-0.5, -huge - 2, huge, 0),
    ]

    # strict comparisons are mapped to the next whole number, for integers and floats alike
    whole_floats = {"x": [1e14 - 1, 1e14, 1e14 + 1, 1e14 + 2]}
    assert solve(whole_floats, "x > 1e14") == [(1e14 + 1,), (1e14 + 2,)]
    assert solve(whole_floats, "x < 100000000000001") == [(1e14 - 1,), (1e14,)]
    assert solve(whole_floats, "100000000000001.0 > x") == [(1e14 - 1,), (1e14,)]
    assert solve({"a": [big, big + 1, big + 2], "b": [0.0, 1.0]}, "a + b < 1000000000000002.0") == [
        (big, 0.0), (big, 1.0), (big + 1, 0.0),
    ]
    assert solve({"a": [2.0**60, 2.0**60 + 256], "b": [1, 2]}, f"a * b > {2**60}") == [
        (2.0**60, 2), (2.0**60 + 256, 1), (2.0**60 + 256, 2),
    ]
    # a float of 15 digits and more is rounded to a whole number, as its decimals are beyond the precision
    assert solve({"x": [1e14 + 0.25, 1e14 + 1.25]}, "x > 1e14") == [(1e14 + 1.25,)]
    assert solve({"x": [1e14 + 0.25, 1e14 + 1.25]}, "x == 100000000000000") == [(1e14 + 0.25,)]


def test_integer_bounds_beyond_the_range_of_floats():
    """An integer that is too large to be a float can be used as a bound next to floats."""
    import constraint as c

    huge = 10**400
    domains = {"x": [1.5, 4], "y": [1.5]}
    everything = [(1.5, 1.5), (4, 1.5)]
    for upper, lower in [
        (c.MaxSumConstraint, c.MinSumConstraint),
        (c.MaxProdConstraint, c.MinProdConstraint),
    ]:
        assert solve(domains, upper(huge)) == everything
        assert solve(domains, lower(-huge)) == everything
        assert solve(domains, upper(-huge)) == []
        assert solve(domains, lower(huge)) == []
    for exact in [c.ExactSumConstraint, c.ExactProdConstraint]:
        assert solve(domains, exact(huge)) == []
        assert solve(domains, exact(-huge)) == []
    assert solve({"x": [1.5, 4]}, "x <= 10 ** 400") == [(1.5,), (4,)]
    assert solve({"x": [1.5, 4]}, "x < 10 ** 400") == [(1.5,), (4,)]
    assert solve({"x": [1.5, 4]}, "x > -10 ** 400") == [(1.5,), (4,)]
    assert solve({"x": [1, 4]}, "x < 2 ** 1024") == [(1,), (4,)]
    assert solve({"x": [1, 2**1024, 2**1024 + 1]}, "x > 2 ** 1024") == [(2**1024 + 1,)]
    assert solve(domains, "x + y < 10 ** 400") == everything
    assert solve(domains, "x * y < 10 ** 400") == everything
