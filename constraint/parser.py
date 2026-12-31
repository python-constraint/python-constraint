"""Module containing the code for parsing string constraints."""

import ast
import copy
import math
import re
from warnings import warn

from constraint.constraints import (
    AllDifferentConstraint,
    AllEqualConstraint,
    CompilableFunctionConstraint,
    Constraint,
    ExactProdConstraint,
    ExactSumConstraint,
    FunctionConstraint,
    MaxProdConstraint,
    MaxSumConstraint,
    MinProdConstraint,
    MinSumConstraint,
    VariableExactProdConstraint,
    VariableExactSumConstraint,
    VariableMaxProdConstraint,
    # TODO implement parsing for these constraints:
    # InSetConstraint,
    # NotInSetConstraint,
    # SomeInSetConstraint,
    # SomeNotInSetConstraint,
    VariableMaxSumConstraint,
    VariableMinProdConstraint,
    VariableMinSumConstraint,
    compile_function_source,
    round_float,
    round_number,
)


__all__ = [
    "parse_restrictions",
    "compile_to_constraints",
]

_DEPRECATION_MESSAGE = "{} is no longer used by the parser and will be removed in a future version"
# comparison operators that can be mapped to the built-in numeric constraints
_NUMERIC_COMPARATORS = (ast.Eq, ast.LtE, ast.GtE, ast.Lt, ast.Gt)


def parse_restrictions(restrictions: list[str], tune_params: dict) -> list[tuple[Constraint | str, list[str]]]:
    """Parses restrictions (constraints in string format) from a list of strings into compilable functions and constraints. Returns a list of tuples of (strings or constraints) and parameters."""  # noqa: E501
    # remove functionally duplicate restrictions (preserves order and whitespace)
    if all(isinstance(r, str) for r in restrictions):
        # clean the restriction strings to functional equivalence
        restrictions_cleaned = [r.replace(" ", "") for r in restrictions]
        restrictions_cleaned_unique = list(dict.fromkeys(restrictions_cleaned))  # dict preserves order
        # get the indices of the unique restrictions, use these to build a new list of restrictions
        restrictions_unique_indices = [restrictions_cleaned.index(r) for r in restrictions_cleaned_unique]
        restrictions = [restrictions[i] for i in restrictions_unique_indices]

    parsed_restrictions = list()
    for restriction in restrictions:
        if restriction.strip() == "":
            raise ValueError("A constraint can not be an empty string")
        expression = parse_expression(restriction)
        if expression is None:
            # not a valid Python expression on its own, the error will be raised when this is compiled to a function
            params_used = list(dict.fromkeys(
                name for name in re.findall(r"[a-zA-Z_][a-zA-Z_0-9]*", restriction) if name in tune_params
            ))
            parsed_restrictions.append((_to_function_source(restriction.strip(), params_used), params_used))
            continue
        if _contains_yield(expression):
            raise ValueError(f"A constraint can not contain 'yield': {restriction.strip()}")
        # split chained comparisons into multiple restrictions where possible, e.g. 3 <= x * y < 9
        parts = _split_chained_comparison(expression)
        for part in parts:
            # the original text is kept when the restriction is not split
            source = restriction.strip() if len(parts) == 1 else ast.unparse(part)
            params_used = _params_used(part, tune_params)
            # check if we can turn this into a built-in numeric comparison constraint
            finalized_constraint = _to_numeric_constraint(part, params_used, tune_params)
            if finalized_constraint is None:
                # check if we can turn this into a built-in equality comparison constraint
                finalized_constraint = _to_equality_constraint(part, params_used, tune_params)
            if finalized_constraint is None:
                # we must turn it into a general function that only takes its relevant parameters
                # floats are compared at the same precision as the built-in constraints do
                source, builtins_used = _round_compared_floats(part, source, tune_params)
                finalized_constraint = _to_function_source(source, params_used, builtins_used)
            parsed_restrictions.append((finalized_constraint, params_used))

    return parsed_restrictions


def _to_function_source(source: str, params: list[str], builtins_used: dict[str, str] | None = None) -> str:
    """Wraps the restriction in the source of a function that takes the parameters involved.

    The builtins that the source uses under another name (see `_round_compared_floats`) are bound to those names as
    keyword-only arguments, where a parameter with the name of a builtin can not get in the way.
    """
    # without parameters, the function is called with the values of all variables
    arguments = ", ".join(params) if params else "*_"
    if builtins_used:
        bound = ", ".join(f"{name}={builtin}" for name, builtin in builtins_used.items())
        arguments += f", {bound}" if not params else f", *, {bound}"
    return f"def r({arguments}): return {source} \n"


