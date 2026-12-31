import pytest

from constraint import (
    Problem,
    compile_to_constraints,
    parse_restrictions,
    Constraint,
    FunctionConstraint,
    CompilableFunctionConstraint,
    ExactSumConstraint,
    MinSumConstraint,
    MaxSumConstraint,
    ExactProdConstraint,
    MinProdConstraint,
    MaxProdConstraint,
    VariableExactSumConstraint,
)
from constraint.parser import extract_operators, is_or_evals_to_number
from collections.abc import Iterable


def test_parse_restrictions():
    domains = {"x": [50, 100], "y": [0, 1]}
    constraints = ["x != 320", "y == 0 or x % 32 != 0", "50 <= x * y < 100"]

    # test the conversion to constraints
    parsed_multi_constraints = parse_restrictions(constraints, domains)
    assert isinstance(parsed_multi_constraints, list) and isinstance(parsed_multi_constraints[0], tuple)
    assert len(parsed_multi_constraints) == 4
    parsed, params = parsed_multi_constraints[0]
    assert isinstance(parsed, str)
    assert params == ["x"]
    parsed, params = parsed_multi_constraints[1]
    assert isinstance(parsed, str)
    assert all(param in domains for param in params)
    parsed, params = parsed_multi_constraints[2]
    assert isinstance(parsed, MinProdConstraint)
    assert all(param in domains for param in params)
    parsed, params = parsed_multi_constraints[3]
    assert isinstance(parsed, MaxProdConstraint)
    assert all(param in domains for param in params)

    # test the conversion to constraints with a real-world edge-case
    rw_domains = dict()
    rw_domains["x"] = [1, 2, 3, 4, 5, 6, 7, 8]
    rw_domains["y"] = [1, 2, 3, 4, 5, 6, 7, 8]
    parsed_constraint, params_constraint = parse_restrictions(["x*y<30"], rw_domains)[0]
    assert all(param in rw_domains for param in params_constraint)
    assert isinstance(parsed_constraint, MaxProdConstraint)
    assert 29 < parsed_constraint._maxprod < 30
    parsed_constraint, params_constraint = parse_restrictions(["30<x*y"], rw_domains)[0]
    assert all(param in rw_domains for param in params_constraint)
    assert isinstance(parsed_constraint, MinProdConstraint)
    assert 30 < parsed_constraint._minprod < 31


def test_compile_to_constraints():
    domains = {"x": [50, 100], "y": [0, 1]}
    constraints = [
        "x != 320",  # FunctionConstraint
        "y == 0 or x % 32 != 0",  # FunctionConstraint
        "x == 100",  # ExactSumConstraint
        "100 == x + y",  # ExactSumConstraint
        "x + y >= -1",  # MinSumConstraint
        "x == 100+y",  # FunctionConstraint
        "x == x+y",  # VariableExactSumConstraint
        "51 <= x+y",  # MinSumConstraint
        "50 < x+y",  # MinSumConstraint
        "100-y >= x",  # MaxSumConstraint
        "100 == x-y",  # FunctionConstraint
        "x / y == 100",  # FunctionConstraint
        "x / y == x",  # FunctionConstraint
        "x / y <= x",  # FunctionConstraint
        "x / y >= x",  # FunctionConstraint
        "50 <= x * y < 100",  # becomes splitted MinProdConstraint and MaxProdConstraint
    ]
    expected_constraint_types = [
        FunctionConstraint,
        FunctionConstraint,
        ExactSumConstraint,
        ExactSumConstraint,
        MinSumConstraint,
        FunctionConstraint,  # TODO should be VariableExactSumConstraint after Roadmap point 1 is implemented
        VariableExactSumConstraint,
        MinSumConstraint,
        MinSumConstraint,
        MaxSumConstraint,  # with rewriting "100-y >= x" becomes "100 >= x+y"
        FunctionConstraint,  # TODO should be VariableExactSumConstraint after Roadmap point 1 is implemented # with rewriting "100 == x-y" becomes "100+y == x"
        FunctionConstraint,  # Division keeps its original Python semantics.
        FunctionConstraint,
        FunctionConstraint,
        FunctionConstraint,
        MinProdConstraint,
        MaxProdConstraint,
    ]

    compiled = compile_to_constraints(constraints, domains, picklable=False)
    # assert len(compiled) == len(expected_constraint_types)
    for r, vals, r_str in compiled:
        assert isinstance(r, Constraint)
        assert isinstance(vals, Iterable) and all(isinstance(v, str) for v in vals)
        if isinstance(r, (FunctionConstraint, CompilableFunctionConstraint)):
            assert isinstance(r_str, str)
        else:
            assert r_str is None

    # check whether the expected types match (may have to be adjusted to be order independent in future)
    for i, (r, _, cons) in enumerate(compiled):
        expected = expected_constraint_types[i]
        assert isinstance(
            r, expected
        ), f"Expected {expected} but got {type(r)} for constraint {constraints[i]}"  # the constraint lookup is correct until there are split restrictions
        if callable(expected):
            assert callable(r)


