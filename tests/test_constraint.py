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
