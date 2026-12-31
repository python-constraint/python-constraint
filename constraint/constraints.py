"""Module containing the code for constraint definitions."""

import math
from collections.abc import Callable, Sequence

from constraint.domain import Unassigned

__all__ = [
    "Constraint",
    "FunctionConstraint",
    "CompilableFunctionConstraint",
    "AllDifferentConstraint",
    "AllEqualConstraint",
    "ExactSumConstraint",
    "VariableExactSumConstraint",
    "MinSumConstraint",
    "VariableMinSumConstraint",
    "MaxSumConstraint",
    "VariableMaxSumConstraint",
    "ExactProdConstraint",
    "VariableExactProdConstraint",
    "MinProdConstraint",
    "VariableMinProdConstraint",
    "MaxProdConstraint",
    "VariableMaxProdConstraint",
    "InSetConstraint",
    "NotInSetConstraint",
    "SomeInSetConstraint",
    "SomeNotInSetConstraint",
]


class Constraint:
    """Abstract base class for constraints."""

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):
        """Perform the constraint checking.

        If the forwardcheck parameter is not false, besides telling if
        the constraint is currently broken or not, the constraint
        implementation may choose to hide values from the domains of
        unassigned variables to prevent them from being used, and thus
        prune the search space.

        Args:
            variables (sequence): :py:class:`Variables` affected by that constraint,
                in the same order provided by the user
            domains (dict): Dictionary mapping variables to their
                domains
            assignments (dict): Dictionary mapping assigned variables to
                their current assumed value
            forwardcheck: Boolean value stating whether forward checking
                should be performed or not

        Returns:
            bool: Boolean value stating if this constraint is currently
            broken or not
        """
        return True

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict):
        """Preprocess variable domains.

        This method is called before starting to look for solutions,
        and is used to prune domains with specific constraint logic
        when possible. For instance, any constraints with a single
        variable may be applied on all possible values and removed,
        since they may act on individual values even without further
        knowledge about other assignments.

        Args:
            variables (sequence): Variables affected by that constraint,
                in the same order provided by the user
            domains (dict): Dictionary mapping variables to their
                domains
            constraints (list): List of pairs of (constraint, variables)
            vconstraints (dict): Dictionary mapping variables to a list
                of constraints affecting the given variables.
        """
        if len(variables) == 1:
            variable = variables[0]
            domain = domains[variable]
            for value in domain[:]:
                if not self(variables, domains, {variable: value}):
                    domain.remove(value)
            constraints.remove((self, variables))
            vconstraints[variable].remove((self, variables))

    def forwardCheck(self, variables: Sequence, domains: dict, assignments: dict, _unassigned=Unassigned):
        """Helper method for generic forward checking.

        Currently, this method acts only when there's a single
        unassigned variable.

        Args:
            variables (sequence): Variables affected by that constraint,
                in the same order provided by the user
            domains (dict): Dictionary mapping variables to their
                domains
            assignments (dict): Dictionary mapping assigned variables to
                their current assumed value

        Returns:
            bool: Boolean value stating if this constraint is currently
            broken or not
        """
        unassignedvariable = _unassigned
        for variable in variables:
            if variable not in assignments:
                if unassignedvariable is _unassigned:
                    unassignedvariable = variable
                else:
                    break
        else:
            if unassignedvariable is not _unassigned:
                # Remove from the unassigned variable domain's all
                # values which break our variable's constraints.
                domain = domains[unassignedvariable]
                if domain:
                    for value in domain[:]:
                        assignments[unassignedvariable] = value
                        if not self(variables, domains, assignments):
                            domain.hideValue(value)
                    del assignments[unassignedvariable]
                if not domain:
                    return False
        return True


class FunctionConstraint(Constraint):
    """Constraint which wraps a function defining the constraint logic.

    Examples:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> def func(a, b):
        ...     return b > a
        >>> problem.addConstraint(func, ["a", "b"])
        >>> problem.getSolution()
        {'a': 1, 'b': 2}

        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> def func(a, b):
        ...     return b > a
        >>> problem.addConstraint(FunctionConstraint(func), ["a", "b"])
        >>> problem.getSolution()
        {'a': 1, 'b': 2}
        >>> problem = Problem()
        >>> problem.addVariables([1, 2], ["a", "b"])
        >>> def func(x, y):
        ...     return x != y
        >>> problem.addConstraint(FunctionConstraint(func), [1, 2])
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[(1, 'a'), (2, 'b')], [(1, 'b'), (2, 'a')]]
    """

    def __init__(self, func: Callable, assigned: bool = True):
        """Initialization method.

        Args:
            func (callable object): Function wrapped and queried for
                constraint logic
            assigned (bool): Whether the function may receive unassigned
                variables or not
        """
        self._func = func
        self._assigned = assigned

    def __call__(  # noqa: D102
        self,
        variables: Sequence,
        domains: dict,
        assignments: dict,
        forwardcheck=False,
        _unassigned=Unassigned,
    ):
        # # initial code: 0.94621 seconds, Cythonized: 0.92805 seconds
        # parms = [assignments.get(x, _unassigned) for x in variables]
        # missing = parms.count(_unassigned)

        # # list comprehension and sum: 0.13744 seconds, Cythonized: 0.10059 seconds
        # parms = [assignments.get(x, _unassigned) for x in variables]
        # missing = sum(x not in assignments for x in variables)

        # # sum check with fallback: , Cythonized: 0.10108 seconds
        # missing = sum(x not in assignments for x in variables)
        # parms = [assignments.get(x, _unassigned) for x in variables] if missing > 0 else [assignments[x] for x in var]

        # # tuple list comprehension with unzipping: 0.14521 seconds, Cythonized: 0.12054 seconds
        # lst = [(assignments[x], 0) if x in assignments else (_unassigned, 1) for x in variables]
        # parms, missing_iter = zip(*lst)
        # parms = list(parms)
        # missing = sum(missing_iter)

        # # single loop array: 0.11249 seconds, Cythonized: 0.09514 seconds
        # parms = [None] * len(variables)
        # missing = 0
        # for i, x in enumerate(variables):
        #     if x in assignments:
        #         parms[i] = assignments[x]
        #     else:
        #         parms[i] = _unassigned
        #         missing += 1

        # single loop list: 0.11462 seconds, Cythonized: 0.08686 seconds
        parms = list()
        missing = 0
        for x in variables:
            if x in assignments:
                parms.append(assignments[x])
            else:
                parms.append(_unassigned)
                missing += 1

        # if there are unassigned variables, do a forward check before executing the restriction function
        if missing > 0:
            return (self._assigned or self._func(*parms)) and (
                not forwardcheck or missing != 1 or self.forwardCheck(variables, domains, assignments)
            )
        return self._func(*parms)
    
class CompilableFunctionConstraint(Constraint):
    """Wrapper function for picklable string constraints that must be compiled into a FunctionConstraint later on."""

    def __init__(self, func: str, assigned: bool = True):     # noqa: D102, D107
        self._func = func
        self._assigned = assigned

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict):     # noqa: D102
        if len(variables) == 1:
            # constraints on a single variable are applied to its domain here, which requires compiling it first
            compiled = FunctionConstraint(compile_function_source(self._func), self._assigned)
            variable = variables[0]
            domain = domains[variable]
            for value in domain[:]:
                if not compiled(variables, domains, {variable: value}):
                    domain.remove(value)
            constraints.remove((self, variables))
            vconstraints[variable].remove((self, variables))

    def __call__(self, variables, domains, assignments, forwardcheck=False, _unassigned=Unassigned):   # noqa: D102
        raise NotImplementedError("CompilableFunctionConstraint can not be called directly")