def test_compile_to_constraints_picklable():
    domains = {"x": [50, 100], "y": [0, 1]}
    constraints = ["x != 320", "y == 0 or x % 32 != 0", "50 <= x * y < 100"]
    expected_constraint_types = [
        CompilableFunctionConstraint,
        CompilableFunctionConstraint,
        MinProdConstraint,
        MaxProdConstraint,
    ]

    compiled = compile_to_constraints(constraints, domains, picklable=True)
    assert len(compiled) == len(expected_constraint_types)
    for r, vals, r_str in compiled:
        assert isinstance(r, Constraint)
        assert isinstance(vals, Iterable) and all(isinstance(v, str) for v in vals)
        if isinstance(r, (FunctionConstraint, CompilableFunctionConstraint)):
            assert isinstance(r_str, str)
        else:
            assert r_str is None

    # check whether the expected types match (may have to be adjusted to be order independent in future)
    for i, (r, _, _) in enumerate(compiled):
        expected = expected_constraint_types[i]
        if callable(expected):
            assert callable(r)
        else:
            assert isinstance(r, expected)


def test_compile_non_numeric():
    domains = {"x": ["a2", "b4", "c6"], "y": [True, False]}
    constraints = ["x == 'a'", "y == 'd' or x != 'b'", "'a' <= x + y < 'c'"]

    compiled = compile_to_constraints(constraints, domains, picklable=False)

    assert len(compiled) == 4
    for r, vals, r_str in compiled:
        assert isinstance(r, (Constraint, CompilableFunctionConstraint))
        assert isinstance(vals, Iterable) and all(isinstance(v, str) for v in vals)
        if isinstance(r, (FunctionConstraint, CompilableFunctionConstraint)):
            assert isinstance(r_str, str)
        else:
            assert r_str is None


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_is_or_evals_to_number():
    # Test cases where the expression evaluates to a number
    assert is_or_evals_to_number(" 42 ") == 42
    assert is_or_evals_to_number("-42") == -42
    assert is_or_evals_to_number(" +3.14 ") == 3.14
    assert is_or_evals_to_number("4.16 + 1.84") == 6
    assert is_or_evals_to_number("1 + 2 * 3 / 4") == 2.5

    # Test cases where the expression does not evaluate to a number
    assert is_or_evals_to_number("x+2") is None
    assert is_or_evals_to_number("2 + '3'") is None
    assert is_or_evals_to_number("x1 + y2") is None
    assert is_or_evals_to_number("3 + 2j") is None


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_extract_operators():
    expression_and_solutions = [
        ("-3<=x+y", ["+"]),  # should find: +
        ("-3 <= x + y", ["+"]),  # should find: +
        ("x+y>=-1", ["+"]),  # should find: +
        ("x-y", ["-"]),  # should find: -
        ("x**2-1", ["**", "-"]),  # should find: **, -
        ("x+2+-1", ["+", "+"]),  # should find: +, +
        ("a*b+c/d-e", ["*", "+", "/", "-"]),  # should find: *, +, /, -
        ("a * b + c / d - e", ["*", "+", "/", "-"]),  # should find: *, +, /, -
        ("-x**2+3", ["**", "+"]),  # should find: **, +
    ]

    for expr, solution in expression_and_solutions:
        assert (
            extract_operators(expr) == solution
        ), f"Failed for expression {expr}: expected {solution}, got {extract_operators(expr)}"