def _contains_yield(expression: ast.expr) -> bool:
    """Checks whether the expression yields, which would make the function it is wrapped in a generator."""
    if isinstance(expression, (ast.Yield, ast.YieldFrom)):
        return True
    if isinstance(expression, ast.Lambda):
        # a lambda that yields is a generator of its own
        return False
    return any(_contains_yield(node) for node in ast.iter_child_nodes(expression))


def _may_be_float(expression: ast.expr, tune_params: dict) -> bool:
    """Checks whether the value of the expression can be a float, erring on the side of True."""
    if isinstance(expression, ast.Constant):
        return isinstance(expression.value, float)
    if isinstance(expression, ast.Name) and expression.id in tune_params:
        return any(isinstance(value, float) for value in tune_params[expression.id])
    if isinstance(expression, ast.UnaryOp) and isinstance(expression.op, (ast.UAdd, ast.USub)):
        return _may_be_float(expression.operand, tune_params)
    float_preserving = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)
    if isinstance(expression, ast.BinOp) and isinstance(expression.op, float_preserving):
        return _may_be_float(expression.left, tune_params) or _may_be_float(expression.right, tune_params)
    if isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name) and not expression.keywords:
        # the names in a restriction are the parameters and the builtins, a parameter can not be called
        if expression.func.id in ("int", "len", "bool"):
            return False
        arguments = expression.args
        # min and max with a single argument take an iterable
        if (expression.func.id == "abs" and len(arguments) == 1) or (
            expression.func.id in ("min", "max") and len(arguments) > 1
        ):
            if any(isinstance(argument, ast.Starred) for argument in arguments):
                return True
            return any(_may_be_float(argument, tune_params) for argument in arguments)
    return True


# comparison operators for which floats are rounded before they are compared
_ROUNDED_COMPARATORS = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
# the rounding of constraints.round_float written out for the source of a restriction, to avoid a function call
_ROUNDING_TEMPLATE = (
    "{value} if not {isinstance}(({value} := 0), {float}) else "
    "{round}({value}, 12) if -100.0 < {value} < 100.0 else "
    "{float}(f'{{{value}:.14g}}') if -1e14 < {value} < 1e14 else "
    "{float}({round}({value})) if -4503599627370496.0 < {value} < 4503599627370496.0 else {value}"
)


def _is_written_out_collection(expression: ast.expr) -> bool:
    """Checks whether the expression is a list, tuple or set of which the elements are written out."""
    return isinstance(expression, (ast.List, ast.Tuple, ast.Set)) and not any(
        isinstance(element, ast.Starred) for element in expression.elts
    )


