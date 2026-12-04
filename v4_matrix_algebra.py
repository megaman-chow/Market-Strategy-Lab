
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional

import sympy as sp


# ============================================================
# V4 MATRIX ALGEBRA ENGINE
# SU(N), SO(N), compact Sp(2N)
#
# Convention:
#   [T_a, T_b] = f[a,b,c] T_c
#   -2 Tr(T_a T_b) = delta_ab
#
# All calculations use exact SymPy expressions.
# ============================================================

I = sp.I
Matrix = sp.Matrix
Vector = Dict[int, sp.Expr]


def matrix_unit(n: int, i: int, j: int) -> sp.Matrix:
    """Return the n x n matrix E_ij."""
    result = sp.zeros(n, n)
    result[i, j] = 1
    return result


def matrix_is_zero(matrix: sp.Matrix) -> bool:
    return all(
        sp.simplify(value) == 0
        for value in matrix
    )


def compact_su_generators(n: int):
    """
    Construct an orthonormal anti-Hermitian basis for su(N).

    -2 Tr(T_a T_b) = delta_ab
    """

    if not isinstance(n, int) or isinstance(n, bool) or n < 2:
        raise ValueError("SU(N) requires integer N >= 2.")

    generators = []
    labels = []

    for i in range(n):
        for j in range(i + 1, n):

            eij = matrix_unit(n, i, j)
            eji = matrix_unit(n, j, i)

            # Real antisymmetric generator
            generators.append((eij - eji) / 2)
            labels.append(f"S_{i}_{j}")

            # Imaginary symmetric generator
            generators.append(I * (eij + eji) / 2)
            labels.append(f"A_{i}_{j}")

    # Traceless diagonal generators
    for k in range(1, n):

        diagonal = sp.zeros(n, n)

        for i in range(k):
            diagonal[i, i] = 1

        diagonal[k, k] = -k

        generator = (
            I * diagonal /
            sp.sqrt(2 * k * (k + 1))
        )

        generators.append(generator)
        labels.append(f"H_{k}")

    return generators, labels


def compact_so_generators(n: int):
    """
    Construct an orthonormal basis for so(N).

    Generators are real antisymmetric matrices.
    """

    if not isinstance(n, int) or isinstance(n, bool) or n < 2:
        raise ValueError("SO(N) requires integer N >= 2.")

    generators = []
    labels = []

    for i in range(n):
        for j in range(i + 1, n):

            generator = (
                matrix_unit(n, i, j)
                - matrix_unit(n, j, i)
            ) / 2

            generators.append(generator)
            labels.append(f"L_{i}_{j}")

    return generators, labels


def compact_u_generators(n: int):
    """Construct a basis for u(N), used by Sp(2N)."""

    if n < 1:
        raise ValueError("U(N) requires N >= 1.")

    if n == 1:
        generators, labels = [], []
    else:
        generators, labels = compact_su_generators(n)

    identity_generator = (
        I * sp.eye(n) / sp.sqrt(2 * n)
    )

    generators.append(identity_generator)
    labels.append("U_1")

    return generators, labels