def test_variable_constraints_with_unsupported_operators():
    import itertools

    from constraint import Problem

    domains = {"a": [-1, 0, 1, 2], "b": [0, 1, 2], "c": [-1, 0, 1], "d": [0, 1, 2, 3]}
    for restriction in [
        "a + b - c == d",
        "d == a + b - c",
        "d >= a - b + c",
        "a ** b == d",
        "d <= a ** b",
        "-a + b == c",
        "a + b == -c",
        "a * -b == d",
        "a >= -b",
    ]:
        compiled = compile_to_constraints([restriction], domains, picklable=False)
        assert isinstance(compiled[0][0], FunctionConstraint), restriction

        problem = Problem()
        for name, values in domains.items():
            problem.addVariable(name, values)
        problem.addConstraint(restriction)
        names = list(domains)
        expected = {
            values
            for values in itertools.product(*domains.values())
            if eval(restriction, {}, dict(zip(names, values)))
        }
        actual = {tuple(solution[name] for name in names) for solution in problem.getSolutions()}
        assert actual == expected, restriction


def test_mapping_to_builtin_constraints():
    """Check which constraint each form of restriction is mapped to, and the parameters it applies to."""
    domains = {"x": [1, 2, 3], "y": [1, 2, 3], "z": [1, 2, 3]}
    function = "function"
    cases = [
        # a sum or product of parameters compared to a number
        ("x <= 2", ["MaxSumConstraint"], [["x"]]),
        ("2 <= x", ["MinSumConstraint"], [["x"]]),
        ("(x) == 2", ["ExactSumConstraint"], [["x"]]),
        ("x + y + z >= 4", ["MinSumConstraint"], [["x", "y", "z"]]),
        ("(x + y) <= 2 + 3", ["MaxSumConstraint"], [["x", "y"]]),
        ("x * y * z == 6", ["ExactProdConstraint"], [["x", "y", "z"]]),
        ("4 >= y * (x)", ["MaxProdConstraint"], [["y", "x"]]),
        ("2 * 3 <= x * y", ["MinProdConstraint"], [["x", "y"]]),
        ("x <= 7 // 2 + 2 ** 3 - 7 % 4 - 6 / 3", ["MaxSumConstraint"], [["x"]]),
        ("x <= -(-2)", ["MaxSumConstraint"], [["x"]]),
        ("x <= 1 / 0", [function], [["x"]]),
        ("x <= 2 ** 10000", [function], [["x"]]),
        ("x <= (-8) ** 0.5", [function], [["x"]]),
        # numbers and subtracted parameters are moved to the other side
        ("x - 1 >= 1", ["MinSumConstraint"], [["x"]]),
        ("x + y - 1 <= 3", ["MaxSumConstraint"], [["x", "y"]]),
        ("4 - y >= x", ["MaxSumConstraint"], [["y", "x"]]),
        # a sum or product of parameters compared to another parameter
        ("x + y == z", ["VariableExactSumConstraint"], [["x", "y", "z"]]),
        ("z >= x + y", ["VariableMaxSumConstraint"], [["z", "x", "y"]]),
        ("x <= y", ["VariableMinSumConstraint"], [["x", "y"]]),
        ("z - y == x", ["VariableExactSumConstraint"], [["z", "y", "x"]]),
        ("x * y <= z", ["VariableMaxProdConstraint"], [["x", "y", "z"]]),
        ("z == x * y", ["VariableExactProdConstraint"], [["z", "x", "y"]]),
        # chained comparisons are split
        ("1 <= x * y < 4", ["MinProdConstraint", "MaxProdConstraint"], [["x", "y"], ["x", "y"]]),
        ("1<x<=y", ["MinSumConstraint", "VariableMinSumConstraint"], [["x"], ["x", "y"]]),
        ("x != y != z", [function, function], [["x", "y"], ["y", "z"]]),
        # equality of all parameters
        ("x == y == z", ["AllEqualConstraint"], [["x", "y", "z"]]),
        # anything else is evaluated as a function of the parameters involved
        ("x != y", [function], [["x", "y"]]),
        ("x + y < z", [function], [["x", "y", "z"]]),
        ("x + x <= z", [function], [["x", "z"]]),
        ("x * x <= z", [function], [["x", "z"]]),
        ("x + y <= z + 1", [function], [["x", "y", "z"]]),
        ("x - y <= 1", [function], [["x", "y"]]),
        ("2 * x <= y", [function], [["x", "y"]]),
        ("-x <= y", [function], [["x", "y"]]),
        ("x % 2 == 0", [function], [["x"]]),
        ("abs(x - y) <= 1", [function], [["x", "y"]]),
        ("x <= y or y <= z", [function], [["x", "y", "z"]]),
        ("x == y and y == z", [function], [["x", "y", "z"]]),
        ("unknown + x <= y", [function], [["x", "y"]]),
        ("1 < 2", [function], [[]]),
    ]
    for restriction, expected_types, expected_params in cases:
        parsed = parse_restrictions([restriction], domains)
        types = [function if isinstance(constraint, str) else type(constraint).__name__ for constraint, _ in parsed]
        assert types == expected_types, restriction
        assert [params for _, params in parsed] == expected_params, restriction

    # all different and all equal apply when every parameter is involved, also for values that are not numbers
    text_domains = {"s": ["a", "b"], "t": ["a", "c"]}
    assert type(parse_restrictions(["s != t"], text_domains)[0][0]).__name__ == "AllDifferentConstraint"
    assert type(parse_restrictions(["s == t"], text_domains)[0][0]).__name__ == "AllEqualConstraint"
    assert isinstance(parse_restrictions(["s + t == 'ab'"], text_domains)[0][0], str)

    # the number of a built-in constraint is the number in the restriction, with strict comparisons kept exclusive
    assert parse_restrictions(["x + y - 1 <= 3"], domains)[0][0]._maxsum == 4
    assert parse_restrictions(["4 - y >= x"], domains)[0][0]._maxsum == 4
    assert parse_restrictions(["x <= 7 // 2 + 2 ** 3 - 7 % 4 - 6 / 3"], domains)[0][0]._maxsum == 6
    assert 1 < parse_restrictions(["x > 1"], domains)[0][0]._minsum < 2
    assert parse_restrictions(["x > 10**15"], {"x": [10**15, 10**15 + 1]})[0][0]._minsum == 10**15 + 1
    assert parse_restrictions(["x < 10**15"], {"x": [10**15, 10**15 - 1]})[0][0]._maxsum == 10**15 - 1
    assert isinstance(parse_restrictions(["x > inf"], {"x": [0.5], "inf": [float("inf")]})[0][0], str)
    assert isinstance(parse_restrictions(["x > 1e400"], {"x": [0.5, 1]})[0][0], str)