class AllDifferentConstraint(Constraint):
    """Constraint enforcing that values of all given variables are different.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(AllDifferentConstraint())
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 2)], [('a', 2), ('b', 1)]]
    """

    def __call__(  # noqa: D102
        self,
        variables: Sequence,
        domains: dict,
        assignments: dict,
        forwardcheck=False,
        _unassigned=Unassigned,
    ):
        seen = {}
        for variable in variables:
            value = assignments.get(variable, _unassigned)
            if value is not _unassigned:
                if value in seen:
                    return False
                seen[value] = True
        if forwardcheck:
            for variable in variables:
                if variable not in assignments:
                    domain = domains[variable]
                    for value in seen:
                        if value in domain:
                            domain.hideValue(value)
                            if not domain:
                                return False
        return True


class AllEqualConstraint(Constraint):
    """Constraint enforcing that values of all given variables are equal.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(AllEqualConstraint())
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 1)], [('a', 2), ('b', 2)]]
    """

    def __call__(   # noqa: D102
        self,
        variables: Sequence,
        domains: dict,
        assignments: dict,
        forwardcheck=False,
        _unassigned=Unassigned,
    ):
        singlevalue = _unassigned
        for variable in variables:
            value = assignments.get(variable, _unassigned)
            if singlevalue is _unassigned:
                singlevalue = value
            elif value is not _unassigned and value != singlevalue:
                return False
        if forwardcheck and singlevalue is not _unassigned:
            for variable in variables:
                if variable not in assignments:
                    domain = domains[variable]
                    if singlevalue not in domain:
                        return False
                    for value in domain[:]:
                        if value != singlevalue:
                            domain.hideValue(value)
        return True


class ExactSumConstraint(Constraint):
    """Constraint enforcing that values of given variables sum exactly to a given amount.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(ExactSumConstraint(3))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 2)], [('a', 2), ('b', 1)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-1, 0, 1])
        >>> problem.addConstraint(ExactSumConstraint(0))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -1), ('b', 1)], [('a', 0), ('b', 0)], [('a', 1), ('b', -1)]]
    """

    def __init__(self, exactsum: int | float, multipliers: Sequence | None = None):
        """Initialization method.

        Args:
            exactsum (number): Value to be considered as the exact sum
            multipliers (sequence of numbers): If given, variable values
                will be multiplied by the given factors before being
                summed to be checked
        """
        self._exactsum = exactsum
        self._lower_bound = round_number(exactsum)
        self._upper_bound = round_number(exactsum)
        self._multipliers = multipliers
        self._var_max = {}
        self._var_min = {}
        self._var_is_negative = {}

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        if len(set(variables)) != len(variables):
            return _merge_repeated_variables(self, self._exactsum, variables, domains, constraints, vconstraints)
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        if any(not domains[variable] for variable in variables):
            return
        multipliers = self._multipliers if self._multipliers else [1] * len(variables)
        tolerance = rounding_tolerance(variables, domains, multipliers)
        self._lower_bound = lower_bound = widen_bound(round_number(self._exactsum), -tolerance)
        self._upper_bound = upper_bound = widen_bound(round_number(self._exactsum), tolerance)
        self._var_min = { variable: (max if multiplier < 0 else min)(domains[variable]) * multiplier for variable, multiplier in zip(variables, multipliers) }   # noqa: E501
        self._var_max = { variable: (min if multiplier < 0 else max)(domains[variable]) * multiplier for variable, multiplier in zip(variables, multipliers) }   # noqa: E501

        # preprocess the domains to remove values that cannot contribute to the exact sum
        min_without = _sums_without_each(variables, self._var_min)
        max_without = _sums_without_each(variables, self._var_max)
        for variable, multiplier in zip(variables, multipliers):
            domain = domains[variable]
            other_vars_min = min_without[variable]
            other_vars_max = max_without[variable]
            for value in domain[:]:
                if value * multiplier + other_vars_min > upper_bound:
                    domain.remove(value)
                if value * multiplier + other_vars_max < lower_bound:
                    domain.remove(value)

        # recalculate the min and max after pruning
        self._var_max = { variable: (min if multiplier < 0 else max)(domains[variable]) * multiplier if len(domains[variable]) > 0 else 0 for variable, multiplier in zip(variables, multipliers) }   # noqa: E501
        self._var_min = { variable: (max if multiplier < 0 else min)(domains[variable]) * multiplier if len(domains[variable]) > 0 else 0 for variable, multiplier in zip(variables, multipliers) }   # noqa: E501
        self._var_is_negative = { variable: self._var_min[variable] < 0 for variable in variables }
        
    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):    # noqa: D102
        multipliers = self._multipliers
        exactsum = self._exactsum
        if isinstance(exactsum, float):
            exactsum = round_float(exactsum)
        lower_bound = self._lower_bound
        upper_bound = self._upper_bound
        sum = 0
        min_sum_missing = 0
        max_sum_missing = 0
        missing = False
        missing_negative = False
        if multipliers:
            for variable, multiplier in zip(variables, multipliers):
                if variable in assignments:
                    sum += assignments[variable] * multiplier
                else:
                    min_sum_missing += self._var_min[variable]
                    max_sum_missing += self._var_max[variable]
                    missing = True
                    if self._var_is_negative[variable]:
                        missing_negative = True
            if not missing and isinstance(sum, float):
                sum = round_float(sum)
            if sum + min_sum_missing > upper_bound or sum + max_sum_missing < lower_bound:
                return False
            if forwardcheck and missing and not missing_negative:
                for variable, multiplier in zip(variables, multipliers):
                    if variable not in assignments:
                        domain = domains[variable]
                        for value in domain[:]:
                            if sum + value * multiplier > upper_bound:
                                domain.hideValue(value)
                        if not domain:
                            return False
        else:
            for variable in variables:
                if variable in assignments:
                    sum += assignments[variable]
                else:
                    min_sum_missing += self._var_min[variable]
                    max_sum_missing += self._var_max[variable]
                    missing = True
                    if self._var_is_negative[variable]:
                        missing_negative = True
            if not missing and isinstance(sum, float):
                sum = round_float(sum)
            if sum + min_sum_missing > upper_bound or sum + max_sum_missing < lower_bound:
                return False
            if forwardcheck and missing and not missing_negative:
                for variable in variables:
                    if variable not in assignments:
                        domain = domains[variable]
                        for value in domain[:]:
                            if sum + value > upper_bound:
                                domain.hideValue(value)
                        if not domain:
                            return False
        if missing:
            return True
        else:
            return sum == exactsum

