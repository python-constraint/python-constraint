"""Tests that a solve does not affect the problem: repeated, interleaved and concurrent solves give the same result."""

import copy
import sys
import threading
from itertools import islice

import pytest

from constraint import (
    AllDifferentConstraint,
    BacktrackingSolver,
    Domain,
    ExactSumConstraint,
    MaxProdConstraint,
    MaxSumConstraint,
    MinSumConstraint,
    OptimizedBacktrackingSolver,
    ParallelSolver,
    Problem,
    RecursiveBacktrackingSolver,
)

iterating_solvers = {
    "backtracking": lambda: BacktrackingSolver(),
    "backtracking, no forward check": lambda: BacktrackingSolver(forwardcheck=False),
    "optimized": lambda: OptimizedBacktrackingSolver(),
    "optimized, no forward check": lambda: OptimizedBacktrackingSolver(forwardcheck=False),
    "recursive": lambda: RecursiveBacktrackingSolver(),
    "recursive, no forward check": lambda: RecursiveBacktrackingSolver(forwardcheck=False),
}


def exact_sum(problem):
    problem.addVariables(["a", "b"], [1, 2, 3])
    problem.addConstraint(ExactSumConstraint(4))


def all_different(problem):
    problem.addVariables(["a", "b", "c"], [1, 2, 3, 4])
    problem.addConstraint(AllDifferentConstraint())


def string_constraints(problem):
    problem.addVariables(["a", "b", "c"], [1, 2, 3, 4, 5])
    problem.addConstraint(["a + b == c", "a * b <= 6", "a != b"])


def mixed_constraints(problem):
    problem.addVariable("a", [4, 1, 3, 2])
    problem.addVariable("b", [0, 2, 5])
    problem.addVariable("c", [3, -1, 2])
    problem.addVariable("d", [1, 2])
    problem.addConstraint(MaxSumConstraint(8))
    problem.addConstraint(MinSumConstraint(2), ["a", "c"])
    problem.addConstraint(MaxProdConstraint(8), ["a", "b"])
    problem.addConstraint(lambda b, d: b != d, ["b", "d"])
    problem.addConstraint("a - c > 0")


problems = {
    "exact sum": (exact_sum, 3),
    "all different": (all_different, 24),
    "string constraints": (string_constraints, 8),
    "mixed constraints": (mixed_constraints, 12),
}


def build(define, solver) -> Problem:
    problem = Problem(solver)
    define(problem)
    return problem


def stored_domains(problem: Problem) -> dict:
    return {variable: list(domain) for variable, domain in problem._variables.items()}


problem_and_solver = pytest.mark.parametrize(
    "define, size, solver",
    [
        pytest.param(define, size, solver, id=f"{problem_name}, {solver_name}")
        for problem_name, (define, size) in problems.items()
        for solver_name, solver in iterating_solvers.items()
    ],
)


@problem_and_solver
def test_single_solution_then_all_solutions(define, size, solver):
    """Asking for one solution first does not change the result of asking for all of them."""
    expected = build(define, solver()).getSolutions()
    assert len(expected) == size
    expected_first = build(define, solver()).getSolution()

    problem = build(define, solver())
    domains_before = stored_domains(problem)
    assert problem.getSolution() == expected_first
    assert problem.getSolutions() == expected
    assert problem.getSolution() == expected_first
    assert list(problem.getSolutionIter()) == expected
    assert stored_domains(problem) == domains_before


@problem_and_solver
def test_repeated_solves_return_the_same_order(define, size, solver):
    """Every solve of an unchanged problem returns the same solutions in the same order."""
    problem = build(define, solver())
    first = problem.getSolutions()
    ordered = problem.getSolutionsOrderedList()
    listdict = problem.getSolutionsAsListDict()
    assert len(first) == size
    for _ in range(3):
        assert problem.getSolutions() == first
        assert problem.getSolutionsOrderedList() == ordered
        assert problem.getSolutionsAsListDict() == listdict
    assert ordered == build(define, solver()).getSolutionsOrderedList()


@problem_and_solver
def test_partly_consumed_iterator_and_other_solves(define, size, solver):
    """An iterator that is not exhausted does not affect other solves, and other solves do not affect it."""
    expected = build(define, solver()).getSolutions()

    problem = build(define, solver())
    iterator = problem.getSolutionIter()
    seen = list(islice(iterator, 2))
    assert problem.getSolutions() == expected
    assert problem.getSolution() == build(define, solver()).getSolution()
    seen.extend(iterator)
    assert seen == expected

    # an abandoned iterator
    abandoned = problem.getSolutionIter()
    next(abandoned)
    del abandoned
    assert problem.getSolutions() == expected


@problem_and_solver
def test_interleaved_iterators(define, size, solver):
    """Several iterators over the same problem can be advanced in turn."""
    expected = build(define, solver()).getSolutions()

    problem = build(define, solver())
    iterators = [problem.getSolutionIter() for _ in range(3)]
    seen = [[] for _ in iterators]
    for step in range(size + 1):
        for index, iterator in enumerate(iterators):
            # advance the iterators at a different pace
            seen[index].extend(islice(iterator, 1 + (step + index) % 2))
    assert seen == [expected] * 3