def test_restriction_that_is_not_an_expression():
    """A restriction that is not valid Python is reported when it is compiled."""
    import pytest

    assert isinstance(parse_restrictions(["x <=> y"], {"x": [1], "y": [1]})[0][0], str)
    with pytest.raises(SyntaxError):
        compile_to_constraints(["x <=> y"], {"x": [1], "y": [1]})


def test_floats_are_rounded_in_function_restrictions():
    """Restrictions that are not mapped to a built-in constraint compare floats at the same precision as those do."""
    def function_source(restriction: str, domains: dict) -> str:
        parsed = parse_restrictions([restriction], domains)
        assert len(parsed) == 1 and isinstance(parsed[0][0], str), parsed
        return parsed[0][0]

    # nothing changes when no floats can be involved in a comparison
    integers = {"x": [1, 2], "y": [1, 2], "s": ["a", "b"]}
    for restriction in ["2 * x == y", "x % 2 == 0 or y // 2 >= 1", "s == 'a' or x in (1, 2)", "x - y < 2 or x == y", "min(x, y, 2) > max(x - y, 0)"]:
        expected = "def r(x, y): " if "s" not in restriction else "def r(s, x): "
        assert function_source(restriction, integers).replace(expected, "") == f"return {restriction} \n"

    # floats in the domains, in the restriction or from a division are rounded before they are compared
    floats = {"x": [0.1, 0.2], "y": [0.3]}
    for restriction, domains in [
        ("2 * x == y", floats),
        ("2 * x == 0.6000000000000001", floats),
        ("x / y <= 2", integers),
        ("x ** y != 4", integers),
        ("abs(x - y) < 1", floats),
        ("min(x, y) < max([x, y])", integers),
    ]:
        source = function_source(restriction, domains)
        assert "round(" in source and restriction in source, source
        compile(source, "<string>", "exec")

    # a number in the restriction is rounded as it is parsed
    source = function_source("2 * x == 0.6000000000000001", integers)
    assert "return 2 * x == 0.6  # 2 * x == 0.6000000000000001" in source

    def solutions(restriction: str, domains: dict) -> list:
        problem = Problem()
        for variable, values in domains.items():
            problem.addVariable(variable, values)
        problem.addConstraint(restriction)
        return sorted(tuple(solution[v] for v in domains) for solution in problem.getSolutions())

    for restriction, domains, expected in [
        ("x + 2 * y == z", {"x": [0.1], "y": [0.1, 0.2], "z": [0.3, 0.5]}, [(0.1, 0.1, 0.3), (0.1, 0.2, 0.5)]),
        ("x / y == 0.3", {"x": [0.3, 0.9], "y": [1, 3]}, [(0.3, 1), (0.9, 3)]),
        ("not (2 * x == y)", {"x": [0.1, 0.15], "y": [0.2, 0.3]}, [(0.1, 0.3), (0.15, 0.2)]),
        ("2 * x < y", {"x": [0.15, 0.1], "y": [0.30000000000000004, 0.3]}, [(0.1, 0.3), (0.1, 0.30000000000000004)]),
        ("[v for v in (x, y) if 2 * v > 0.6] == [y]", {"x": [0.1, 0.3], "y": [0.4]}, [(0.1, 0.4), (0.3, 0.4)]),
        # values that are not numbers are left alone
        ("x * 1.0 == y or s == 'a'", {"x": [1], "y": [2], "s": ["a", "b"]}, [(1, 2, "a")]),
    ]:
        assert solutions(restriction, domains) == expected, restriction