class VariableExactSumConstraint(Constraint):
    """Constraint enforcing that the sum of variables equals the value of another variable.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b", "c"], [1, 2, 3])
        >>> problem.addConstraint(VariableExactSumConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 1), ('c', 2)], [('a', 1), ('b', 2), ('c', 3)], [('a', 2), ('b', 1), ('c', 3)]]
        >>> problem = Problem()
        >>> problem.addVariable('a', [-1,0,1])
        >>> problem.addVariable('b', [-1,0,1])
        >>> problem.addVariable('c', [0, 2])
        >>> problem.addConstraint(VariableExactSumConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -1), ('b', 1), ('c', 0)], [('a', 0), ('b', 0), ('c', 0)], [('a', 1), ('b', -1), ('c', 0)], [('a', 1), ('b', 1), ('c', 2)]]
    """ # noqa: E501

    def __init__(self, target_var: str, sum_vars: Sequence[str], multipliers: Sequence | None = None):
        """Initialization method.

        Args:
            target_var (Variable): The target variable to sum to.
            sum_vars (sequence of Variables): The variables to sum up.
            multipliers (sequence of numbers): If given, variable values
                (except the last) will be multiplied by the given factors before being
                summed to match the last variable.
        """
        self.target_var = target_var
        self.sum_vars = sum_vars
        self._multipliers = multipliers
        self._tolerance = None

        if multipliers:
            assert len(multipliers) == len(sum_vars) + 1, "Multipliers must match sum variables and +1 for target."
            assert all(isinstance(m, (int, float)) for m in multipliers), "Multipliers must be numbers."
            assert multipliers[-1] == 1, "Last multiplier must be 1, as it is the target variable."
        if len(set(sum_vars)) != len(sum_vars):
            self.sum_vars, self._multipliers = _merge_repeated_sum_vars(sum_vars, multipliers)

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict):     # noqa: D102
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        if any(not domains[variable] for variable in variables):
            return

        multipliers = self._multipliers
        self._tolerance = tolerance = rounding_tolerance([self.target_var, *self.sum_vars], domains, multipliers or ())
        target_min = min(domains[self.target_var]) - tolerance
        target_max = max(domains[self.target_var]) + tolerance

        weights = multipliers or [1] * len(self.sum_vars)
        minima = {v: min(value * m for value in domains[v]) for v, m in zip(self.sum_vars, weights)}
        maxima = {v: max(value * m for value in domains[v]) for v, m in zip(self.sum_vars, weights)}
        # Subtraction can lose small terms next to large floats. Keep the original sum order in that case.
        integral = all(
            type(m) is int and all(type(x) is int for x in domains[v]) for v, m in zip(self.sum_vars, weights)
        )
        if integral:
            total_min = sum(minima.values())
            total_max = sum(maxima.values())

        for var, multiplier in zip(self.sum_vars, weights):
            domain = domains[var]
            if integral:
                others_min = total_min - minima[var]
                others_max = total_max - maxima[var]
            else:
                others_min = sum_other_vars(self.sum_vars, var, minima)
                others_max = sum_other_vars(self.sum_vars, var, maxima)

            size = len(domain)
            for value in domain[:]:
                if value * multiplier + others_min > target_max or value * multiplier + others_max < target_min:
                    domain.remove(value)
            if not domain:
                return
            # Later terms must see any pruning of this domain.
            if len(domain) != size:
                minima[var] = min(value * multiplier for value in domain)
                maxima[var] = max(value * multiplier for value in domain)
                if integral:
                    total_min = others_min + minima[var]
                    total_max = others_max + maxima[var]

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):      # noqa: D102
        multipliers = self._multipliers

        if self.target_var not in assignments:
            return True  # can't evaluate without target, defer to later

        target_value = assignments[self.target_var]
        if isinstance(target_value, float):
            target_value = round_float(target_value)
        sum_value = 0
        missing = False

        if multipliers:
            for var, multiplier in zip(self.sum_vars, multipliers):
                if var in assignments:
                    sum_value += assignments[var] * multiplier
                else:
                    sum_value += min(value * multiplier for value in domains[var])  # use min value if not assigned
                    missing = True
        else:
            for var in self.sum_vars:
                if var in assignments:
                    sum_value += assignments[var]
                else:
                    sum_value += min(domains[var])  # use min value if not assigned
                    missing = True

        if isinstance(sum_value, float):
            sum_value = round_float(sum_value)

        if missing:
            # Partial assignments: only check feasibility
            # only complete sums are rounded, so the pruning needs a margin when floats are involved
            target_max = target_value + _variable_sum_tolerance(self, domains)
            if sum_value > target_max:
                return False
            if forwardcheck:
                for var in self.sum_vars:
                    if var not in assignments:
                        domain = domains[var]
                        if multipliers:
                            multiplier = multipliers[self.sum_vars.index(var)]
                            temp_sum = sum_value - min(value * multiplier for value in domain)
                            for value in domain[:]:
                                if temp_sum + value * multiplier > target_max:
                                    domain.hideValue(value)
                        else:
                            temp_sum = sum_value - min(domain)  # sum_value already includes min for unassigned vars
                            for value in domain[:]:
                                if temp_sum + value > target_max:
                                    domain.hideValue(value)
                        if not domain:
                            return False
            return True
        else:
            return sum_value == target_value


class MinSumConstraint(Constraint):
    """Constraint enforcing that values of given variables sum at least to a given amount.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(MinSumConstraint(3))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 2)], [('a', 2), ('b', 1)], [('a', 2), ('b', 2)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-3, 1])
        >>> problem.addConstraint(MinSumConstraint(-2))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -3), ('b', 1)], [('a', 1), ('b', -3)], [('a', 1), ('b', 1)]]
    """

    def __init__(self, minsum: int | float, multipliers: Sequence | None = None):
        """Initialization method.

        Args:
            minsum (number): Value to be considered as the minimum sum
            multipliers (sequence of numbers): If given, variable values
                will be multiplied by the given factors before being
                summed to be checked
        """
        self._minsum = minsum
        self._lower_bound = round_number(minsum)
        self._multipliers = multipliers
        self._var_max = {}

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        if len(set(variables)) != len(variables):
            return _merge_repeated_variables(self, self._minsum, variables, domains, constraints, vconstraints)
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        if any(not domains[variable] for variable in variables):
            return
        multipliers = self._multipliers if self._multipliers else [1] * len(variables)
        tolerance = rounding_tolerance(variables, domains, multipliers)
        self._lower_bound = lower_bound = widen_bound(round_number(self._minsum), -tolerance)
        self._var_max = { variable: (min if multiplier < 0 else max)(domains[variable]) * multiplier for variable, multiplier in zip(variables, multipliers) }   # noqa: E501

        # preprocess the domains to remove values that cannot contribute to the minimum sum
        max_without = _sums_without_each(variables, self._var_max)
        for variable, multiplier in zip(variables, multipliers):
            domain = domains[variable]
            others_max = max_without[variable]
            for value in domain[:]:
                if value * multiplier + others_max < lower_bound:
                    domain.remove(value) 
                
        # recalculate the max after pruning
        self._var_max = { variable: (min if multiplier < 0 else max)(domains[variable]) * multiplier if len(domains[variable]) > 0 else 0 for variable, multiplier in zip(variables, multipliers) }   # noqa: E501

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):  # noqa: D102
        multipliers = self._multipliers
        minsum = self._minsum
        if isinstance(minsum, float):
            minsum = round_float(minsum)
        sum = 0
        missing = False
        max_sum_missing = 0
        if multipliers:
            for variable, multiplier in zip(variables, multipliers):
                if variable in assignments:
                    sum += assignments[variable] * multiplier
                else:
                    max_sum_missing += self._var_max[variable]
                    missing = True
        else:
            for variable in variables:
                if variable in assignments:
                    sum += assignments[variable]
                else:
                    max_sum_missing += self._var_max[variable]
                    missing = True

        if not missing and isinstance(sum, float):
            sum = round_float(sum)
        if sum + max_sum_missing < self._lower_bound:
            return False
        return sum >= minsum or missing

