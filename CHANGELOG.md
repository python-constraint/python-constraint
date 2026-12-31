# Python Constraint Changelog

All notable changes to this code base will be documented in this file, for every released major and minor version. For all versions, see [releases](https://github.com/python-constraint/python-constraint/releases). 

### Unreleased
- Fixed `Problem.getSolutionsOrderedList` and `Problem.getSolutionsAsListDict` raising a `TypeError` in the compiled package when the order is a single variable that is not a string (e.g. a problem with only the variable `100`).
- Integers of 15 digits and more are now told apart when a float is involved, in the built-in sum and product constraints and in string constraints. Floats of that size are rounded to a whole number instead of to 14 significant digits, so that a float that holds a whole number is equal to that integer at any magnitude. Before, e.g. `a + b == 1000000000000001.0` was rejected for `10**15` and `1`, and `a + b <= 1000000000000001` was accepted for `10**15` and `2.0`. Strict comparisons with numbers of that size (e.g. `x > 1e14`) are mapped to built-in constraints as well.
- String constraints of the form `a != b` and `a == b == c` now compare floats rounded whether or not they involve all variables of the problem. Before, these were mapped to `AllDifferentConstraint` and `AllEqualConstraint` if they involved all variables, which compare the values as they are, so that the result depended on the other variables of the problem.
- `in` and `not in` in string constraints now compare floats rounded if the list, tuple or set is written out, as `==` does (e.g. `x in [0.3]` holds for `0.1 + 0.2`).
- Fixed a variable that is listed more than once in the variables of `ExactSumConstraint`, `MinSumConstraint`, `MaxSumConstraint` or the `Variable*SumConstraint`s giving wrong results (e.g. `ExactSumConstraint(4)` on `["a", "a"]` had no solutions). Such a variable now counts as often as it is listed.
- Fixed string constraints on floats raising a `TypeError` when a variable is named `round`, `float` or `isinstance`.
- Fixed an `OverflowError` for integer bounds beyond the range of floats, in the built-in sum and product constraints next to floats (e.g. `MaxSumConstraint(10**400)`) and in strict comparisons in string constraints (e.g. `x < 2**1024`).
- An empty string and a string with `yield` are no longer accepted as constraints, and raise a `ValueError`. Before, an empty string silently resulted in no solutions and `(yield x)` in a constraint that always holds.
- Fixed `ExactProdConstraint`, `MaxProdConstraint` and the `Variable*SumConstraint`s dropping valid solutions for integers beyond `2**53` next to floats, which a float can not hold exactly.
- Corrected the documentation on how floats are compared: of the built-in constraints only the sum and product constraints round floats, the others (e.g. `AllEqualConstraint`, `InSetConstraint`) compare the values as they are.
- Fixed solves on the same problem affecting each other: every solve now works on its own copy of the domains, and the problem itself is no longer changed by solving it. Before, `getSolution()` or an iterator that was not exhausted, followed by another solve, could silently lose solutions (e.g. `a + b == 4` over 1 to 3 returned 1 solution instead of 3 after a `getSolution()`); iterators that were advanced in turn, or solves from several threads, raised an `IndexError` or lost solutions; a variable added after a solve could lose solutions with a constraint on all variables; and a repeated solve returned the solutions in a different order. Every solve of an unchanged problem now returns the same solutions in the same order.
- `copy.copy()` of a `Domain` now returns an independent domain, instead of one that shares its hidden values and saved states with the original.
- `Problem.getSolution` now returns the variables in the order in which they were added, and `Problem.getSolutionsOrderedList` without `order` uses that order as well. Before, both used the order in which the solver assigned the variables, so that the position of a value did not correspond to the position of its variable (#102). `getSolutions` and `getSolutionIter` are unchanged; this is now documented.
- Fixed `Problem.addVariable` rejecting set domains for tuple variable names (#134).
- Updated the documentation dependencies, whose pinned versions could no longer be installed together (sphinx-rtd-theme 3.1.0 requires docutils below 0.23, while docutils 0.23.1 was pinned), so that the documentation builds and is published again. The documentation is now built with Python 3.13 or newer, which Sphinx 9.2 needs.
- Fixed the wheels for Windows containing no compiled modules, which made the package run as pure Python there: only `.so` files were packaged, while the compiled modules are `.pyd` files on Windows.
- String constraints that are evaluated as a function can now use the `math` module (e.g. `math.sqrt(x) <= y`), with every solver. Before, the names that happened to be available depended on the solver: for example `re` could be used with the default solver but not with `ParallelSolver(process_mode=True)`. Other than the variables, only the Python builtins and `math` are available now.
- `from constraint import *` and the top-level `constraint` module now only expose the public classes and functions, and no longer internal helpers and imported modules such as `constraint.re`.
- Deprecated `constraint.parser.is_or_evals_to_number` and `constraint.parser.extract_operators`, which are no longer used by the parser.
- Documented the three ways of writing constraints (strings, built-in constraints, functions) and how they differ, among which how floats are compared.
- Aligned the Cython version of the development dependencies with the one required for building.
- Rewrote the parser for string constraints to work on the syntax tree of the expression instead of on its text. The same forms are mapped to built-in constraints as before, now independent of whitespace and brackets, and also with numbers on the side of the variables (e.g. `x + y - 1 <= 3`) or a constant expression on the other side (e.g. `x * y <= 2 * 3`).
- Fixed string constraints in which a variable recurs in a sum or product compared to another variable (e.g. `x + x >= y`, `x * x >= y`) dropping valid solutions; these are now evaluated as written.
- Fixed string constraints without variables (e.g. `1 < 2`) raising a `TypeError`.
- Floats are now compared at 14 significant digits and at most 12 decimals, instead of at 10 decimals, in the built-in sum and product constraints and in string constraints. This absorbs the representation error of floats at any magnitude (e.g. `a + b == 1000000.3` with 1000000.1 and 0.2, which was rejected) and tells apart small values that were treated as equal (e.g. `a < 1` now accepts 0.99999999999, and values below 1e-10 are no longer treated as zero). Results only change for values that differ beyond the 10th decimal or that are larger than about 100000.
- Floats are now compared at the same precision in every string constraint, also when it is evaluated as a function instead of mapped to a built-in constraint, so that e.g. `a + b == c` and `2 * a + b == c` treat `0.1 + 0.2 == 0.3` alike. Constraints given as Python functions are evaluated as written.
- `VariableExactSumConstraint` now reuses domain bounds during preprocessing and updates running totals for integer sums, including negative weights.
- Fixed built-in sum and product constraints rounding the sum or product but not the bound or target they compare it to, which dropped valid solutions for floats with many decimals (e.g. `ExactSumConstraint(1 / 3)` on a variable with value `1 / 3`, or `x <= y` with both `1 / 3`).
- Fixed `VariableMinSumConstraint` and `VariableMaxSumConstraint` dropping valid solutions on floats while preprocessing (e.g. `a + b <= c` with 0.1, 0.2 and 0.3).
- Fixed string constraints being parsed and added again on every solve, which slowed down repeated solves and prevented switching to or from `ParallelSolver(process_mode=True)`.
- Fixed string constraints with `%`, function calls such as `min()` and `abs()`, and keywords such as `not` being compiled to sum or product constraints or raising a `ValueError`; these are now evaluated as written.
- Fixed chained comparisons in string constraints being split incorrectly without whitespace (e.g. `3>=x>=y`) or with `!=` (e.g. `x != y != z` no longer requires `x != z`).
- Fixed strict comparisons (`<`, `>`) in string constraints being treated as inclusive for numbers from 16384 upwards.
- Fixed single-variable string constraints that are evaluated as a function raising a `NotImplementedError` with `ParallelSolver(process_mode=True)`.
- Fixed `MaxProdConstraint`, `ExactProdConstraint`, `VariableExactSumConstraint` and the `Variable*ProdConstraint`s dropping valid solutions because of floating-point rounding, and `VariableMinProdConstraint` and `VariableMaxProdConstraint` not rounding the product like the other constraints.
- Fixed the warning for `ParallelSolver` in thread mode being shown with free-threading instead of without.
- Compute integer bounds for fixed-target sum constraints in a linear number of variable visits during preprocessing (#133).
- Honor single-variable order in getSolutionsOrderedList (#131)
- Compute bounds for variable-target products without enumerating all endpoint combinations (#129).
- Fixed string constraints such as `a + b - c == d`, `-a + b == c` and `a ** b == c` being compiled to variable sum or product constraints that ignore the `-` or `**` operator (#124).
- Preserve Python division semantics in parsed string constraints instead of rewriting them as products (#121).
- Fix #118: preserve valid signed, zero, and fractional product solutions in fixed-bound exact and maximum constraints (#119).
- Fixed #127: `ExactSumConstraint`, `MinSumConstraint` and `MaxSumConstraint` no longer drop valid solutions because of floating-point rounding (#128).
- Fixed `VariableExactSumConstraint` with multipliers dropping valid solutions when weighted terms can be negative (#123).
- Fixed a `ValueError` from the preprocessing of the sum constraints and the `Variable*` sum and product constraints when a domain is already empty (#125, follow-up to #103).
- Fixed `Problem.reset()` retaining string constraints from the previous problem (#126).

### Version 2.9.0
- Released: 2026-11-27
- Issues / Enhancements:
  - Implemented #60: Solution iterator for the `RecursiveBacktrackingSolver` (by @harmehak0173)
  - Expanded range of Linux wheels
  - Updated Poetry setup
  - Updated dependencies
  - Improved workflows

### Version 2.8.0
- Released: 2026-11-25
- Issues / Enhancements:
  - Added Python 3.15 support
  - Fixed #113: preserve valid solutions when fixed-bound sum constraints use negative multipliers (by @xiehuanyi)
  - Cythonized with new version
  - Updated dependencies
  - Prevents downstream eMudhra CA roots vulnerability
  - Wheels: added `musllinux_1_2`; Switched from `manylinux_2_35` to `manylinux_2_34`

### Version 2.7.3
- Released: 2026-08-18
- Issues / Enhancements:
  - Expanded support for wheels to match more Linux targets

### Version 2.7.2
- Released: 2026-08-18
- Issues / Enhancements:
  - Expanded support for wheels to match more macOS targets

### Version 2.7.1
- Released: 2026-08-17
- Issues / Enhancements:
  - Expanded support for wheels to match more macOS targets
  - The included examples are now part of the tests, resolving issue #18

### Version 2.7.0
- Released: 2026-08-14
- Issues / Enhancements:
  - Added ARM-wheels for Ubuntu and Windows. 
  - Bumped version numbers of build system, e.g. Python versions and GitHub Actions.
  - Cythonized with new version.
  - Updated several development and documentation dependencies.
  - Dropped no longer needed testing dependency. 

### Version 2.6.0
- Released: 2026-06-29
- Issues / Enhancements:
  - Improved type specification.
  - Resolved issue #108 relating to pruning (thank you @gaoflow). 
  - Various minor improvements.
  - Updated build and documentation dependencies.
  - Dropped Python 3.9 & 3.10 support.

### Version 2.5.0
- Released: 2026-01-08
- Issues / Enhancements:
  - Added Python 3.14 support.
  - Resolved issue #103 relating to pruning.
  - Various minor improvements.

### Version 2.4.0
- Released: 2025-07-23
- Issues / Enhancements:
  - `MinSumConstraint` is now much faster thanks to preprocessing.
  - Variables values can be instantiated with any type that can be iterable, such as sets.
  - Two issues (#13 and #65) relating to the examples have been resolved.
  - Various minor improvements.

### Version 2.3.0

- Released: 2025-06-17
- Issues / Enhancements:
  - Python Constraint now has an entirely new type of built-in constraints, allowing comparisons with variables on both sides to be evaluated much more efficiently.
  - Constraint rewriting has been extended to include minus and division operators.
  - Rewriting of restrictions with less-than or greater-than operators now supports floats as well.
  - Tests have been extended and amended to reflect changes introduced.
  - Documentation has been extended and amended to reflect changes introduced.
  - Various minor bugs have been resolved.

### Version 2.2.0

- Released: 2025-03-25
- Issues / Enhancements:
  - Automatic performance benchmarking and validation with real-world cases and automatic reporting (see [#93](https://github.com/python-constraint/python-constraint/pull/93)).
  - Preparations for free-threading (no GIL) capabilities (see [#94](https://github.com/python-constraint/python-constraint/pull/94)).
  - Removed NumPy dependency in micro benchmarks, updated dependencies, and optimized test interfaces.
  - Changed development status from Beta to Production / Stable.

### Version 2.1.0

- Released: 2025-02-11
- Issues / Enhancements (see [#91](https://github.com/python-constraint/python-constraint/pull/91) for more details):
  - Implemented a new string format for constraints, that is automatically parsed to constraint types (currently in beta, please report issues)
  - Implemented a new `ParallelSolver` with both Thread and Process mode (currently experimental)
  - Added Python 3.13 and experimental 3.14 support

### Version 2.0.0

- Released: 2025-01-29
- Maintainer: Floris-Jan Willemsen <fjwillemsen97@gmail.com>
- Issues / Enhancements:
  - Cythonized the package
  - Added the `OptimizedBacktracking` solver based on [issue #62](https://github.com/python-constraint/python-constraint/issues/62)
  - Added type-hints to improve Cythonization
  - Added the MaxProd and MinProd constraints
  - Improved pre-processing for the MaxSum constraint
  - Optimized the Function constraint
  - Added `getSolutionsOrderedList` and `getSolutionsAsListDict` functions for efficient result shaping
  - Overall optimization of common bottlenecks
  - Split the codebase into multiple files for convenience
  - Switched from `setup.py` to `pyproject.toml`
  - Added `nox` for testing against all supported Python versions 
  - Added `ruff` for codestyle testing
  - Achieved and requires test coverage of at least 80%
  - Moved the documentation to GitHub Pages
  - Moved test & publishing automation to GitHub Actions
  - Switched dependency & build system to Poetry
  - Dropped Python 3.4, 3.5, 3.6, 3.7, 3.8 support

### Version 1.4.0

- Released: 2018-11-05
- Issues / Enhancements:
  - Add tests around `SomeNotInSetConstraint.`
  - Minor `README` fixes
  - Fix `dict.keys()` issue with Python 3 and add some unit tests
  - Drop Python 3.3 support

### Version 1.3.1

- Released: 2017-03-31
- Issues / Enhancements:
  - Better `README` rendering (using reStructuredText)

### Version 1.3

- Released: 2017-03-31
- Maintainer: Sébastien Celles <s.celles@gmail.com>
- Issues / Enhancements:
  - Original code forked from https://labix.org/python-constraint
  - Publish on Github
  - Python 2 / 3 support
  - Remove Python 2.6 support
  - Unit tests and continuous integration
  - Create a registered pip instalable package
  - PEP8

### Initial development

- Author: Gustavo Biemeyer <gustavo@niemeyer.net>
- URL: https://labix.org/python-constraint