def test_precision_of_float_comparisons():
    """Floats are compared at 14 significant digits and at most 12 decimals, and at least as whole numbers."""
    from constraint.constraints import round_float, round_number
    from constraint.parser import _next_distinct_number

    for number, expected in [
        (0.1 + 0.2, 0.3),
        (1000000.1 + 0.2, 1000000.3),
        (0.99999999999, 0.99999999999),
        (0.9999999999999, 1.0),
        (99.9999999999999, 100.0),
        (1e-11, 1e-11),
        (4e-13, 0.0),
        (-0.1 - 0.2, -0.3),
        (2.0**40, 2.0**40),
        (12345678901234.56, 12345678901235.0),
        # numbers of 15 digits and more are rounded to a whole number, so that integers are told apart
        (123456789012345.6, 123456789012346.0),
        (-123456789012345.6, -123456789012346.0),
        (1e14 + 1, 1e14 + 1),
        (1e15 + 0.75, 1e15 + 1),
        (2.0**52 - 0.5, 2.0**52),
        (2.0**53 + 2, 2.0**53 + 2),
        (1e300 * 3, 3e300),
        (float("inf"), float("inf")),
        (float("-inf"), float("-inf")),
    ]:
        assert round_float(number) == expected, number
        assert type(round_float(number)) is float
    assert round_float(float("nan")) != round_float(float("nan"))
    # a float that holds a whole number is equal to that integer at any magnitude
    for integer in [99, 10**13 + 1, 10**14 - 1, 10**14, 10**14 + 1, 10**15 + 1, 2**52 - 1, 2**52 + 1, 2**53, 2**60]:
        assert round_float(float(integer)) == integer and round_float(float(-integer)) == -integer, integer
    assert round_number(2**60 + 1) == 2**60 + 1 and round_number("a") == "a" and round_number(True) is True

    for number, below, above in [
        (0, -1e-12, 1e-12),
        (0.3, 0.299999999999, 0.300000000001),
        (1, 0.999999999999, 1.000000000001),
        (100, 99.999999999999, 100.00000000001),
        (-100, -100.00000000001, -99.999999999999),
        (1000.0, 999.99999999999, 1000.0000000001),
        (123456.7, 123456.69999999, 123456.70000001),
        (10**14 - 1, 99999999999998.0, 1e14),
    ]:
        assert _next_distinct_number(number, False) == below, number
        assert _next_distinct_number(number, True) == above, number
        # the next number must be the closest one that is told apart
        for upwards, neighbor in ((False, below), (True, above)):
            halfway = (number + neighbor) / 2
            assert round_float(halfway + (neighbor - number) * 0.4) == neighbor
            assert round_float(number + (neighbor - number) * 0.4) == number
    assert _next_distinct_number(float("inf"), True) == float("inf")
    assert _next_distinct_number(float("-inf"), False) == float("-inf")
    # from 15 digits upwards the next number is the next integer, which a float can not always hold
    for number, below, above in [
        (10**14, 10**14 - 1, 10**14 + 1),
        (1e14, 10**14 - 1, 10**14 + 1),
        (-1e15, -(10**15) - 1, -(10**15) + 1),
        (1e15 + 0.25, 10**15 - 1, 10**15 + 1),
        (2.0**60, 2**60 - 1, 2**60 + 1),
        (10**400, 10**400 - 1, 10**400 + 1),
    ]:
        assert _next_distinct_number(number, False) == below and type(_next_distinct_number(number, False)) is int
        assert _next_distinct_number(number, True) == above and type(_next_distinct_number(number, True)) is int