class VariableMinSumConstraint(Constraint):
    """Constraint enforcing that the sum of variables sum at least to the value of another variable.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b", "c"], [1, 4])
        >>> problem.addConstraint(VariableMinSumConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 1), ('c', 1)], [('a', 1), ('b', 4), ('c', 1)], [('a', 1), ('b', 4), ('c', 4)], [('a', 4), ('b', 1), ('c', 1)], [('a', 4), ('b', 1), ('c', 4)], [('a', 4), ('b', 4), ('c', 1)], [('a', 4), ('b', 4), ('c', 4)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-3, 1])
        >>> problem.addVariable('c', [-2, 2])
        >>> problem.addConstraint(VariableMinSumConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -3), ('b', 1), ('c', -2)], [('a', 1), ('b', -3), ('c', -2)], [('a', 1), ('b', 1), ('c', -2)], [('a', 1), ('b', 1), ('c', 2)]]
    """ # noqa: E501

    def __init__(self, target_var: str, sum_vars: Sequence[str], multipliers: Sequence | None = None):
        """Initialization method.

        Args:
            target_var (Variable): The target variable to sum to.
            sum_vars (sequence of Variables): The variables to sum up.
            multipliers (sequence of numbers): If given, variable values
                (except the last) will be multiplied by the given factors before being
                summed to match the last variable.
        """
        self.target_var = target_var
        self.sum_vars = sum_vars
        self._multipliers = multipliers
        self._tolerance = None

        if multipliers:
            assert len(multipliers) == len(sum_vars) + 1, "Multipliers must match sum variables and +1 for target."
            assert all(isinstance(m, (int, float)) for m in multipliers), "Multipliers must be numbers."
            assert multipliers[-1] == 1, "Last multiplier must be 1, as it is the target variable."
        if len(set(sum_vars)) != len(sum_vars):
            self.sum_vars, self._multipliers = _merge_repeated_sum_vars(sum_vars, multipliers)

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict):     # noqa: D102
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        if any(not domains[variable] for variable in variables):
            return

        multipliers = self._multipliers
        self._tolerance = rounding_tolerance([self.target_var, *self.sum_vars], domains, multipliers or ())

        if not multipliers:
            # only complete sums are rounded, so the pruning needs a margin when floats are involved
            target_min = min(domains[self.target_var]) - rounding_tolerance(variables, domains, ())
            for var in self.sum_vars:
                domain = domains[var]
                others_max = sum(max(domains[v]) for v in self.sum_vars if v != var)
                for value in domain[:]:
                    if value + others_max < target_min:
                        domain.remove(value)
                if not domain:
                    return

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):      # noqa: D102
        multipliers = self._multipliers

        if self.target_var not in assignments:
            return True  # can't evaluate without target, defer to later

        target_value = assignments[self.target_var]
        if isinstance(target_value, float):
            target_value = round_float(target_value)
        sum_value = 0
        missing = False

        if multipliers:
            for var, multiplier in zip(self.sum_vars, multipliers):
                if var in assignments:
                    sum_value += assignments[var] * multiplier
                else:
                    sum_value += max(value * multiplier for value in domains[var])  # use max value if not assigned
                    missing = True
        else:
            for var in self.sum_vars:
                if var in assignments:
                    sum_value += assignments[var]
                else:
                    sum_value += max(domains[var])  # use max value if not assigned
                    missing = True

        if isinstance(sum_value, float):
            sum_value = round_float(sum_value)

        if sum_value >= target_value:
            return True
        if not missing:
            return False
        # only complete sums are rounded, so the pruning needs a margin when floats are involved
        tolerance = self._tolerance
        if tolerance is None:
            tolerance = _variable_sum_tolerance(self, domains)
        return sum_value >= target_value - tolerance


class MaxSumConstraint(Constraint):
    """Constraint enforcing that values of given variables sum up to a given amount.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(MaxSumConstraint(3))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 1)], [('a', 1), ('b', 2)], [('a', 2), ('b', 1)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-3, 1])
        >>> problem.addConstraint(MaxSumConstraint(-2))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -3), ('b', -3)], [('a', -3), ('b', 1)], [('a', 1), ('b', -3)]]
    """

    def __init__(self, maxsum: int | float, multipliers: Sequence | None = None):
        """Initialization method.

        Args:
            maxsum (number): Value to be considered as the maximum sum
            multipliers (sequence of numbers): If given, variable values
                will be multiplied by the given factors before being
                summed to be checked
        """
        self._maxsum = maxsum
        self._upper_bound = round_number(maxsum)
        self._multipliers = multipliers
        self._var_min = {}
        self._var_is_negative = {}

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        if len(set(variables)) != len(variables):
            return _merge_repeated_variables(self, self._maxsum, variables, domains, constraints, vconstraints)
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        if any(not domains[variable] for variable in variables):
            return
        multipliers = self._multipliers if self._multipliers else [1] * len(variables)
        tolerance = rounding_tolerance(variables, domains, multipliers)
        self._upper_bound = upper_bound = widen_bound(round_number(self._maxsum), tolerance)
        self._var_min = { variable: (max if multiplier < 0 else min)(domains[variable]) * multiplier for variable, multiplier in zip(variables, multipliers) }   # noqa: E501
        
        # preprocess the domains to remove values that cannot contribute to the sum
        min_without = _sums_without_each(variables, self._var_min)
        for variable, multiplier in zip(variables, multipliers):
            domain = domains[variable]
            other_vars_min = min_without[variable]
            for value in domain[:]:
                if value * multiplier + other_vars_min > upper_bound:
                    domain.remove(value)

        # recalculate the min after pruning
        self._var_min = { variable: (max if multiplier < 0 else min)(domains[variable]) * multiplier if len(domains[variable]) > 0 else 0 for variable, multiplier in zip(variables, multipliers) }   # noqa: E501
        self._var_is_negative = { variable: self._var_min[variable] < 0 for variable in variables }

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):  # noqa: D102
        multipliers = self._multipliers
        upper_bound = self._upper_bound
        sum = 0
        min_sum_missing = 0
        missing = False
        missing_negative = False
        if multipliers:
            for variable, multiplier in zip(variables, multipliers):
                if variable in assignments:
                    sum += assignments[variable] * multiplier
                else:
                    min_sum_missing += self._var_min[variable]
                    missing = True
                    if self._var_is_negative[variable]:
                        missing_negative = True
            if not missing and isinstance(sum, float):
                sum = round_float(sum)
            if sum + min_sum_missing > upper_bound:
                return False
            if forwardcheck and missing and not missing_negative:
                for variable, multiplier in zip(variables, multipliers):
                    if variable not in assignments:
                        domain = domains[variable]
                        for value in domain[:]:
                            if sum + value * multiplier > upper_bound:
                                domain.hideValue(value)
                        if not domain:
                            return False
        else:
            for variable in variables:
                if variable in assignments:
                    sum += assignments[variable]
                else:
                    min_sum_missing += self._var_min[variable]
                    missing = True
                    if self._var_is_negative[variable]:
                        missing_negative = True
            if not missing and isinstance(sum, float):
                sum = round_float(sum)
            if sum + min_sum_missing > upper_bound:
                return False
            if forwardcheck and missing and not missing_negative:
                for variable in variables:
                    if variable not in assignments:
                        domain = domains[variable]
                        for value in domain[:]:
                            if sum + value > upper_bound:
                                domain.hideValue(value)
                        if not domain:
                            return False
        if missing:
            return True
        maxsum = self._maxsum
        if isinstance(maxsum, float):
            maxsum = round_float(maxsum)
        return sum <= maxsum


