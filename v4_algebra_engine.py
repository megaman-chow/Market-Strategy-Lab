
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, Mapping, Tuple

import sympy as sp


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str


Vector = Dict[int, sp.Expr]


class LieAlgebra:
    """
    Finite-dimensional Lie algebra defined by exact structure constants.

    Convention:
        [e_i, e_j] = sum_k f[i,j,k] * e_k
    """

    def __init__(
        self,
        basis: Iterable[str],
        brackets: Mapping[Tuple[str, str], Mapping[str, object]]
    ):
        self.basis = tuple(basis)

        if not self.basis:
            raise ValueError("Basis cannot be empty.")

        if len(set(self.basis)) != len(self.basis):
            raise ValueError("Basis names must be unique.")

        self.index = {
            name: i for i, name in enumerate(self.basis)
        }

        self.n = len(self.basis)
        self.f: Dict[Tuple[int, int, int], sp.Expr] = {}

        for (left, right), outputs in brackets.items():

            if left not in self.index or right not in self.index:
                raise ValueError("Unknown generator.")

            i = self.index[left]
            j = self.index[right]

            if i == j and any(
                sp.simplify(v) != 0 for v in outputs.values()
            ):
                raise ValueError("A Lie bracket must satisfy [x,x]=0.")

            for output, coefficient in outputs.items():

                if output not in self.index:
                    raise ValueError(f"Unknown output: {output}")

                k = self.index[output]
                value = sp.sympify(coefficient)

                self._put(i, j, k, value)
                self._put(j, i, k, -value)

    def _put(self, i, j, k, value):

        key = (i, j, k)
        value = sp.simplify(value)

        if key in self.f:
            if sp.simplify(self.f[key] - value) != 0:
                raise ValueError(
                    f"Conflicting structure constant: {key}"
                )

        if value != 0:
            self.f[key] = value

    def coefficient(self, i, j, k):
        return self.f.get((i, j, k), sp.S.Zero)

    def basis_vector(self, name):

        if name not in self.index:
            raise KeyError(name)

        return {self.index[name]: sp.S.One}

    def bracket(self, x: Vector, y: Vector) -> Vector:

        result = {}

        for i, a in x.items():
            for j, b in y.items():

                for k in range(self.n):

                    c = self.coefficient(i, j, k)

                    if c != 0:
                        result[k] = sp.simplify(
                            result.get(k, 0) + a * b * c
                        )

        return {
            k: v for k, v in result.items()
            if sp.simplify(v) != 0
        }

    def check_antisymmetry(self):

        for i in range(self.n):
            for j in range(self.n):
                for k in range(self.n):

                    value = (
                        self.coefficient(i, j, k)
                        + self.coefficient(j, i, k)
                    )

                    if sp.simplify(value) != 0:
                        return CheckResult(
                            "Antisymmetry",
                            False,
                            f"Failure at {(i, j, k)}"
                        )

        return CheckResult(
            "Antisymmetry",
            True,
            "All structure constants are antisymmetric."
        )

    def check_jacobi(self):

        for i in range(self.n):
            ei = {i: sp.S.One}

            for j in range(self.n):
                ej = {j: sp.S.One}

                for k in range(self.n):
                    ek = {k: sp.S.One}

                    terms = [
                        self.bracket(ei, self.bracket(ej, ek)),
                        self.bracket(ej, self.bracket(ek, ei)),
                        self.bracket(ek, self.bracket(ei, ej))
                    ]

                    total = {}

                    for term in terms:
                        for index, value in term.items():
                            total[index] = sp.simplify(
                                total.get(index, 0) + value
                            )

                    if any(
                        sp.simplify(v) != 0
                        for v in total.values()
                    ):
                        return CheckResult(
                            "Jacobi",
                            False,
                            f"Failure for {(i, j, k)}: {total}"
                        )

        return CheckResult(
            "Jacobi",
            True,
            f"All {self.n ** 3} basis triples verified."
        )

    def check_subalgebra(self, names):

        selected = {
            self.index[name] for name in names
        }

        for i in selected:
            for j in selected:

                result = self.bracket(
                    {i: 1},
                    {j: 1}
                )

                outside = {
                    k: v for k, v in result.items()
                    if k not in selected
                }

                if outside:
                    return CheckResult(
                        "Subalgebra closure",
                        False,
                        f"Bracket leaves subspace: {outside}"
                    )

        return CheckResult(
            "Subalgebra closure",
            True,
            f"{len(selected)} generators form a subalgebra."
        )

    def adjoint_matrix(self, i):

        matrix = sp.zeros(self.n, self.n)

        for j in range(self.n):
            for k in range(self.n):
                matrix[k, j] = self.coefficient(i, j, k)

        return matrix

    def killing_form(self):

        adjoint = [
            self.adjoint_matrix(i)
            for i in range(self.n)
        ]

        return sp.Matrix(
            self.n,
            self.n,
            lambda i, j: sp.trace(
                adjoint[i] * adjoint[j]
            )
        )

    def check_invariant_metric(self, metric):

        if metric.shape != (self.n, self.n):
            return CheckResult(
                "Metric invariance",
                False,
                "Incorrect metric dimensions."
            )

        for a in range(self.n):
            for b in range(self.n):
                for c in range(self.n):

                    value = sum(
                        self.coefficient(a, b, d) * metric[d, c]
                        + self.coefficient(a, c, d) * metric[b, d]
                        for d in range(self.n)
                    )

                    if sp.simplify(value) != 0:
                        return CheckResult(
                            "Metric invariance",
                            False,
                            f"Failure at {(a, b, c)}"
                        )

        return CheckResult(
            "Metric invariance",
            True,
            "The proposed metric is invariant."
        )