def solutions_of(restriction: str, domains: dict) -> list:
    """The solutions as sorted tuples in the order of the domains."""
    problem = Problem()
    for variable, values in domains.items():
        problem.addVariable(variable, values)
    problem.addConstraint(restriction)
    return sorted(tuple(solution[v] for v in domains) for solution in problem.getSolutions())


def test_variables_named_as_the_builtins_used_for_rounding():
    """The rounding in a function restriction does not depend on names that a variable can have."""
    assert solutions_of("round * 3 == y * 1", {"round": [0.1, 0.2], "y": [0.3, 0.4]}) == [(0.1, 0.3)]
    assert solutions_of("float * 1 == y * 1", {"float": [100.5, 1.5], "y": [100.5]}) == [(100.5, 100.5)]
    assert solutions_of("isinstance * 3 == y * 1", {"isinstance": [0.1, 0.2], "y": [0.3]}) == [(0.1, 0.3)]
    domains = {"round": [0.1], "float": [0.2], "isinstance": [0.3, 0.4], "_round": [1], "_float": [1], "__float": [1]}
    assert solutions_of("round + float * _round * _float * __float == isinstance * 1", domains) == [
        (0.1, 0.2, 0.3, 1, 1, 1)
    ]
    # a variable that is not in the restriction can have the name used for a builtin as well
    assert solutions_of("x * 3 == y * 1", {"x": [0.1, 0.2], "y": [0.3], "_round": [5]}) == [(0.1, 0.3, 5)]
    # the builtins can still be used in the restriction itself
    assert solutions_of("round(x * 3, 1) == float(y) and isinstance(x, float)", {"x": [0.1, 2], "y": [0.3, 6]}) == [
        (0.1, 0.3)
    ]
    # the function takes only the parameters by position, the builtins are keyword-only
    source = parse_restrictions(["2 * x == y"], {"x": [0.1], "y": [0.2]})[0][0]
    assert source.startswith("def r(x, y, *, _isinstance=isinstance, _float=float, _round=round): return ")
    source = parse_restrictions(["0.1 + 0.2 == 0.3 or 1 / 3 == 2"], {"x": [0.1]})[0][0]
    assert source.startswith("def r(*_, _isinstance=isinstance, _float=float, _round=round): return ")
    # no builtins are needed when only numbers in the restriction are rounded
    source = parse_restrictions(["2 * x == 0.6000000000000001"], {"x": [1, 2]})[0][0]
    assert source.startswith("def r(x): return 2 * x == 0.6 ")


@pytest.mark.parametrize("process_mode", [False, True])
def test_variables_named_as_builtins_with_parallel_solver(process_mode):
    from constraint import ParallelSolver

    problem = Problem(ParallelSolver(process_mode=process_mode))
    problem.addVariable("round", [0.1, 0.2])
    problem.addVariable("float", [0.3, 0.4])
    problem.addConstraint("round * 3 == float * 1")
    assert problem.getSolutions() == [{"round": 0.1, "float": 0.3}]