def _round_compared_floats(expression: ast.expr, source: str, tune_params: dict) -> tuple[str, dict[str, str]]:
    """Returns the source of the restriction in which floats are rounded before they are compared.

    This is what the built-in sum and product constraints do, so that a restriction gives the same result whether or
    not it can be mapped to one of those. Next to the comparison operators, this applies to `in` and `not in` with a
    list, tuple or set that is written out, as in `x in [0.1, 0.3]`. The source is returned as it is if no floats can
    be involved in a comparison. Also returns the builtins that the rounding uses, by the name used for each of them.
    """
    # the parts of a chained comparison share their operands, so the rounding is written into a copy
    expression = copy.deepcopy(expression)
    used_names = {node.id for node in ast.walk(expression) if isinstance(node, ast.Name)}.union(tune_params)

    def unused_name(name: str) -> str:
        while name in used_names:
            name = "_" + name
        used_names.add(name)
        return name

    # the builtins are used under a name that no parameter has, as parameters can be named e.g. `round` or `float`
    builtins_used = {unused_name(f"_{builtin}"): builtin for builtin in ("isinstance", "float", "round")}
    template_names = {builtin: name for name, builtin in builtins_used.items()}
    replacements = []
    comparisons = []

    def round_operand(operands: list, index: int):
        operand = operands[index]
        if not _may_be_float(operand, tune_params):
            return
        if isinstance(operand, ast.Constant):
            # a number in the restriction can be rounded right away
            replacements.append((operands, index, ast.Constant(value=round_float(operand.value)), False))
            return
        name = unused_name(f"_{len(replacements)}")
        rounded = ast.parse(_ROUNDING_TEMPLATE.format(value=name, **template_names), mode="eval").body
        rounded.test.operand.args[0].value = operand
        replacements.append((operands, index, rounded, True))

    for comparison in [node for node in ast.walk(expression) if isinstance(node, ast.Compare)]:
        operands = [comparison.left, *comparison.comparators]
        # for each operator whether its operands are rounded, and whether it is a membership test
        membership = [
            isinstance(op, (ast.In, ast.NotIn)) and _is_written_out_collection(right)
            for op, right in zip(comparison.ops, operands[1:])
        ]
        rounded_ops = [isinstance(op, _ROUNDED_COMPARATORS) or member for op, member in zip(comparison.ops, membership)]
        for index in range(len(operands)):
            if index > 0 and membership[index - 1]:
                # the elements are compared to the operand on the left, so these are rounded instead of the collection
                elements = operands[index].elts
                for position in range(len(elements)):
                    round_operand(elements, position)
            elif any(rounded_ops[max(index - 1, 0) : index + 1]):
                round_operand(operands, index)
        comparisons.append((comparison, operands))

    if len(replacements) == 0:
        return source, {}
    for operands, index, rounded, _ in replacements:
        operands[index] = rounded
    for comparison, operands in comparisons:
        comparison.left, comparison.comparators = operands[0], operands[1:]
    rounded_source = ast.unparse(ast.fix_missing_locations(expression))
    if not any(uses_builtins for *_, uses_builtins in replacements):
        builtins_used = {}
    try:
        compile(rounded_source, "<string>", "eval")
    except SyntaxError:
        # the rounding can not be expressed everywhere, e.g. in the iterable of a comprehension
        return source, {}
    # keep the restriction as it was written in the source for reference
    return (rounded_source if "\n" in source else f"{rounded_source}  # {source}"), builtins_used


def _params_used(expression: ast.expr, tune_params: dict) -> list[str]:
    """Returns the parameters used in the expression, in order of first appearance."""
    names = sorted(
        (node for node in ast.walk(expression) if isinstance(node, ast.Name) and node.id in tune_params),
        key=lambda node: (node.lineno, node.col_offset),
    )
    return list(dict.fromkeys(node.id for node in names))


def _split_chained_comparison(expression: ast.expr) -> list[ast.expr]:
    """Splits a chained comparison into the pairs Python evaluates (e.g. 3 <= x * y < 9 -> [3 <= x * y, x * y < 9])."""
    if not isinstance(expression, ast.Compare) or len(expression.ops) <= 1:
        return [expression]
    # chains of only '==' are kept whole, as these can be mapped to a single constraint
    if all(isinstance(op, ast.Eq) for op in expression.ops):
        return [expression]
    operands = [expression.left, *expression.comparators]
    return [
        ast.copy_location(ast.Compare(left=left, ops=[op], comparators=[right]), expression)
        for left, op, right in zip(operands, expression.ops, operands[1:])
    ]


def _constant_value(expression: ast.expr) -> int | float | None:
    """Returns the number the expression evaluates to if it consists only of numbers and arithmetic."""
    if isinstance(expression, ast.Constant):
        return expression.value if type(expression.value) in (int, float) else None
    if isinstance(expression, ast.UnaryOp) and isinstance(expression.op, (ast.UAdd, ast.USub)):
        value = _constant_value(expression.operand)
        if value is None:
            return None
        return -value if isinstance(expression.op, ast.USub) else value
    if isinstance(expression, ast.BinOp):
        left = _constant_value(expression.left)
        right = _constant_value(expression.right)
        if left is None or right is None:
            return None
        try:
            if isinstance(expression.op, ast.Add):
                value = left + right
            elif isinstance(expression.op, ast.Sub):
                value = left - right
            elif isinstance(expression.op, ast.Mult):
                value = left * right
            elif isinstance(expression.op, ast.Div):
                value = left / right
            elif isinstance(expression.op, ast.FloorDiv):
                value = left // right
            elif isinstance(expression.op, ast.Mod):
                value = left % right
            elif isinstance(expression.op, ast.Pow) and abs(right) <= 1024:
                value = left**right
            else:
                return None
        except (ArithmeticError, ValueError):
            return None
        return value if type(value) in (int, float) else None
    return None