class VariableMaxSumConstraint(Constraint):
    """Constraint enforcing that the sum of variables sum at most to the value of another variable.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b", "c"], [1, 3, 4])
        >>> problem.addConstraint(VariableMaxSumConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 1), ('c', 3)], [('a', 1), ('b', 1), ('c', 4)], [('a', 1), ('b', 3), ('c', 4)], [('a', 3), ('b', 1), ('c', 4)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-2, 1])
        >>> problem.addVariable('c', [-3, -1])
        >>> problem.addConstraint(VariableMaxSumConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -2), ('b', -2), ('c', -3)], [('a', -2), ('b', -2), ('c', -1)], [('a', -2), ('b', 1), ('c', -1)], [('a', 1), ('b', -2), ('c', -1)]]
    """ # noqa: E501

    def __init__(self, target_var: str, sum_vars: Sequence[str], multipliers: Sequence | None = None):
        """Initialization method.

        Args:
            target_var (Variable): The target variable to sum to.
            sum_vars (sequence of Variables): The variables to sum up.
            multipliers (sequence of numbers): If given, variable values
                (except the last) will be multiplied by the given factors before being
                summed to match the last variable.
        """
        self.target_var = target_var
        self.sum_vars = sum_vars
        self._multipliers = multipliers
        self._tolerance = None

        if multipliers:
            assert len(multipliers) == len(sum_vars) + 1, "Multipliers must match sum variables and +1 for target."
            assert all(isinstance(m, (int, float)) for m in multipliers), "Multipliers must be numbers."
            assert multipliers[-1] == 1, "Last multiplier must be 1, as it is the target variable."
        if len(set(sum_vars)) != len(sum_vars):
            self.sum_vars, self._multipliers = _merge_repeated_sum_vars(sum_vars, multipliers)

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict):     # noqa: D102
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        if any(not domains[variable] for variable in variables):
            return

        multipliers = self._multipliers
        self._tolerance = rounding_tolerance([self.target_var, *self.sum_vars], domains, multipliers or ())

        if not multipliers:
            # only complete sums are rounded, so the pruning needs a margin when floats are involved
            target_max = max(domains[self.target_var]) + rounding_tolerance(variables, domains, ())
            for var in self.sum_vars:
                domain = domains[var]
                others_min = sum(min(domains[v]) for v in self.sum_vars if v != var)
                for value in domain[:]:
                    if value + others_min > target_max:
                        domain.remove(value)
                if not domain:
                    return

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):      # noqa: D102
        multipliers = self._multipliers

        if self.target_var not in assignments:
            return True  # can't evaluate without target, defer to later

        target_value = assignments[self.target_var]
        if isinstance(target_value, float):
            target_value = round_float(target_value)
        sum_value = 0
        missing = False

        if multipliers:
            for var, multiplier in zip(self.sum_vars, multipliers):
                if var in assignments:
                    sum_value += assignments[var] * multiplier
                else:
                    sum_value += min(value * multiplier for value in domains[var])  # use min value if not assigned
                    missing = True
        else:
            for var in self.sum_vars:
                if var in assignments:
                    sum_value += assignments[var]
                else:
                    sum_value += min(domains[var])  # use min value if not assigned
                    missing = True

        if isinstance(sum_value, float):
            sum_value = round_float(sum_value)

        if sum_value <= target_value:
            return True
        if not missing:
            return False
        # only complete sums are rounded, so the pruning needs a margin when floats are involved
        tolerance = self._tolerance
        if tolerance is None:
            tolerance = _variable_sum_tolerance(self, domains)
        return sum_value <= target_value + tolerance


class ExactProdConstraint(Constraint):
    """Constraint enforcing that values of given variables create a product of exactly a given amount.
    
    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(ExactProdConstraint(2))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 2)], [('a', 2), ('b', 1)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-2, -1, 1, 2])
        >>> problem.addConstraint(ExactProdConstraint(-2))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -2), ('b', 1)], [('a', -1), ('b', 2)], [('a', 1), ('b', -2)], [('a', 2), ('b', -1)]]
    """

    def __init__(self, exactprod: int | float):
        """Instantiate an ExactProdConstraint.

        Args:
            exactprod: Value to be considered as the product
        """
        self._exactprod = exactprod
        self._variable_contains_lt1: list[bool] = list()
        self._tolerance = None

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        self._tolerance = product_rounding_tolerance(variables, domains, (self._exactprod,))

        # check if there are any values less than 1 in the associated variables
        self._variable_contains_lt1: list[bool] = list()
        variable_with_lt1 = None
        for variable in variables:
            contains_lt1 = any(value < 1 for value in domains[variable])
            self._variable_contains_lt1.append(contains_lt1)
        for variable, contains_lt1 in zip(variables, self._variable_contains_lt1):
            if contains_lt1 is True:
                if variable_with_lt1 is not None:
                    # if more than one associated variables contain less than 1, we can't prune
                    return
                variable_with_lt1 = variable

        # Only nonnegative values cannot decrease when multiplied by the other factors >= 1.
        exactprod = round_number(self._exactprod)
        for variable in variables:
            if variable_with_lt1 is not None and variable_with_lt1 != variable:
                continue
            domain = domains[variable]
            for value in domain[:]:
                if value >= 0 and value > exactprod + self._tolerance:
                    domain.remove(value)
                elif value == 0 and exactprod != 0:
                    domain.remove(value)

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):    # noqa: D102
        exactprod = self._exactprod
        if isinstance(exactprod, float):
            exactprod = round_float(exactprod)
        prod = 1
        missing = False
        missing_lt1 = []
        # find out which variables contain values less than 1 if not preprocessed
        if len(self._variable_contains_lt1) != len(variables):
            for variable in variables:
                self._variable_contains_lt1.append(any(value < 1 for value in domains[variable]))
        for variable, contains_lt1 in zip(variables, self._variable_contains_lt1):
            if variable in assignments:
                prod *= assignments[variable]
            else:
                missing = True
                if contains_lt1:
                    missing_lt1.append(variable)
        if isinstance(prod, float):
            prod = round_float(prod)
        if not missing:
            return prod == exactprod
        # only complete products are rounded, so the pruning needs a margin when floats are involved
        tolerance = self._tolerance
        if tolerance is None:
            tolerance = product_rounding_tolerance(variables, domains, (exactprod,))
        upper_bound = exactprod + tolerance
        if not missing_lt1 and prod >= 0 and prod > upper_bound:
            return False
        # A candidate can only be pruned when every other missing factor is at least one.
        if forwardcheck:
            for variable in variables:
                if variable not in assignments and (not missing_lt1 or missing_lt1 == [variable]):
                    domain = domains[variable]
                    for value in domain[:]:
                        if prod * value >= 0 and prod * value > upper_bound:
                            domain.hideValue(value)
                    if not domain:
                        return False
        return True

def _product_bounds(bounds):
    """Return the extremes of products over independent factor intervals."""
    low = high = 1
    for left, right in bounds:
        # For a fixed factor the product is linear, but its sign can
        # reverse the ordering. Both extremes can occur at either end.
        corners = low * left, low * right, high * left, high * right
        low, high = min(corners), max(corners)
    return low, high