def test_equality_of_floats_does_not_depend_on_other_variables():
    """`a != b` and `a == b == c` round floats, whether or not they involve all variables of the problem."""
    domains = {"a": [0.1 + 0.2, 1.0], "b": [0.3, 1.0]}
    assert solutions_of("a != b", domains) == [(0.1 + 0.2, 1.0), (1.0, 0.3)]
    assert solutions_of("a != b", {**domains, "c": [5]}) == [(0.1 + 0.2, 1.0, 5), (1.0, 0.3, 5)]
    assert solutions_of("a == b", domains) == [(0.1 + 0.2, 0.3), (1.0, 1.0)]
    assert solutions_of("a == b", {**domains, "c": [5]}) == [(0.1 + 0.2, 0.3, 5), (1.0, 1.0, 5)]
    domains = {"a": [0.1 + 0.2], "b": [0.3], "c": [0.3, 0.4]}
    assert solutions_of("a == b == c", domains) == [(0.1 + 0.2, 0.3, 0.3)]
    assert solutions_of("a == b == c", {**domains, "z": [1]}) == [(0.1 + 0.2, 0.3, 0.3, 1)]
    assert isinstance(parse_restrictions(["a != b"], {"a": [0.5, 1], "b": [1, 2]})[0][0], str)
    assert isinstance(parse_restrictions(["a == b == c"], domains)[0][0], str)

    # without floats these are still mapped to the built-in constraints, which compare the values as they are
    from constraint import AllDifferentConstraint, AllEqualConstraint

    integers = {"a": [1, 2], "b": [1, 2], "c": [2, 3]}
    assert isinstance(parse_restrictions(["a == b == c"], integers)[0][0], AllEqualConstraint)
    assert isinstance(parse_restrictions(["a != b"], {"a": [1, 2], "b": ["x", 2]})[0][0], AllDifferentConstraint)
    assert solutions_of("a == b == c", integers) == [(2, 2, 2)]


def test_floats_are_rounded_in_membership_tests():
    """`in` and `not in` with a list, tuple or set that is written out compare floats as `==` does."""
    domains = {"x": [0.1 + 0.2, 0.5, 2]}
    assert solutions_of("x == 0.3", domains) == [(0.1 + 0.2,)]
    assert solutions_of("x in [0.3]", domains) == [(0.1 + 0.2,)]
    assert solutions_of("x in (0.3, 2)", domains) == [(0.1 + 0.2,), (2,)]
    assert solutions_of("x in {0.3, 0.7}", domains) == [(0.1 + 0.2,)]
    assert solutions_of("x not in [0.3]", domains) == [(0.5,), (2,)]
    assert solutions_of("x not in {0.3, 2}", domains) == [(0.5,)]
    assert solutions_of("3 * x in [1.5, 0.9]", {"x": [0.1, 0.3, 0.5]}) == [(0.3,), (0.5,)]
    # the elements can be variables and expressions
    domains = {"x": [0.1 + 0.2, 0.5], "y": [0.3, 0.1]}
    assert solutions_of("x in [y, 5 * y]", domains) == [(0.1 + 0.2, 0.3), (0.5, 0.1)]
    assert solutions_of("x not in (y, 5 * y)", domains) == [(0.1 + 0.2, 0.1), (0.5, 0.3)]
    assert solutions_of("0.1 < x in [y] != 7", domains) == [(0.1 + 0.2, 0.3)]
    # the parts of a chained comparison are rounded independently of each other
    assert solutions_of("0.1 < (2 * x == 2 * y) + x in [y + 1, 7] != [7]", domains) == [(0.1 + 0.2, 0.3)]
    assert solutions_of("0.2 < (3 * x == 3 * y) + x < 1.2 > y", domains) == [(0.1 + 0.2, 0.1), (0.5, 0.1), (0.5, 0.3)]
    # values that are not numbers and collections that are not written out are compared as they are
    assert solutions_of("s in ['a', 'c'] or s in [0.3]", {"s": ["a", "b"]}) == [("a",)]
    assert solutions_of("s in ['a', 0.3] and x == 1", {"s": ["a", "b"], "x": [1.0]}) == [("a", 1.0)]
    assert solutions_of("s in [0.3, 'a']", {"s": [0.1 + 0.2, 0.31]}) == [(0.1 + 0.2,)]
    assert solutions_of("x in range(1, 3)", {"x": [1, 2.0, 3]}) == [(1,), (2.0,)]
    assert solutions_of("x in [*y]", {"x": [0.1 + 0.2, 0.5], "y": [(0.3, 0.5)]}) == [(0.5, (0.3, 0.5))]
    assert solutions_of("x in y", {"x": [0.1 + 0.2, 0.5], "y": [(0.3, 0.5)]}) == [(0.5, (0.3, 0.5))]
    # nothing changes when no floats can be involved
    source = parse_restrictions(["x in (1, 2) or s in ['a']"], {"x": [1, 2], "s": ["a", "b"]})[0][0]
    assert source == "def r(x, s): return x in (1, 2) or s in ['a'] \n"


