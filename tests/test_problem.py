from constraint import Constraint, Domain, Problem


def test_addVariable_support_domain_subclasses():
    class MyCustomDomain(Domain):
        pass

    class MyConstraint(Constraint):
        def __call__(self, variables, domains, assignments, forwardcheck=False):
            assert isinstance(domains["x"], Domain)
            assert isinstance(domains["y"], MyCustomDomain)
            return True

    problem = Problem()
    problem.addVariable("x", [0, 1])
    problem.addVariable("y", MyCustomDomain([0, 1]))
    problem.addConstraint(MyConstraint())
    solution = problem.getSolution()

    possible_solutions = [
        {"x": 0, "y": 0},
        {"x": 0, "y": 1},
        {"x": 1, "y": 0},
        {"x": 1, "y": 1},
    ]

    assert solution in possible_solutions


def test_add_variable_with_tuple_key_and_set_domain():
    problem = Problem()
    cell = (0, 1)
    problem.addVariable(cell, {1, 2})

    assert {solution[cell] for solution in problem.getSolutions()} == {1, 2}


def test_ordered_solutions_with_one_requested_variable():
    problem = Problem()
    problem.addVariable("x", [1])
    problem.addVariable("y", [2])

    assert problem.getSolutionsOrderedList() == [(1, 2)]
    assert problem.getSolutionsOrderedList(order=["y", "x"]) == [(2, 1)]
    assert problem.getSolutionsOrderedList(order=["y"]) == [(2,)]


def test_reset_clears_string_constraints():
    problem = Problem()
    problem.addVariables(["x", "y"], [0, 1])
    problem.addConstraint("x != y")
    assert len(problem.getSolutions()) == 2

    problem.reset()
    problem.addVariables(["x", "y"], [0, 1])
    assert len(problem.getSolutions()) == 4


def test_addVariable_string_constraint():
    problem = Problem()
    problem.addVariable("x", [0, 1])
    problem.addVariable("y", [0, 1])
    problem.addConstraint("x != y")
    solutions = problem.getSolutions()

    possible_solutions = [
        {"x": 0, "y": 1},
        {"x": 1, "y": 0},
    ]

    assert len(solutions) == len(possible_solutions)
    for solution in solutions:
        assert solution in possible_solutions

    assert solution in possible_solutions

def test_addVariable_string_constraints():
    problem = Problem()
    problem.addVariable("x", [0, 1, 2])
    problem.addVariable("y", [0, 1, 2])
    problem.addConstraint(["x >= 1", "y > 0", "x != y"])
    solutions = problem.getSolutions()

    possible_solutions = [
        {"x": 1, "y": 2},
        {"x": 2, "y": 1},
    ]

    assert len(solutions) == len(possible_solutions)
    for solution in solutions:
        assert solution in possible_solutions

    assert solution in possible_solutions