class VariableExactProdConstraint(Constraint):
    """Constraint enforcing that the product of variables equals the value of another variable.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b", "c"], [1, 2])
        >>> problem.addConstraint(VariableExactProdConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 1), ('c', 1)], [('a', 1), ('b', 2), ('c', 2)], [('a', 2), ('b', 1), ('c', 2)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-2, -1, 2])
        >>> problem.addVariable('c', [-2, 1])
        >>> problem.addConstraint(VariableExactProdConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -1), ('b', -1), ('c', 1)], [('a', -1), ('b', 2), ('c', -2)], [('a', 2), ('b', -1), ('c', -2)]]
    """

    def __init__(self, target_var: str, product_vars: Sequence[str]):
        """Instantiate a VariableExactProdConstraint.

        Args:
            target_var (Variable): The target variable to match.
            product_vars (sequence of Variables): The variables to calculate the product of.
        """
        self.target_var = target_var
        self.product_vars = product_vars
        self._tolerance = None

    def _get_tolerance(self, domains):
        """Return the margin for pruning, as only complete products are rounded before comparing."""
        if self._tolerance is not None:
            return self._tolerance
        return product_rounding_tolerance([v for v in (self.target_var, *self.product_vars) if v in domains], domains)

    def _get_product_bounds(self, domain_dict, exclude_var=None):
        """Return min and max product of domains of product_vars (excluding `exclude_var` if given)."""
        return _product_bounds(
            (min(domain_dict[v]), max(domain_dict[v]))
            for v in self.product_vars if v != exclude_var and domain_dict[v]
        )

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        if any(not domains[variable] for variable in variables):
            return

        self._tolerance = tolerance = product_rounding_tolerance([self.target_var, *self.product_vars], domains)
        target_domain = domains[self.target_var]
        target_min = min(target_domain) - tolerance
        target_max = max(target_domain) + tolerance
        for var in self.product_vars:
            other_min, other_max = self._get_product_bounds(domains, exclude_var=var)
            domain = domains[var]
            for value in domain[:]:
                candidates = [value * other_min, value * other_max]
                minval, maxval = min(candidates), max(candidates)
                if maxval < target_min or minval > target_max:
                    domain.remove(value)

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):  # noqa: D102
        if self.target_var not in assignments:
            return True

        target_value = assignments[self.target_var]
        if isinstance(target_value, float):
            target_value = round_float(target_value)
        assigned_product = 1
        unassigned_vars = []

        for var in self.product_vars:
            if var in assignments:
                assigned_product *= assignments[var]
            else:
                unassigned_vars.append(var)

        if isinstance(assigned_product, float):
            assigned_product = round_float(assigned_product)

        if not unassigned_vars:
            return assigned_product == target_value

        low, high = _product_bounds((min(domains[v]), max(domains[v])) for v in unassigned_vars)
        endpoints = assigned_product * low, assigned_product * high
        possible_min, possible_max = min(endpoints), max(endpoints)
        tolerance = self._get_tolerance(domains)
        if target_value < possible_min - tolerance or target_value > possible_max + tolerance:
            return False

        return True


class MinProdConstraint(Constraint):
    """Constraint enforcing that values of given variables create a product up to at least a given amount.
    
    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(MinProdConstraint(2))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 2)], [('a', 2), ('b', 1)], [('a', 2), ('b', 2)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-2, -1, 1])
        >>> problem.addConstraint(MinProdConstraint(1))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -2), ('b', -2)], [('a', -2), ('b', -1)], [('a', -1), ('b', -2)], [('a', -1), ('b', -1)], [('a', 1), ('b', 1)]]
    """ # noqa: E501

    def __init__(self, minprod: int | float):
        """Instantiate a MinProdConstraint.

        Args:
            minprod: Value to be considered as the maximum product
        """
        self._minprod = minprod

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)

        # prune the associated variables of values > minprod
        minprod = round_number(self._minprod)
        for variable in variables:
            domain = domains[variable]
            for value in domain[:]:
                if value == 0 and minprod > 0:
                    domain.remove(value)

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):    # noqa: D102
        # check if each variable is in the assignments
        for variable in variables:
            if variable not in assignments:
                return True

        # with each variable assigned, sum the values
        minprod = self._minprod
        if isinstance(minprod, float):
            minprod = round_float(minprod)
        prod = 1
        for variable in variables:
            prod *= assignments[variable]
        if isinstance(prod, float):
            prod = round_float(prod)
        return prod >= minprod


class VariableMinProdConstraint(Constraint):
    """Constraint enforcing that the product of variables is at least the value of another variable.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b", "c"], [-1, 2])
        >>> problem.addConstraint(VariableMinProdConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -1), ('b', -1), ('c', -1)], [('a', 2), ('b', 2), ('c', -1)], [('a', 2), ('b', 2), ('c', 2)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-2, -1, 1])
        >>> problem.addVariable('c', [2, 5])
        >>> problem.addConstraint(VariableMinProdConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -2), ('b', -2), ('c', 2)], [('a', -2), ('b', -1), ('c', 2)], [('a', -1), ('b', -2), ('c', 2)]]
    """

    def __init__(self, target_var: str, product_vars: Sequence[str]):   # noqa: D107
        self.target_var = target_var
        self.product_vars = product_vars
        self._tolerance = None

    def _get_tolerance(self, domains):
        if self._tolerance is not None:
            return self._tolerance
        return product_rounding_tolerance([v for v in (self.target_var, *self.product_vars) if v in domains], domains)

    def _get_product_bounds(self, domain_dict, exclude_var=None):
        return _product_bounds(
            (min(domain_dict[v]), max(domain_dict[v]))
            for v in self.product_vars if v != exclude_var and domain_dict[v]
        )

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        if any(not domains[variable] for variable in variables):
            return
        self._tolerance = tolerance = product_rounding_tolerance([self.target_var, *self.product_vars], domains)
        target_dom = domains[self.target_var]
        t_min = min(target_dom) - tolerance

        for var in self.product_vars:
            min_others, max_others = self._get_product_bounds(domains, exclude_var=var)
            dom = domains[var]
            for val in dom[:]:
                possible_prods = [val * min_others, val * max_others]
                if max(possible_prods) < t_min:
                    dom.remove(val)

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):  # noqa: D102
        if self.target_var not in assignments:
            return True  # Can't evaluate yet

        target_value = assignments[self.target_var]
        if isinstance(target_value, float):
            target_value = round_float(target_value)
        assigned_prod = 1
        unassigned = []

        for var in self.product_vars:
            if var in assignments:
                assigned_prod *= assignments[var]
            else:
                unassigned.append(var)

        if not unassigned:
            if isinstance(assigned_prod, float):
                assigned_prod = round_float(assigned_prod)
            return assigned_prod >= target_value

        # only complete products are rounded, so the pruning needs a margin when floats are involved
        target_value -= self._get_tolerance(domains)
        low, high = _product_bounds((min(domains[v]), max(domains[v])) for v in unassigned)
        possible_prods = assigned_prod * low, assigned_prod * high
        if max(possible_prods) < target_value:
            return False

        if forwardcheck:
            for var in unassigned:
                other_products = _product_bounds(
                    (min(domains[v]), max(domains[v])) for v in unassigned if v != var
                )
                domain = domains[var]
                for val in domain[:]:
                    prods = [assigned_prod * val * o for o in other_products]
                    if all(p < target_value for p in prods):
                        domain.hideValue(val)
                if not domain:
                    return False

        return True