def test_empty_restriction_and_yield_are_rejected():
    """A string without an expression, or one that would turn the function into a generator, is not a constraint."""
    for restriction in ["", "   ", "\n\t"]:
        with pytest.raises(ValueError, match="empty"):
            parse_restrictions([restriction], {"x": [1, 2]})
        with pytest.raises(ValueError, match="empty"):
            solutions_of(restriction, {"x": [1, 2]})
    for restriction in ["(yield x)", "x > 1 and (yield)", "[(yield x)] == [1]", "(yield from [x])"]:
        with pytest.raises(ValueError, match="yield"):
            parse_restrictions([restriction], {"x": [1, 2]})
        with pytest.raises(ValueError, match="yield"):
            solutions_of(restriction, {"x": [1, 2]})
    # a lambda that yields is a generator of its own, and does not affect the restriction
    assert solutions_of("list((lambda: (yield x))()) == [2]", {"x": [1, 2]}) == [(2,)]


def test_unused_helpers_are_deprecated():
    with pytest.warns(DeprecationWarning):
        assert is_or_evals_to_number("1 + 1") == 2
    with pytest.warns(DeprecationWarning):
        assert extract_operators("a + b") == ["+"]


def test_public_names():
    """The top-level module only exposes the public classes and functions."""
    import constraint

    public = {name for name in dir(constraint) if not name.startswith("_")}
    submodules = {"constraints", "domain", "parser", "problem", "solvers"}
    assert public - submodules == {
        *constraint.constraints.__all__,
        *constraint.domain.__all__,
        *constraint.parser.__all__,
        *constraint.problem.__all__,
        *constraint.solvers.__all__,
    }
    for name in ("Problem", "Domain", "Variable", "Unassigned", "FunctionConstraint", "OptimizedBacktrackingSolver",
                 "ParallelSolver", "parse_restrictions", "compile_to_constraints", "check_if_compiled"):
        assert name in public
    for name in ("ast", "re", "warn", "Sequence", "round_float", "is_valid", "extract_operators"):
        assert name not in public


@pytest.mark.parametrize("process_mode", [None, False, True])
def test_names_available_in_string_constraints(process_mode):
    """Only the builtins and the math module can be used in string constraints, whichever solver is used."""
    from constraint import ParallelSolver

    def solve(restriction: str) -> list:
        problem = Problem() if process_mode is None else Problem(ParallelSolver(process_mode=process_mode))
        problem.addVariable("x", [4, 9, 10])
        problem.addVariable("y", ["a", "1"])
        problem.addConstraint(restriction)
        return sorted((solution["x"], solution["y"]) for solution in problem.getSolutions())

    assert solve("math.sqrt(x) == 3") == [(9, "1"), (9, "a")]
    assert solve("math.sqrt(x) > 2.5 and y == 'a'") == [(9, "a"), (10, "a")]
    assert solve("abs(x - 9) <= 1 and len(y) == 1 and y.isdigit()") == [(9, "1"), (10, "1")]
    for unavailable in ("re.match('a', y) is not None", "ast is not None and x > 0", "Problem is not None and x > 0"):
        with pytest.raises(NameError):
            solve(unavailable)
