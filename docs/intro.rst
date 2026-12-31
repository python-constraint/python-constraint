
Getting Started
=================

Introduction
------------
The `python-constraint` module offers efficient solvers for `Constraint Satisfaction Problems (CSPs) <https://en.wikipedia.org/wiki/Constraint_satisfaction_problem>`_ over finite domains in an accessible Python package.
CSP is class of problems which may be represented in terms of variables (a, b, ...), domains (a in [1, 2, 3], ...), and constraints (a < b, ...).

Examples
--------

Basics
~~~~~~

This interactive Python session demonstrates basic operations:

.. code-block:: python

    >>> from constraint import *
    >>> problem = Problem()
    >>> problem.addVariable("a", [1,2,3])
    >>> problem.addVariable("b", [4,5,6])
    >>> problem.getSolutions()
    [{'a': 3, 'b': 6}, {'a': 3, 'b': 5}, {'a': 3, 'b': 4},
     {'a': 2, 'b': 6}, {'a': 2, 'b': 5}, {'a': 2, 'b': 4},
     {'a': 1, 'b': 6}, {'a': 1, 'b': 5}, {'a': 1, 'b': 4}]

    >>> problem.addConstraint("a*2 == b")
    >>> problem.getSolutions()
    [{'a': 3, 'b': 6}, {'a': 2, 'b': 4}]

    >>> problem = Problem()
    >>> problem.addVariables(["a", "b"], [1, 2, 3])
    >>> problem.addConstraint(AllDifferentConstraint())
    >>> problem.getSolutions()
    [{'a': 3, 'b': 2}, {'a': 3, 'b': 1}, {'a': 2, 'b': 3},
     {'a': 2, 'b': 1}, {'a': 1, 'b': 2}, {'a': 1, 'b': 3}]

Rooks problem
~~~~~~~~~~~~~

The following example solves the classical Eight Rooks problem:

.. code-block:: python

    >>> problem = Problem()
    >>> numpieces = 8
    >>> cols = range(numpieces)
    >>> rows = range(numpieces)
    >>> problem.addVariables(cols, rows)
    >>> for col1 in cols:
    ...     for col2 in cols:
    ...         if col1 < col2:
    ...             problem.addConstraint(lambda row1, row2: row1 != row2,
    ...                                   (col1, col2))
    >>> solutions = problem.getSolutions()
    >>> solutions
    [{0: 7, 1: 6, 2: 5, 3: 4, 4: 3, 5: 2, 6: 1, 7: 0},
     {0: 7, 1: 6, 2: 5, 3: 4, 4: 3, 5: 2, 6: 0, 7: 1},
     {0: 7, 1: 6, 2: 5, 3: 4, 4: 3, 5: 1, 6: 2, 7: 0},
     {0: 7, 1: 6, 2: 5, 3: 4, 4: 3, 5: 1, 6: 0, 7: 2},
     ...
     {0: 7, 1: 5, 2: 3, 3: 6, 4: 2, 5: 1, 6: 4, 7: 0},
     {0: 7, 1: 5, 2: 3, 3: 6, 4: 1, 5: 2, 6: 0, 7: 4},
     {0: 7, 1: 5, 2: 3, 3: 6, 4: 1, 5: 2, 6: 4, 7: 0},
     {0: 7, 1: 5, 2: 3, 3: 6, 4: 1, 5: 4, 6: 2, 7: 0},
     {0: 7, 1: 5, 2: 3, 3: 6, 4: 1, 5: 4, 6: 0, 7: 2},
     ...]


Magic squares
~~~~~~~~~~~~~

This example solves a 4x4 magic square:

.. code-block:: python

    >>> problem = Problem()
    >>> problem.addVariables(range(0, 16), range(1, 16 + 1))
    >>> problem.addConstraint(AllDifferentConstraint(), range(0, 16))
    >>> problem.addConstraint(ExactSumConstraint(34), [0, 5, 10, 15])
    >>> problem.addConstraint(ExactSumConstraint(34), [3, 6, 9, 12])
    >>> for row in range(4):
    ...     problem.addConstraint(ExactSumConstraint(34),
                                  [row * 4 + i for i in range(4)])
    >>> for col in range(4):
    ...     problem.addConstraint(ExactSumConstraint(34),
                                  [col + 4 * i for i in range(4)])
    >>> solutions = problem.getSolutions()

Writing constraints
-------------------

A constraint can be given to :any:`Problem.addConstraint` in three ways:

.. code-block:: python

    >>> problem = Problem()
    >>> problem.addVariables(["a", "b"], [1, 2, 3])
    >>> problem.addConstraint("a + b <= 4")                             # as a string
    >>> problem.addConstraint(MaxSumConstraint(4), ["a", "b"])          # as a built-in constraint
    >>> problem.addConstraint(lambda a, b: a + b <= 4, ["a", "b"])      # as a function