def compact_sp_generators(n: int):
    """
    Construct a basis for compact sp(2N) = usp(2N).

    Matrix form:

        X = [ A    B  ]
            [ -B*  A* ]

    where:
        A^dagger = -A
        B^T = B

    The resulting basis is orthonormal under
        -2 Tr(T_a T_b) = delta_ab.
    """

    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("Sp(2N) requires integer N >= 1.")

    zero = sp.zeros(n, n)

    generators = []
    labels = []

    # --------------------------------------------------------
    # A-block: diag(A, A*) / sqrt(2)
    # --------------------------------------------------------

    a_generators, a_labels = compact_u_generators(n)

    for a, label in zip(a_generators, a_labels):

        a = a / sp.sqrt(2)

        top = a.row_join(zero)
        bottom = zero.row_join(a.conjugate())

        generators.append(top.col_join(bottom))
        labels.append(f"A_{label}")

    # --------------------------------------------------------
    # B-block: [[0, B], [-B*, 0]]
    #
    # B must be complex symmetric.
    # --------------------------------------------------------

    for i in range(n):

        # Real diagonal symmetric component
        b = matrix_unit(n, i, i) / 2

        x = sp.zeros(2 * n, 2 * n)
        x[:n, n:] = b
        x[n:, :n] = -b.conjugate()

        generators.append(x)
        labels.append(f"B_D_{i}")

        # Imaginary diagonal symmetric component
        b = I * matrix_unit(n, i, i) / 2

        x = sp.zeros(2 * n, 2 * n)
        x[:n, n:] = b
        x[n:, :n] = -b.conjugate()

        generators.append(x)
        labels.append(f"B_ID_{i}")

    # Off-diagonal symmetric components
    for i in range(n):
        for j in range(i + 1, n):

            symmetric = (
                matrix_unit(n, i, j)
                + matrix_unit(n, j, i)
            )

            components = [
                (
                    symmetric / (2 * sp.sqrt(2)),
                    f"B_S_{i}_{j}"
                ),
                (
                    I * symmetric / (2 * sp.sqrt(2)),
                    f"B_IS_{i}_{j}"
                )
            ]

            for b, label in components:

                x = sp.zeros(2 * n, 2 * n)
                x[:n, n:] = b
                x[n:, :n] = -b.conjugate()

                generators.append(x)
                labels.append(label)

    return generators, labels


@dataclass
class TestResult:
    name: str
    passed: bool
    detail: str