def _collect_sum_terms(
    expression: ast.expr, positive: bool, tune_params: dict, added: list[str], subtracted: list[str], numbers: list
) -> bool:
    """Collects the terms of a sum or difference of parameters and numbers, returns False if it is anything else.

    Parameters are collected in `added` or `subtracted` and numbers are collected with their sign in `numbers`.
    """
    number = _constant_value(expression)
    if number is not None:
        numbers.append(number if positive else -number)
        return True
    if isinstance(expression, ast.Name) and expression.id in tune_params:
        (added if positive else subtracted).append(expression.id)
        return True
    if isinstance(expression, ast.BinOp) and isinstance(expression.op, (ast.Add, ast.Sub)):
        right_positive = positive if isinstance(expression.op, ast.Add) else not positive
        return (
            _collect_sum_terms(expression.left, positive, tune_params, added, subtracted, numbers)
            and _collect_sum_terms(expression.right, right_positive, tune_params, added, subtracted, numbers)
        )
    return False


def _product_parameters(expression: ast.expr, tune_params: dict) -> list[str] | None:
    """Returns the parameters if the expression is a product of only non-recurring parameters, otherwise None."""
    if isinstance(expression, ast.Name) and expression.id in tune_params:
        return [expression.id]
    if isinstance(expression, ast.BinOp) and isinstance(expression.op, ast.Mult):
        left = _product_parameters(expression.left, tune_params)
        right = _product_parameters(expression.right, tune_params)
        if left is not None and right is not None and not set(left).intersection(right):
            return left + right
    return None


def _to_numeric_constraint(expression: ast.expr, params: list[str], tune_params: dict) -> MinSumConstraint | VariableMinSumConstraint | ExactSumConstraint | VariableExactSumConstraint | MaxSumConstraint | VariableMaxSumConstraint | MinProdConstraint | VariableMinProdConstraint | ExactProdConstraint | VariableExactProdConstraint | MaxProdConstraint | VariableMaxProdConstraint | None:  # noqa: E501
    """Converts a restriction to a built-in numeric constraint if possible."""
    # first check if all parameters have only numbers as values
    if len(params) == 0 or not all(all(isinstance(v, (int, float)) for v in tune_params[p]) for p in params):
        return None
    # check if there is exactly one supported comparator
    if not isinstance(expression, ast.Compare) or len(expression.ops) != 1:
        return None
    comparator = type(expression.ops[0])
    if comparator not in _NUMERIC_COMPARATORS:
        return None
    left, right = expression.left, expression.comparators[0]

    # check if this is a product of parameters compared to a number or to another parameter
    for product_side, other_side, product_on_left in ((left, right, True), (right, left, False)):
        product = _product_parameters(product_side, tune_params)
        if product is None or len(product) < 2:
            continue
        number = _constant_value(other_side)
        if number is not None:
            return _to_fixed_constraint(product, comparator, number, product_on_left, True, tune_params)
        if isinstance(other_side, ast.Name) and other_side.id in tune_params:
            return _to_variable_constraint(other_side.id, product, comparator, product_on_left, True)
        return None

    # otherwise both sides must be sums or differences of parameters and numbers
    # the terms are collected as if moved to the left, so that the restriction is `added - subtracted + numbers <=> 0`
    added, subtracted, numbers = [], [], []
    if not _collect_sum_terms(left, True, tune_params, added, subtracted, numbers):
        return None
    if not _collect_sum_terms(right, False, tune_params, added, subtracted, numbers):
        return None

    if len(numbers) == 0:
        # without numbers, one of the parameters must be the target of a sum of non-recurring others, e.g. "B+C <= A"
        if len(added) == 1 and len(set(subtracted)) == len(subtracted) > 0:
            # e.g. "A <= B+C" or "A-B <= C"
            return _to_variable_constraint(added[0], subtracted, comparator, False, False)
        if len(subtracted) == 1 and len(set(added)) == len(added) > 0:
            # e.g. "B+C <= A" or "B <= A-C"
            return _to_variable_constraint(subtracted[0], added, comparator, True, False)
        return None

    # with numbers, the parameters must all be on the same side and non-recurring, e.g. "A+B <= 3" or "3-A >= B"
    variables = added if len(subtracted) == 0 else subtracted
    if len(added) > 0 and len(subtracted) > 0 or len(set(variables)) != len(variables):
        return None
    # move the numbers to the other side than the parameters
    number = -sum(numbers) if len(subtracted) == 0 else sum(numbers)
    return _to_fixed_constraint(variables, comparator, number, len(subtracted) == 0, False, tune_params)