class MaxProdConstraint(Constraint):
    """Constraint enforcing that values of given variables create a product up to at most a given amount.
    
    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(MaxProdConstraint(2))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 1)], [('a', 1), ('b', 2)], [('a', 2), ('b', 1)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-2, -1, 1])
        >>> problem.addConstraint(MaxProdConstraint(-1))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -2), ('b', 1)], [('a', -1), ('b', 1)], [('a', 1), ('b', -2)], [('a', 1), ('b', -1)]]
    """

    def __init__(self, maxprod: int | float):
        """Instantiate a MaxProdConstraint.

        Args:
            maxprod: Value to be considered as the maximum product
        """
        self._maxprod = maxprod
        self._variable_contains_lt1: list[bool] = list()
        self._tolerance = None

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        self._tolerance = product_rounding_tolerance(variables, domains, (self._maxprod,))

        # check if there are any values less than 1 in the associated variables
        self._variable_contains_lt1: list[bool] = list()
        variable_with_lt1 = None
        for variable in variables:
            contains_lt1 = any(value < 1 for value in domains[variable])
            self._variable_contains_lt1.append(contains_lt1)
        for variable, contains_lt1 in zip(variables, self._variable_contains_lt1):
            if contains_lt1 is True:
                if variable_with_lt1 is not None:
                    # if more than one associated variables contain less than 1, we can't prune
                    return
                variable_with_lt1 = variable

        # Only nonnegative values cannot decrease when multiplied by the other factors >= 1.
        maxprod = round_number(self._maxprod)
        for variable in variables:
            if variable_with_lt1 is not None and variable_with_lt1 != variable:
                continue
            domain = domains[variable]
            for value in domain[:]:
                if value >= 0 and value > maxprod + self._tolerance:
                    domain.remove(value)
                elif value == 0 and maxprod < 0:
                    domain.remove(value)

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):    # noqa: D102
        maxprod = self._maxprod
        if isinstance(maxprod, float):
            maxprod = round_float(maxprod)
        prod = 1
        missing = False
        missing_lt1 = []
        # find out which variables contain values less than 1 if not preprocessed
        if len(self._variable_contains_lt1) != len(variables):
            for variable in variables:
                self._variable_contains_lt1.append(any(value < 1 for value in domains[variable]))
        for variable, contains_lt1 in zip(variables, self._variable_contains_lt1):
            if variable in assignments:
                prod *= assignments[variable]
            else:
                missing = True
                if contains_lt1:
                    missing_lt1.append(variable)
        if isinstance(prod, float):
            prod = round_float(prod)
        if not missing:
            return prod <= maxprod
        # only complete products are rounded, so the pruning needs a margin when floats are involved
        tolerance = self._tolerance
        if tolerance is None:
            tolerance = product_rounding_tolerance(variables, domains, (maxprod,))
        upper_bound = maxprod + tolerance
        if not missing_lt1 and prod >= 0 and prod > upper_bound:
            return False
        # A candidate can only be pruned when every other missing factor is at least one.
        if forwardcheck:
            for variable in variables:
                if variable not in assignments and (not missing_lt1 or missing_lt1 == [variable]):
                    domain = domains[variable]
                    for value in domain[:]:
                        if prod * value >= 0 and prod * value > upper_bound:
                            domain.hideValue(value)
                    if not domain:
                        return False
        return True


class VariableMaxProdConstraint(Constraint):
    """Constraint enforcing that the product of variables is at most the value of another variable.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b", "c"], [-1, 2])
        >>> problem.addConstraint(VariableMaxProdConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -1), ('b', -1), ('c', 2)], [('a', -1), ('b', 2), ('c', -1)], [('a', -1), ('b', 2), ('c', 2)], [('a', 2), ('b', -1), ('c', -1)], [('a', 2), ('b', -1), ('c', 2)]]
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [-2, -1, 1])
        >>> problem.addVariable('c', [-2, -3])
        >>> problem.addConstraint(VariableMaxProdConstraint('c', ['a', 'b']))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', -2), ('b', 1), ('c', -2)], [('a', 1), ('b', -2), ('c', -2)]]
    """ # noqa: E501

    def __init__(self, target_var: str, product_vars: Sequence[str]):   # noqa: D107
        self.target_var = target_var
        self.product_vars = product_vars
        self._tolerance = None

    def _get_tolerance(self, domains):
        if self._tolerance is not None:
            return self._tolerance
        return product_rounding_tolerance([v for v in (self.target_var, *self.product_vars) if v in domains], domains)

    def _get_product_bounds(self, domain_dict, exclude_var=None):
        return _product_bounds(
            (min(domain_dict[v]), max(domain_dict[v]))
            for v in self.product_vars if v != exclude_var and domain_dict[v]
        )

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        Constraint.preProcess(self, variables, domains, constraints, vconstraints)
        if any(not domains[variable] for variable in variables):
            return
        self._tolerance = tolerance = product_rounding_tolerance([self.target_var, *self.product_vars], domains)
        target_dom = domains[self.target_var]
        t_max = max(target_dom) + tolerance

        for var in self.product_vars:
            min_others, max_others = self._get_product_bounds(domains, exclude_var=var)
            dom = domains[var]
            for val in dom[:]:
                possible_prods = [val * min_others, val * max_others]
                if min(possible_prods) > t_max:
                    dom.remove(val)

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):  # noqa: D102
        if self.target_var not in assignments:
            return True  # Can't evaluate yet

        target_value = assignments[self.target_var]
        if isinstance(target_value, float):
            target_value = round_float(target_value)
        assigned_prod = 1
        unassigned = []

        for var in self.product_vars:
            if var in assignments:
                assigned_prod *= assignments[var]
            else:
                unassigned.append(var)

        if not unassigned:
            if isinstance(assigned_prod, float):
                assigned_prod = round_float(assigned_prod)
            return assigned_prod <= target_value

        # only complete products are rounded, so the pruning needs a margin when floats are involved
        target_value += self._get_tolerance(domains)
        low, high = _product_bounds((min(domains[v]), max(domains[v])) for v in unassigned)
        possible_prods = assigned_prod * low, assigned_prod * high
        if min(possible_prods) > target_value:
            return False

        if forwardcheck:
            for var in unassigned:
                other_products = _product_bounds(
                    (min(domains[v]), max(domains[v])) for v in unassigned if v != var
                )
                domain = domains[var]
                for val in domain[:]:
                    prods = [assigned_prod * val * o for o in other_products]
                    if all(p > target_value for p in prods):
                        domain.hideValue(val)
                if not domain:
                    return False

        return True


class InSetConstraint(Constraint):
    """Constraint enforcing that values of given variables are present in the given set.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(InSetConstraint([1]))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 1)]]
    """

    def __init__(self, set):
        """Initialization method.

        Args:
            set (set): Set of allowed values
        """
        self._set = set

    def __call__(self, variables, domains, assignments, forwardcheck=False):    # noqa: D102
        # preProcess() will remove it.
        raise RuntimeError("Can't happen")

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        set = self._set
        for variable in variables:
            domain = domains[variable]
            for value in domain[:]:
                if value not in set:
                    domain.remove(value)
            vconstraints[variable].remove((self, variables))
        constraints.remove((self, variables))


class NotInSetConstraint(Constraint):
    """Constraint enforcing that values of given variables are not present in the given set.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(NotInSetConstraint([1]))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 2), ('b', 2)]]
    """

    def __init__(self, set):
        """Initialization method.

        Args:
            set (set): Set of disallowed values
        """
        self._set = set

    def __call__(self, variables, domains, assignments, forwardcheck=False):    # noqa: D102
        # preProcess() will remove it.
        raise RuntimeError("Can't happen")

    def preProcess(self, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict): # noqa: D102
        set = self._set
        for variable in variables:
            domain = domains[variable]
            for value in domain[:]:
                if value in set:
                    domain.remove(value)
            vconstraints[variable].remove((self, variables))
        constraints.remove((self, variables))


class SomeInSetConstraint(Constraint):
    """Constraint enforcing that at least some of the values of given variables must be present in a given set.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(SomeInSetConstraint([1]))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 1)], [('a', 1), ('b', 2)], [('a', 2), ('b', 1)]]
    """

    def __init__(self, set, n=1, exact=False):
        """Initialization method.

        Args:
            set (set): Set of values to be checked
            n (int): Minimum number of assigned values that should be
                present in set (default is 1)
            exact (bool): Whether the number of assigned values which
                are present in set must be exactly `n`
        """
        self._set = set
        self._n = n
        self._exact = exact

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):    # noqa: D102
        set = self._set
        missing = 0
        found = 0
        for variable in variables:
            if variable in assignments:
                found += assignments[variable] in set
            else:
                missing += 1
        if missing:
            if self._exact:
                if not (found <= self._n <= missing + found):
                    return False
            else:
                if self._n > missing + found:
                    return False
            if forwardcheck and self._n - found == missing:
                # All unassigned variables must be assigned to
                # values in the set.
                for variable in variables:
                    if variable not in assignments:
                        domain = domains[variable]
                        for value in domain[:]:
                            if value not in set:
                                domain.hideValue(value)
                        if not domain:
                            return False
        else:
            if self._exact:
                if found != self._n:
                    return False
            else:
                if found < self._n:
                    return False
        return True