class CompactMatrixLieAlgebra:

    def __init__(
        self,
        name: str,
        generators: List[sp.Matrix],
        labels: List[str]
    ):

        if not generators:
            raise ValueError("Generator basis cannot be empty.")

        if len(generators) != len(labels):
            raise ValueError("Generator/label count mismatch.")

        if len(set(labels)) != len(labels):
            raise ValueError("Generator labels must be unique.")

        self.name = name
        self.generators = generators
        self.labels = labels

        self.dimension = len(generators)
        self.matrix_size = generators[0].rows

        if any(
            g.shape != (self.matrix_size, self.matrix_size)
            for g in generators
        ):
            raise ValueError("All generators must have equal dimensions.")

        self.index = {
            label: i for i, label in enumerate(labels)
        }

        self.structure = {}
        self._extract_structure_constants()

    # --------------------------------------------------------
    # Structure constants
    # --------------------------------------------------------

    def _extract_structure_constants(self):

        n = self.dimension

        for a in range(n):
            for b in range(a + 1, n):

                ta = self.generators[a]
                tb = self.generators[b]

                commutator = ta * tb - tb * ta

                coefficients = {}
                reconstruction = sp.zeros(
                    self.matrix_size,
                    self.matrix_size
                )

                for c, tc in enumerate(self.generators):

                    coefficient = sp.simplify(
                        -2 * sp.trace(tc * commutator)
                    )

                    if coefficient != 0:
                        coefficients[c] = coefficient
                        reconstruction += coefficient * tc

                # Ensure the commutator lies in the proposed algebra.
                residual = commutator - reconstruction

                if not matrix_is_zero(residual):
                    raise ValueError(
                        f"{self.name}: algebra closure failure "
                        f"for generators {a}, {b}."
                    )

                self.structure[(a, b)] = coefficients

                self.structure[(b, a)] = {
                    c: -value
                    for c, value in coefficients.items()
                }

    def get_structure_constants(self, a, b):
        return self.structure.get((a, b), {})

    def nonzero_constant_count(self):
        return sum(
            len(values)
            for (a, b), values in self.structure.items()
            if a < b
        )

    def bracket(self, x: Vector, y: Vector):

        result = {}

        for a, coefficient_a in x.items():
            for b, coefficient_b in y.items():

                for c, coefficient_c in (
                    self.get_structure_constants(a, b).items()
                ):

                    result[c] = sp.simplify(
                        result.get(c, 0)
                        + coefficient_a
                        * coefficient_b
                        * coefficient_c
                    )

        return {
            index: value
            for index, value in result.items()
            if sp.simplify(value) != 0
        }

    # --------------------------------------------------------
    # Matrix-definition checks
    # --------------------------------------------------------

    def check_antihermitian(self):

        for generator in self.generators:

            if not matrix_is_zero(
                generator.conjugate().T + generator
            ):
                return TestResult(
                    "Anti-Hermiticity",
                    False,
                    "At least one generator violates T† = -T."
                )

        return TestResult(
            "Anti-Hermiticity",
            True,
            "All generators satisfy T† = -T."
        )

    def check_traceless(self):

        for generator in self.generators:

            if sp.simplify(sp.trace(generator)) != 0:
                return TestResult(
                    "Tracelessness",
                    False,
                    "At least one generator has nonzero trace."
                )

        return TestResult(
            "Tracelessness",
            True,
            "All generators are traceless."
        )

    def check_real(self):

        for generator in self.generators:

            for value in generator:

                if sp.simplify(sp.im(value)) != 0:
                    return TestResult(
                        "Reality",
                        False,
                        "At least one generator is complex."
                    )

        return TestResult(
            "Reality",
            True,
            "All generators are real."
        )

    def check_symplectic(self):

        n = self.matrix_size // 2

        omega = sp.zeros(2 * n, 2 * n)
        omega[:n, n:] = sp.eye(n)
        omega[n:, :n] = -sp.eye(n)

        for generator in self.generators:

            residual = (
                generator.T * omega
                + omega * generator
            )

            if not matrix_is_zero(residual):
                return TestResult(
                    "Symplectic condition",
                    False,
                    "A generator violates T^T Ω + ΩT = 0."
                )

        return TestResult(
            "Symplectic condition",
            True,
            "All generators preserve the symplectic form."
        )

    def check_orthonormality(self):

        for a, ta in enumerate(self.generators):
            for b, tb in enumerate(self.generators):

                expected = 1 if a == b else 0

                value = sp.simplify(
                    -2 * sp.trace(ta * tb) - expected
                )

                if value != 0:
                    return TestResult(
                        "Basis normalization",
                        False,
                        f"Failure for generator pair {a}, {b}."
                    )

        return TestResult(
            "Basis normalization",
            True,
            "-2 Tr(Ta Tb) = delta_ab."
        )

    # --------------------------------------------------------
    # Algebraic consistency
    # --------------------------------------------------------

    def check_antisymmetry(self):

        for a in range(self.dimension):
            for b in range(self.dimension):
                for c in range(self.dimension):

                    value = (
                        self.get_structure_constants(a, b).get(c, 0)
                        + self.get_structure_constants(b, a).get(c, 0)
                    )

                    if sp.simplify(value) != 0:
                        return TestResult(
                            "Structure antisymmetry",
                            False,
                            f"Failure at {(a, b, c)}."
                        )

        return TestResult(
            "Structure antisymmetry",
            True,
            "All structure constants are antisymmetric."
        )

    def check_jacobi(self):
        """
        Check:
          [Ta,[Tb,Tc]] + [Tb,[Tc,Ta]] + [Tc,[Ta,Tb]] = 0

        Because the Jacobi expression is alternating,
        checking triples a < b < c is sufficient.
        """

        n = self.dimension

        for a in range(n):
            for b in range(a + 1, n):
                for c in range(b + 1, n):

                    total = {}

                    cyclic_triples = [
                        (a, b, c),
                        (b, c, a),
                        (c, a, b)
                    ]

                    for x, y, z in cyclic_triples:

                        inner = self.get_structure_constants(y, z)

                        for l, value_inner in inner.items():

                            outer = self.get_structure_constants(x, l)

                            for m, value_outer in outer.items():

                                total[m] = sp.simplify(
                                    total.get(m, 0)
                                    + value_inner * value_outer
                                )

                    if any(
                        sp.simplify(value) != 0
                        for value in total.values()
                    ):
                        return TestResult(
                            "Jacobi identity",
                            False,
                            f"Failure at {(a, b, c)}: {total}"
                        )

        return TestResult(
            "Jacobi identity",
            True,
            f"All {n * (n - 1) * (n - 2) // 6} "
            "independent basis triples verified."
        )

    def check_invariant_metric(self):
        """
        For the orthonormal metric delta_ab, verify:

        f_ab^c delta_cd + f_ac^d delta_bd = 0.
        """

        for a in range(self.dimension):
            for b in range(self.dimension):
                for c in range(self.dimension):

                    value = (
                        self.get_structure_constants(a, b).get(c, 0)
                        + self.get_structure_constants(a, c).get(b, 0)
                    )

                    if sp.simplify(value) != 0:
                        return TestResult(
                            "Invariant metric",
                            False,
                            f"Failure at {(a, b, c)}."
                        )

        return TestResult(
            "Invariant metric",
            True,
            "The orthonormal metric is invariant."
        )

    # --------------------------------------------------------
    # Killing form
    # --------------------------------------------------------

    def adjoint_matrix(self, a):

        matrix = sp.zeros(
            self.dimension,
            self.dimension
        )

        for b in range(self.dimension):

            for c, value in (
                self.get_structure_constants(a, b).items()
            ):

                matrix[c, b] = value

        return matrix

    def killing_form(self):

        adjoint = [
            self.adjoint_matrix(a)
            for a in range(self.dimension)
        ]

        return sp.Matrix(
            self.dimension,
            self.dimension,
            lambda a, b: sp.trace(
                adjoint[a] * adjoint[b]
            )
        )

    def report(self):

        print("\n" + "=" * 65)
        print(f"ALGEBRA: {self.name}")
        print("=" * 65)

        print("Matrix dimension:", self.matrix_size)
        print("Generator count:", self.dimension)
        print("Nonzero structure coefficients:",
              self.nonzero_constant_count())

        tests = [
            self.check_antihermitian(),
            self.check_orthonormality(),
            self.check_antisymmetry(),
            self.check_jacobi(),
            self.check_invariant_metric()
        ]

        for test in tests:
            status = "PASS" if test.passed else "FAIL"
            print(f"{status}: {test.name}")
            print("     ", test.detail)

        killing = self.killing_form()

        print("\nKilling form eigenvalues:")
        print(killing.eigenvals())

        return tests