def _next_distinct_number(number: int | float, upwards: bool) -> int | float:
    """Returns the closest number above or below the given number that is told apart from it when comparing.

    Floats are rounded to 14 significant digits and at most 12 decimals before they are compared (see `round_float`),
    so this is the next number at that precision. It is used to map '>' to '>=' and '<' to '<='.
    """
    number = round_number(number)
    magnitude = abs(number)
    if magnitude >= 1e14:
        # numbers of 15 digits and more are compared as whole numbers, infinity has no next number
        return number if magnitude == math.inf else int(number) + (1 if upwards else -1)
    try:
        step = 1e-12 if magnitude < 100 else 10.0 ** (math.floor(math.log10(magnitude)) - 13)
    except (OverflowError, ValueError):
        return number
    # the numbers are ten times as close to each other on the side of a power of ten that is towards zero
    for distance in (step / 10, step):
        candidate = round_float(number + distance if upwards else number - distance)
        if candidate != number:
            return candidate
    return number


def _to_fixed_constraint(
    variables: list[str], comparator: type, number: int | float, variables_on_left: bool, is_product: bool,
    tune_params: dict,
) -> MinSumConstraint | ExactSumConstraint | MaxSumConstraint | MinProdConstraint | ExactProdConstraint | MaxProdConstraint | None:  # noqa: E501
    """Converts a comparison between a sum or product of parameters and a number to a built-in constraint."""
    if comparator in (ast.Lt, ast.Gt):
        # we can map '>' to '>=' and '<' to '<=' by moving the number to the next one that is told apart from it
        # (x < 2) == (x <= 2-offset), (2 < x) == (2+offset <= x), (x > 2) == (x >= 2+offset), (2 > x) == (2-offset >= x)
        upwards = (comparator is ast.Gt) == variables_on_left
        exclusive_bound = number
        number = _next_distinct_number(exclusive_bound, upwards)
        if all(type(v) is int for v in (exclusive_bound, *(v for p in variables for v in tune_params[p]))):
            # integers are compared exactly, so for large numbers the next integer is the inclusive bound
            if abs(number - exclusive_bound) >= 1:
                number = exclusive_bound + 1 if upwards else exclusive_bound - 1
        elif number == round_number(exclusive_bound):
            # there is no next number, which would make the comparison inclusive
            return None

    # if there are restrictions with a single variable, it will be used to prune the domain at the start
    if comparator is ast.Eq:
        return ExactProdConstraint(number) if is_product else ExactSumConstraint(number)
    # 'x <= 2' and '2 >= x' are a maximum, 'x >= 2' and '2 <= x' are a minimum
    if (comparator in (ast.LtE, ast.Lt)) == variables_on_left:
        return MaxProdConstraint(number) if is_product else MaxSumConstraint(number)
    return MinProdConstraint(number) if is_product else MinSumConstraint(number)


def _to_variable_constraint(
    target: str, variables: list[str], comparator: type, variables_on_left: bool, is_product: bool
) -> VariableMinSumConstraint | VariableExactSumConstraint | VariableMaxSumConstraint | VariableMinProdConstraint | VariableExactProdConstraint | VariableMaxProdConstraint | None:  # noqa: E501
    """Converts a comparison between a sum or product of parameters and another parameter to a built-in constraint."""
    if comparator is ast.Eq:
        constraint = VariableExactProdConstraint if is_product else VariableExactSumConstraint
    elif comparator not in (ast.LtE, ast.GtE):
        # strict comparisons are not supported
        return None
    elif (comparator is ast.LtE) == variables_on_left:
        # "B+C <= A" and "A >= B+C" are a maximum
        constraint = VariableMaxProdConstraint if is_product else VariableMaxSumConstraint
    else:
        # "B+C >= A" and "A <= B+C" are a minimum
        constraint = VariableMinProdConstraint if is_product else VariableMinSumConstraint
    return constraint(target, variables)