@pytest.mark.parametrize("solver", iterating_solvers.values(), ids=iterating_solvers.keys())
def test_variable_added_after_solve(solver):
    """A constraint on all variables is applied to the variables at the time of each solve."""
    problem = Problem(solver())
    problem.addVariables(["a", "b"], [1, 2, 3])
    problem.addConstraint(MaxSumConstraint(3))
    assert problem.getSolution() is not None
    assert len(problem.getSolutions()) == 3

    # with c the sum is at most 3 for every combination of a and b
    problem.addVariable("c", [-5])
    assert len(problem.getSolutions()) == 9
    assert stored_domains(problem) == {"a": [1, 2, 3], "b": [1, 2, 3], "c": [-5]}


@pytest.mark.parametrize("solver", iterating_solvers.values(), ids=iterating_solvers.keys())
def test_constraint_added_after_solve(solver):
    """Solutions that an earlier solve ruled out for good are not lost when the problem is extended."""
    problem = Problem(solver())
    problem.addVariables(["a", "b"], [1, 2, 3])
    problem.addConstraint("a + b >= 5")
    assert problem.getSolution() is not None
    assert len(problem.getSolutions()) == 3

    problem.reset()
    problem.addVariables(["a", "b"], [1, 2, 3])
    problem.addConstraint("a + b <= 3")
    assert len(problem.getSolutions()) == 3


def test_switching_solvers_between_solves():
    """The result of a solver does not depend on the solves done before with another solver."""
    expected = {name: build(mixed_constraints, solver()).getSolutions() for name, solver in iterating_solvers.items()}
    problem = build(mixed_constraints, None)
    for _ in range(2):
        for name, solver in iterating_solvers.items():
            problem.setSolver(solver())
            assert problem.getSolution() is not None
            assert problem.getSolutions() == expected[name]


@pytest.mark.parametrize("process_mode", [False, True], ids=["threads", "processes"])
def test_parallel_solver_repeated_solves(process_mode):
    """The parallel solver returns the same result for every solve, also after another solver was used."""
    problem = build(string_constraints, OptimizedBacktrackingSolver())
    assert problem.getSolution() is not None
    iterator = problem.getSolutionIter()
    next(iterator)

    with pytest.warns(UserWarning):
        expected = build(string_constraints, ParallelSolver(process_mode=process_mode)).getSolutions()
    assert len(expected) == 8
    problem.setSolver(ParallelSolver(process_mode=process_mode))
    assert problem.getSolutions() == expected
    assert problem.getSolutions() == expected
    assert len(list(iterator)) == 7


@pytest.mark.parametrize("solver", iterating_solvers.values(), ids=iterating_solvers.keys())
def test_solves_from_several_threads(solver):
    """One problem can be solved from several threads at the same time."""

    def define(problem):
        problem.addVariables(["a", "b", "c", "d", "e"], [1, 2, 3, 4, 5])
        problem.addConstraint(AllDifferentConstraint())
        problem.addConstraint("a + b <= 7")
        problem.addConstraint(lambda c, d: c != d + 1, ["c", "d"])

    expected = build(define, solver()).getSolutions()
    assert len(expected) == 78
    problem = build(define, solver())
    results = []

    def solve():
        try:
            for _ in range(5):
                results.append(problem.getSolutions())
        except Exception as error:  # noqa: BLE001
            results.append(error)

    switch_interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-5)  # switch between the threads often, so that the solves overlap
    try:
        threads = [threading.Thread(target=solve) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        sys.setswitchinterval(switch_interval)

    assert len(results) == 20
    assert all(result == expected for result in results)


def test_domain_given_with_hidden_values():
    """Values hidden in a domain that is given to the problem are values of that domain, in every solve."""
    domain = Domain([1, 2, 3, 4])
    domain.pushState()
    domain.hideValue(4)
    problem = Problem()
    problem.addVariable("a", domain)
    problem.addConstraint(lambda a: a != 1, ["a"])

    assert sorted(solution["a"] for solution in problem.getSolutions()) == [2, 3, 4]
    assert sorted(solution["a"] for solution in problem.getSolutions()) == [2, 3, 4]
    # the given domain itself is left as it was
    assert list(domain) == [1, 2, 3]
    domain.popState()
    assert list(domain) == [1, 2, 3, 4]


def test_copy_of_domain_is_independent():
    """A copy of a domain has its own visible and hidden values and saved states."""

    class NamedDomain(Domain):
        def __init__(self, name, values):
            super().__init__(values)
            self.name = name

    domain = NamedDomain("size", [1, 2, 3, 4])
    domain.pushState()
    domain.hideValue(4)

    duplicate = copy.copy(domain)
    assert type(duplicate) is NamedDomain
    assert duplicate.name == "size"
    assert list(duplicate) == [1, 2, 3]

    # changes to the copy do not reach the original
    duplicate.pushState()
    duplicate.hideValue(1)
    assert list(duplicate) == [2, 3]
    assert list(domain) == [1, 2, 3]
    duplicate.resetState()
    assert sorted(duplicate) == [1, 2, 3, 4]
    assert list(domain) == [1, 2, 3]

    # and the other way around
    domain.popState()
    assert list(domain) == [1, 2, 3, 4]
    assert sorted(duplicate) == [1, 2, 3, 4]
    domain.hideValue(2)
    assert sorted(duplicate) == [1, 2, 3, 4]