# ============================================================
# GROUP FACTORIES
# ============================================================

def build_group(group: str, n: int):

    group = group.upper()

    if group == "SU":
        generators, labels = compact_su_generators(n)
        name = f"SU({n})"
        expected = n * n - 1
        rank = n - 1

    elif group == "SO":
        generators, labels = compact_so_generators(n)
        name = f"SO({n})"
        expected = n * (n - 1) // 2
        rank = n // 2

    elif group == "SP":
        generators, labels = compact_sp_generators(n)
        name = f"Sp({2 * n})"
        expected = n * (2 * n + 1)
        rank = n

    else:
        raise ValueError(
            "Supported groups: SU, SO, SP."
        )

    algebra = CompactMatrixLieAlgebra(
        name,
        generators,
        labels
    )

    if algebra.dimension != expected:
        raise RuntimeError(
            f"{name}: dimension mismatch. "
            f"Expected {expected}, obtained {algebra.dimension}."
        )

    algebra.rank = rank

    return algebra


# ============================================================
# GROUP-SPECIFIC VALIDATION
# ============================================================

def validate_group(group: str, n: int):

    algebra = build_group(group, n)

    tests = algebra.report()

    if group.upper() == "SU":
        tests.append(algebra.check_traceless())

    elif group.upper() == "SO":
        tests.append(algebra.check_real())

    elif group.upper() == "SP":
        tests.append(algebra.check_symplectic())

    print("\nGROUP DEFINITION TESTS")

    for test in tests[-1:]:

        status = "PASS" if test.passed else "FAIL"
        print(f"{status}: {test.name}")
        print("     ", test.detail)

    if not all(test.passed for test in tests):
        raise RuntimeError(
            f"{algebra.name}: validation failed."
        )

    print("\nSUMMARY")
    print("Group:", algebra.name)
    print("Dimension:", algebra.dimension)
    print("Rank:", algebra.rank)
    print("All tests passed.")

    return algebra


# ============================================================
# RUN BASELINE TESTS
# ============================================================

def main():

    candidates = [
        ("SU", 2),
        ("SU", 3),
        ("SO", 3),
        ("SO", 4),
        ("SO", 5),
        ("SP", 1),
        ("SP", 2),
        ("SP", 3)
    ]

    results = {}

    for group, n in candidates:

        print("\n\nVALIDATING", group, n)

        results[f"{group}_{n}"] = validate_group(group, n)

    print("\n\n" + "#" * 65)
    print("V4 MATRIX ALGEBRA VALIDATION COMPLETE")
    print("#" * 65)

    return results


if __name__ == "__main__":
    main()