def create_su2_product():

    names = [
        f"{sector}{i}"
        for sector in ("F", "G", "W")
        for i in (1, 2, 3)
    ]

    brackets = {}

    # Three independent SU(2) algebras.
    for offset in (0, 3, 6):

        a, b, c = names[offset:offset + 3]

        brackets[(a, b)] = {c: 1}
        brackets[(b, c)] = {a: 1}
        brackets[(c, a)] = {b: 1}

    return LieAlgebra(names, brackets)


def run_tests():

    algebra = create_su2_product()

    tests = [
        algebra.check_antisymmetry(),
        algebra.check_jacobi(),

        algebra.check_subalgebra(
            ("F1", "F2", "F3")
        ),

        algebra.check_subalgebra(
            ("G1", "G2", "G3")
        ),

        algebra.check_subalgebra(
            ("W1", "W2", "W3")
        ),

        algebra.check_invariant_metric(
            sp.eye(algebra.n)
        )
    ]

    killing = algebra.killing_form()
    negative_killing = -killing

    eigenvalues = negative_killing.eigenvals()

    compact_check = all(
        eigenvalue.is_positive is True
        for eigenvalue in eigenvalues
    )

    tests.append(
        CheckResult(
            "Compact semisimple Killing-form test",
            compact_check,
            f"Eigenvalues of -Killing form: {eigenvalues}"
        )
    )

    print("\nV4 ALGEBRA ENGINE")
    print("=" * 45)

    print("Dimension:", algebra.n)

    for name in ("F1", "G1"):
        print(
            f"Generator {name}:",
            algebra.basis_vector(name)
        )

    print(
        "[F1,F2] =",
        algebra.bracket(
            algebra.basis_vector("F1"),
            algebra.basis_vector("F2")
        )
    )

    print(
        "[F1,G1] =",
        algebra.bracket(
            algebra.basis_vector("F1"),
            algebra.basis_vector("G1")
        )
    )

    print("\nKilling form:")
    sp.pprint(killing)

    print("\nVALIDATION")
    print("-" * 45)

    for test in tests:

        status = "PASS" if test.passed else "FAIL"

        print(f"{status}: {test.name}")
        print(f"       {test.detail}")

    if not all(test.passed for test in tests):
        raise RuntimeError("Algebra validation failed.")

    print("\nAll baseline tests passed.")


if __name__ == "__main__":
    run_tests()