**Strings** are the recommended way.
A string is a Python expression over the variable names, and several can be given at once as a list.
Where possible it is translated to the built-in constraints, which prune the search space much better than a function can: for example ``"50 <= x * y < 100"`` becomes a :any:`MinProdConstraint` and a :any:`MaxProdConstraint`.
Anything else, such as ``"x / y == z"`` or ``"abs(x - y) < 2"``, is evaluated as written.
The variables are taken from the string, so no list of variables is needed.

**Built-in constraints** give full control over which constraint is used, and are listed under `Features`_.

**Functions** can express anything, but are a black box to the solver: they can only be checked once all of their variables have a value.
The values are passed by position, in the order of the list of variables.
Without that list, they are passed in the order in which the variables were added to the problem, whatever the names of the arguments are.

The three ways are interchangeable in most cases, but they differ in a few details:

.. list-table::
   :header-rows: 1
   :widths: 28 24 24 24

   * -
     - String
     - Built-in constraint
     - Function
   * - Floats are compared
     - rounded
     - rounded in the sum and product constraints, as they are in the others
     - as they are
   * - Names that can be used
     - variables, Python builtins, ``math``
     - n/a
     - anything in scope
   * - Usable with ``ParallelSolver(process_mode=True)``
     - yes
     - yes
     - no
   * - Chained comparisons such as ``a < b < c``
     - every comparison is evaluated
     - n/a
     - as in Python

Comparing floats
~~~~~~~~~~~~~~~~

In strings and in the built-in sum and product constraints, floats are rounded to 14 significant digits and at most 12 decimals before they are compared.
This absorbs the representation error of floats, so that ``"a + b == 0.3"`` holds for 0.1 and 0.2, which is not the case in plain Python.
It also means that two floats which only differ beyond that precision are treated as equal, and that values smaller than ``5e-13`` are treated as zero.
Integers are always compared exactly.
Floats of 15 digits and more are rounded to a whole number instead, so that a float which holds a whole number is equal to that integer at any magnitude.

In a string, this applies to the comparison operators and to ``in`` and ``not in`` with a list, tuple or set that is written out, as in ``"x in [0.1, 0.3]"``.
It does not depend on how the string is translated: ``"a == b"`` and ``"a != b"`` round floats whether or not they involve all variables.

Everything else compares the values as they are.
A function is evaluated as it is written, so ``lambda a, b: a + b == 0.3`` does not hold for 0.1 and 0.2.
The built-in constraints other than the sum and product constraints, such as :any:`AllEqualConstraint`, :any:`AllDifferentConstraint` and :any:`InSetConstraint`, work on values of any type and do not round either: ``AllEqualConstraint`` does not hold for ``0.1 + 0.2`` and ``0.3``, while ``"a == b"`` does.

Chained comparisons
~~~~~~~~~~~~~~~~~~~

A chained comparison in a string, such as ``"0 < y <= x / y"``, is split into one constraint per comparison.
Each of these is evaluated on its own, where Python would stop at the first comparison that does not hold.
The result is the same, except when a later comparison can not be evaluated: ``"0 < y <= x / y"`` raises a ``ZeroDivisionError`` if ``y`` can be zero.
Use ``and`` to keep the order of evaluation, as in ``"0 < y and y <= x / y"``.

Features
--------

The following solvers are available:

- :any:`OptimizedBacktrackingSolver` (default)
- :any:`BacktrackingSolver`
- :any:`RecursiveBacktrackingSolver`
- :any:`MinConflictsSolver`
- :any:`ParallelSolver`


.. role:: python(code)
   :language: python

Predefined constraint types currently available:

- :any:`FunctionConstraint`
- :any:`AllDifferentConstraint`
- :any:`AllEqualConstraint`
- :any:`ExactSumConstraint`
- :any:`MinSumConstraint`
- :any:`MaxSumConstraint`
- :any:`MinProdConstraint`
- :any:`ExactProdConstraint`
- :any:`MaxProdConstraint`
- :any:`VariableExactSumConstraint`
- :any:`VariableMinSumConstraint`
- :any:`VariableMaxSumConstraint`
- :any:`VariableMinProdConstraint`
- :any:`VariableExactProdConstraint`
- :any:`VariableMaxProdConstraint`
- :any:`InSetConstraint`
- :any:`NotInSetConstraint`
- :any:`SomeInSetConstraint`
- :any:`SomeNotInSetConstraint`


Download and install
--------------------

.. code-block:: shell

    $ pip install python-constraint2