def _to_equality_constraint(
    expression: ast.expr, params: list[str], tune_params: dict
) -> AllEqualConstraint | AllDifferentConstraint | None:
    """Converts a restriction to either an equality or inequality constraint on all the parameters if possible."""
    # check if all parameters are involved
    if len(params) != len(tune_params) or not isinstance(expression, ast.Compare):
        return None
    # check if there are only pure, non-recurring parameters (no operations or constants) in the restriction
    operands = [expression.left, *expression.comparators]
    if len(operands) != len(params) or not all(isinstance(o, ast.Name) and o.id in tune_params for o in operands):
        return None
    # these constraints compare the values as they are, while floats are rounded before they are compared in a string
    if any(isinstance(value, float) for param in params for value in tune_params[param]):
        return None
    if all(isinstance(op, ast.Eq) for op in expression.ops):
        return AllEqualConstraint()
    # 'x != y != z' does not compare x to z, so only a single '!=' means that all are different
    if len(expression.ops) == 1 and isinstance(expression.ops[0], ast.NotEq):
        return AllDifferentConstraint()
    return None


def compile_to_constraints(
    constraints: list[str], domains: dict, picklable=False
) -> list[tuple[Constraint, list[str], str | None]]:  # noqa: E501
    """Parses constraints in string format (referred to as restrictions) from a list of strings into a list of Constraints, parameters used, and source if applicable.

    Args:
        constraints (list[str]): list of constraints in string format to compile.
        domains (dict): the domains to use.
        picklable (bool, optional): whether to keep constraints such that they can be pickled for parallel solvers. Defaults to False.

    Returns:
        list of tuples with restrictions, parameters used (list[str]), and source (str) if applicable. Returned restrictions are strings, functions, or Constraints depending on the options provided.
    """  # noqa: E501
    parsed_restrictions = parse_restrictions(constraints, domains)
    compiled_constraints: list[tuple[Constraint, list[str], str | None]] = list()
    for restriction, params_used in parsed_restrictions:
        if isinstance(restriction, str):
            # if it's a string, wrap it in a (compilable or compiled) function constraint
            if picklable:
                constraint = CompilableFunctionConstraint(restriction)
            else:
                constraint = FunctionConstraint(compile_function_source(restriction))
            compiled_constraints.append((constraint, params_used, restriction))
        elif isinstance(restriction, Constraint):
            # otherwise it already is a Constraint, pass it directly
            compiled_constraints.append((restriction, params_used, None))
        else:
            raise ValueError(f"Restriction {restriction} is neither a string or Constraint {type(restriction)}")

    # return the restrictions and used parameters
    return compiled_constraints


# Utility functions


def parse_expression(s: str) -> ast.expr | None:
    """Parse the string as a Python expression, returns None if it is not valid Python on its own."""
    try:
        return ast.parse(s.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def is_or_evals_to_number(s: str) -> int | float | None:
    """Check if the string is a number or can be evaluated to a number.

    Deprecated: this function is no longer used by the parser and will be removed in a future version.
    """
    warn(_DEPRECATION_MESSAGE.format("is_or_evals_to_number"), DeprecationWarning, stacklevel=2)
    try:
        # check if it's a number or solvable to a number (e.g. '32*2')
        number = eval(s)
        assert isinstance(number, (int, float))
        return number
    except Exception:
        # it's not a solvable subexpression, return None
        return None


def extract_operators(expr: str) -> list[str]:
    """Extracts all operators from an expression string.

    Deprecated: this function is no longer used by the parser and will be removed in a future version.
    """
    warn(_DEPRECATION_MESSAGE.format("extract_operators"), DeprecationWarning, stacklevel=2)
    # Regex for all supported binary operators:
    # supported_operators = ["**", "*", "+", "-", "/"]

    # remove any whitespace from the expression
    expr = expr.strip().replace(" ", "")

    # Match ** first to avoid matching * twice
    pattern = r"""
        (?<!\*)\*\*      |   # match ** but not ***
        (?<=[\w)\d])\-   |   # binary -: preceded by var/number/closing )
        [+\*/]               # match +, *, /
    """
    matches = re.findall(pattern, expr, re.VERBOSE)
    return [m.strip() for m in matches]