class SomeNotInSetConstraint(Constraint):
    """Constraint enforcing that at least some of the values of given variables must not be present in a given set.

    Example:
        >>> problem = Problem()
        >>> problem.addVariables(["a", "b"], [1, 2])
        >>> problem.addConstraint(SomeNotInSetConstraint([1]))
        >>> sorted(sorted(x.items()) for x in problem.getSolutions())
        [[('a', 1), ('b', 2)], [('a', 2), ('b', 1)], [('a', 2), ('b', 2)]]
    """

    def __init__(self, set, n=1, exact=False):
        """Initialization method.

        Args:
            set (set): Set of values to be checked
            n (int): Minimum number of assigned values that should not
                be present in set (default is 1)
            exact (bool): Whether the number of assigned values which
                are not present in set must be exactly `n`
        """
        self._set = set
        self._n = n
        self._exact = exact

    def __call__(self, variables: Sequence, domains: dict, assignments: dict, forwardcheck=False):    # noqa: D102
        set = self._set
        missing = 0
        found = 0
        for variable in variables:
            if variable in assignments:
                found += assignments[variable] not in set
            else:
                missing += 1
        if missing:
            if self._exact:
                if not (found <= self._n <= missing + found):
                    return False
            else:
                if self._n > missing + found:
                    return False
            if forwardcheck and self._n - found == missing:
                # All unassigned variables must be assigned to
                # values not in the set.
                for variable in variables:
                    if variable not in assignments:
                        domain = domains[variable]
                        for value in domain[:]:
                            if value in set:
                                domain.hideValue(value)
                        if not domain:
                            return False
        else:
            if self._exact:
                if found != self._n:
                    return False
            else:
                if found < self._n:
                    return False
        return True


# Utility functions

def compile_function_source(source: str) -> Callable:
    """Compile the source of a function, as generated for string constraints, to that function.

    Next to the builtins, only the `math` module is available to the function, independent of where it is compiled.
    """
    namespace = {"math": math}
    exec(compile(source, "<string>", "exec"), namespace)
    return namespace["r"]


def rounding_tolerance(variables: Sequence, domains: dict, multipliers: Sequence) -> int | float:
    """Margin for pruning on sums of floats, as only complete sums are rounded (see `round_float`) before comparing.

    The margin scales with the largest sum that is possible, as large floats are rounded to significant digits.
    """
    number_lists = (multipliers, *(domains[variable] for variable in variables))
    if not any(isinstance(number, float) for values in number_lists for number in values):
        return 0
    largest_multiplier = max((abs(multiplier) for multiplier in multipliers), default=1)
    largest_sum = sum(max((abs(value) for value in domains[variable]), default=0) for variable in variables)
    return 2e-13 * max(10.0, largest_sum * max(1, largest_multiplier))


def product_rounding_tolerance(variables: Sequence, domains: dict, numbers: Sequence = ()) -> int | float:
    """Margin for pruning on products of floats, as only complete products are rounded before comparing.

    The margin scales with the largest product that is possible and with the given numbers.
    """
    number_lists = (numbers, *(domains[variable] for variable in variables))
    if not any(isinstance(number, float) for values in number_lists for number in values):
        return 0
    largest = max((abs(number) for number in numbers), default=1.0)
    largest_product = 1.0
    for variable in variables:
        largest_product *= max(1.0, max((abs(value) for value in domains[variable]), default=0))
    try:
        return 2e-13 * max(10.0, largest, largest_product)
    except OverflowError:
        # an integer beyond the range of floats, which no float can come close to and no margin can be added to
        return 0


def round_float(number: float) -> float:
    """Round a float to the precision at which numbers are compared: 14 significant digits and at most 12 decimals.

    This absorbs the representation error of floats at any magnitude, e.g. in `0.1 + 0.2 == 0.3`, while floats that
    hold a whole number stay equal to the integer: numbers of 15 digits and more are rounded to a whole number
    instead of to 14 significant digits, so that integers are told apart at any magnitude.
    """
    if -100.0 < number < 100.0:
        return round(number, 12)
    if -1e14 < number < 1e14:
        return float(f"{number:.14g}")
    if -4503599627370496.0 < number < 4503599627370496.0:
        return float(round(number))
    # floats from 2 ** 52 upwards are whole numbers, as are infinity and nan left as they are
    return number


def widen_bound(bound, margin):
    """Move a bound by a margin for pruning, which is skipped if the bound is an integer beyond the range of floats."""
    try:
        return bound + margin
    except OverflowError:
        return bound


def round_number(number):
    """Round a float to the precision at which numbers are compared, other values are returned as they are."""
    return round_float(number) if isinstance(number, float) else number


def _merge_repeated_variables(
    constraint, bound, variables: Sequence, domains: dict, constraints: list[tuple], vconstraints: dict
):
    """Replace a sum constraint in which a variable is listed more than once by one on distinct variables.

    The multipliers of a repeated variable are added up, e.g. the sum of `[a, a, b]` is that of `[a, b]` with the
    multipliers `[2, 1]`. The replacement is preprocessed instead of the given constraint.
    """
    merged = {}
    for variable, multiplier in zip(variables, constraint._multipliers or [1] * len(variables)):
        merged[variable] = merged.get(variable, 0) + multiplier
    replacement = (type(constraint)(bound, list(merged.values())), list(merged))
    for index, (other, other_variables) in enumerate(constraints):
        if other is constraint and other_variables is variables:
            constraints[index] = replacement
            break
    for variable in merged:
        others = [entry for entry in vconstraints[variable] if entry[0] is not constraint or entry[1] is not variables]
        vconstraints[variable] = [*others, replacement]
    replacement[0].preProcess(replacement[1], domains, constraints, vconstraints)


def _variable_sum_tolerance(constraint, domains: dict) -> int | float:
    """The margin for pruning on a sum compared to a target variable, which is computed here if not preprocessed."""
    tolerance = constraint._tolerance
    if tolerance is None:
        involved = [variable for variable in (constraint.target_var, *constraint.sum_vars) if variable in domains]
        tolerance = rounding_tolerance(involved, domains, constraint._multipliers or ())
    return tolerance


def _merge_repeated_sum_vars(sum_vars: Sequence, multipliers: Sequence | None) -> tuple[list, list]:
    """Add up the multipliers of variables that are listed more than once in a sum compared to a target variable."""
    merged = {}
    for variable, multiplier in zip(sum_vars, multipliers or [1] * len(sum_vars)):
        merged[variable] = merged.get(variable, 0) + multiplier
    # the last multiplier is that of the target variable
    return list(merged), [*merged.values(), 1]


def _sums_without_each(variables: Sequence, values: dict) -> dict:
    """Compute bounds excluding each variable, preserving the summation order for floats."""
    if len(values) == len(variables) and all(type(value) is int for value in values.values()):
        total = sum(values.values())
        return {variable: total - value for variable, value in values.items()}
    return {variable: sum_other_vars(variables, variable, values) for variable in variables}


def sum_other_vars(variables: Sequence, variable, values: dict):
    """Calculate the sum of the given values of all other variables."""
    return sum(values[v] for v in variables if v != variable)
