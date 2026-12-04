
#!/usr/bin/env python3

"""
V4 STRUCTURAL AUDIT ENGINE
Phase I - Step 4

Tests candidate gauge-algebra structures against common
mathematical consistency requirements.

No physical identities are assigned to F, G or W.

Input conventions:
    f[(a,b,c)] = structure constant f_ab^c

    K = invariant kinetic metric as a SymPy matrix

    rho = list of representation matrices, one per generator

    sectors = {"F": [indices], "G": [indices], "W": [indices]}

Run:
    python -m pip install sympy
    python v4_structure_audit.py

Exact arithmetic is preferred.
"""

from itertools import combinations
from collections import defaultdict

import sympy as sp


# ============================================================
# 1. MODEL DECLARATION
# ============================================================

MODEL_DATA = {
    # Do not select a physical interpretation without evidence.
    "candidate_mode": "undecided",

    # Algebra dimension. None means not yet specified.
    "dimension": None,

    # Sparse structure constants:
    # {(a, b, c): exact_coefficient}
    "structure_constants": {},

    # Proposed generator sectors.
    # Example:
    # {"F": [0, 1, 2], "G": [3, 4, 5], "W": [6, 7, 8]}
    "sectors": {},

    # SymPy matrix K_AB, if known.
    "kinetic_metric": None,

    # Optional matter representations.
    # Example:
    # {"psi": [rho_0, rho_1, ...], "H": [...]}
    "representations": {},
}


# ============================================================
# 2. BASIC UTILITIES
# ============================================================

def exact_zero(value):
    return sp.simplify(value) == 0


def cleaned(vector):

    return {
        index: sp.simplify(value)
        for index, value in vector.items()
        if not exact_zero(value)
    }


class StructuralAudit:

    def __init__(self, dimension, structure_constants):

        self.n = dimension
        self.f = structure_constants

        if self.n <= 0:
            raise ValueError("Algebra dimension must be positive.")

        for (a, b, c), value in self.f.items():

            if not all(
                isinstance(x, int) and 0 <= x < self.n
                for x in (a, b, c)
            ):
                raise ValueError(
                    f"Invalid structure-constant index: {(a,b,c)}"
                )

            if not exact_zero(value) and not sp.sympify(value).is_finite:
                raise ValueError(
                    f"Non-finite structure constant: {(a,b,c)}"
                )

    def bracket(self, a, b):

        result = {}

        for c in range(self.n):

            value = self.f.get((a, b, c), 0)

            if not exact_zero(value):
                result[c] = value

        return result

    def bracket_vector(self, vector, generator):

        result = defaultdict(lambda: 0)

        for a, coefficient in vector.items():

            for c, value in self.bracket(a, generator).items():

                result[c] += coefficient * value

        return cleaned(result)


# ============================================================
# 3. ANTISYMMETRY
# ============================================================

def check_antisymmetry(A):

    failures = []

    for a in range(A.n):
        for b in range(A.n):
            for c in range(A.n):

                first = A.f.get((a, b, c), 0)
                reverse = A.f.get((b, a, c), 0)

                if not exact_zero(first + reverse):
                    failures.append((a, b, c))

    return len(failures) == 0, failures


# ============================================================
# 4. JACOBI IDENTITY
# ============================================================

def check_jacobi(A):

    checked = 0
    failures = []

    for a, b, c in combinations(range(A.n), 3):

        # [[Ta,Tb],Tc]
        first = A.bracket_vector(
            A.bracket(a, b), c
        )

        # [[Tb,Tc],Ta]
        second = A.bracket_vector(
            A.bracket(b, c), a
        )

        # [[Tc,Ta],Tb]
        third = A.bracket_vector(
            A.bracket(c, a), b
        )

        total = defaultdict(lambda: 0)

        for vector in (first, second, third):

            for index, value in vector.items():
                total[index] += value

        total = cleaned(total)

        checked += 1

        if total:
            failures.append((a, b, c, total))

    return len(failures) == 0, checked, failures


# ============================================================
# 5. INVARIANT KINETIC METRIC
# ============================================================

def check_invariant_metric(A, K):

    if K is None:
        return None, "No kinetic metric supplied."

    if K.shape != (A.n, A.n):
        raise ValueError(
            "Kinetic metric shape does not match algebra dimension."
        )

    failures = []

    # Symmetry of K.
    if K != K.T:
        return False, "Kinetic metric is not symmetric."

    # Invariance condition:
    #
    # f_ab^d K_dc + f_ac^d K_bd = 0

    for a in range(A.n):
        for b in range(A.n):
            for c in range(A.n):

                first = sum(
                    value * K[d, c]
                    for d, value in A.bracket(a, b).items()
                )

                second = sum(
                    value * K[b, d]
                    for d, value in A.bracket(a, c).items()
                )

                if not exact_zero(first + second):
                    failures.append((a, b, c))

    if failures:
        return False, failures

    return True, "Invariant bilinear form verified."


# ============================================================
# 6. SUBALGEBRA CLOSURE
# ============================================================

def check_subalgebra_closure(A, sectors):

    results = {}

    for name, indices in sectors.items():

        allowed = set(indices)
        failures = []

        for a, b in combinations(indices, 2):

            bracket = A.bracket(a, b)

            outside = set(bracket) - allowed

            if outside:
                failures.append(
                    (a, b, sorted(outside))
                )

        results[name] = {
            "closed": len(failures) == 0,
            "failures": failures,
        }

    return results


# ============================================================
# 7. CROSS-SECTOR COMMUTATION
# ============================================================

def check_cross_sector_commutation(A, sectors):

    names = list(sectors)
    results = {}

    for i, first_name in enumerate(names):

        for second_name in names[i + 1:]:

            nonzero = []

            for a in sectors[first_name]:
                for b in sectors[second_name]:

                    bracket = A.bracket(a, b)

                    if bracket:
                        nonzero.append((a, b, bracket))

            results[
                (first_name, second_name)
            ] = {
                "commute": len(nonzero) == 0,
                "nonzero_brackets": nonzero,
            }

    return results


# ============================================================
# 8. MATTER REPRESENTATION CONSISTENCY
# ============================================================

def check_representation(A, matrices):

    if matrices is None:
        return None, "No representation matrices supplied."

    if len(matrices) != A.n:
        raise ValueError(
            "Representation must supply one matrix per generator."
        )

    shape = matrices[0].shape

    if len(shape) != 2 or shape[0] != shape[1]:
        raise ValueError("Representation matrices must be square.")

    if any(M.shape != shape for M in matrices):
        raise ValueError("Representation matrices have inconsistent shapes.")

    checked = 0
    failures = []

    for a, b in combinations(range(A.n), 2):

        lhs = (
            matrices[a] * matrices[b]
            - matrices[b] * matrices[a]
        )

        rhs = sp.zeros(*shape)

        for c, coefficient in A.bracket(a, b).items():

            rhs += coefficient * matrices[c]

        difference = lhs - rhs

        if difference != sp.zeros(*shape):

            if any(
                not exact_zero(x)
                for x in difference
            ):
                failures.append((a, b))

        checked += 1

    return len(failures) == 0, {
        "checked_pairs": checked,
        "failures": failures,
    }


# ============================================================
# 9. DECLARATION AUDIT
# ============================================================

def report_unresolved():

    print()
    print("V4 STRUCTURAL AUDIT")
    print("=" * 68)

    print("Candidate mode:", MODEL_DATA["candidate_mode"])

    requirements = {
        "Algebra dimension": MODEL_DATA["dimension"],
        "Structure constants": MODEL_DATA["structure_constants"],
        "Sector assignments": MODEL_DATA["sectors"],
        "Kinetic metric": MODEL_DATA["kinetic_metric"],
        "Matter representations": MODEL_DATA["representations"],
    }

    print()
    print("INPUT DECLARATION STATUS")
    print("-" * 68)

    for name, value in requirements.items():

        status = (
            "PROVIDED"
            if value is not None and value != {}
            else "UNRESOLVED"
        )

        print(f"{name:26s}: {status}")

    if MODEL_DATA["candidate_mode"] == "undecided":

        print()
        print("No physical interpretation has been selected.")

    if not MODEL_DATA["structure_constants"]:

        print()
        print("ALGEBRA CHECKS")
        print("-" * 68)
        print("NOT EVALUATED: no actual algebra supplied.")

    print()
    print("No missing field identities have been inferred.")


# ============================================================
# 10. COMPLETE ALGEBRA AUDIT
# ============================================================

# def run_algebra_audit():

#     n = MODEL_DATA["dimension"]
#     f = MODEL_DATA["structure_constants"]

#     if n is None or not f:

#         report_unresolved()
#         return False

#     A = StructuralAudit(n, f)

#     print()
#     print("LIE ALGEBRA VALIDATION")
#     print("=" * 68)

#     # Antisymmetry.
#     passed, failures = check_antisymmetry(A)

#     print(
#         "PASS" if passed else "FAIL",
#         "Structure-constant antisymmetry"
#     )

#     if failures:
#         print("Failures:", failures[:10])

#     if not passed:
#         return False

#     # Jacobi.
#     passed, checked, failures = check_jacobi(A)

#     print(
#         "PASS" if passed else "FAIL",
#         "Jacobi identity"
#     )

#     print("Independent triples:", checked)

#     if failures:
#         print("Failures:", failures[:10])

#     if not passed:
#         return False

#     # Kinetic metric.
#     metric_result, metric_info = check_invariant_metric(
#         A,
#         MODEL_DATA["kinetic_metric"]
#     )

#     if metric_result is None:
#         print("NOT EVALUATED: invariant metric")
#     else:
#         print(
#             "PASS" if metric_result else "FAIL",
#             "Invariant kinetic metric"
#         )

#     # Subalgebra closure.
#     sectors = MODEL_DATA["sectors"]

#     if sectors:

#         closure = check_subalgebra_closure(A, sectors)

#         for name, result in closure.items():

#             print(
#                 "PASS" if result["closed"] else "FAIL",
#                 f"{name} subalgebra closure"
#             )

#     # Cross-sector brackets.
#     if sectors:

#         cross = check_cross_sector_commutation(A, sectors)

#         for pair, result in cross.items():

#             description = (
#                 "commute"
#                 if result["commute"]
#                 else "have nonzero cross-sector brackets"
#             )

#             print(
#                 f"{pair[0]} / {pair[1]}: {description}"
#             )

#     # Matter representations.
#     representations = MODEL_DATA["representations"]

#     for name, matrices in representations.items():

#         passed, info = check_representation(
#             A,
#             matrices
#         )

#         if passed is None:
#             print(f"NOT EVALUATED: {name} representation")
#         else:
#             print(
#                 "PASS" if passed else "FAIL",
#                 f"{name} representation"
#             )
#             print(
#                 "Commutator pairs:",
#                 info["checked_pairs"]
#             )

#     print()
#     print("ALGEBRA AUDIT FINISHED.")

#     return True


def run_algebra_audit():

    n = MODEL_DATA["dimension"]
    f = MODEL_DATA["structure_constants"]
    mode = MODEL_DATA["candidate_mode"]

    if mode == "tensor":
        print("Tensor candidate: Lie-algebra audit is not applicable.")
        print("Use tensor transformation and field-equation tests instead.")
        return None

    if n is None or not f:
        report_unresolved()
        return None

    if mode not in {"independent", "unified"}:
        report_unresolved()
        print("Select a candidate mode before running algebra tests.")
        return None

    A = StructuralAudit(n, f)
    overall = True

    print()
    print("LIE ALGEBRA VALIDATION")
    print("=" * 68)

    passed, failures = check_antisymmetry(A)
    print(
        "PASS" if passed else "FAIL",
        "Structure-constant antisymmetry"
    )
    overall &= passed

    if not passed:
        print("Failures:", failures[:10])
        return False

    passed, checked, failures = check_jacobi(A)
    print("PASS" if passed else "FAIL", "Jacobi identity")
    print("Independent triples:", checked)
    overall &= passed

    if not passed:
        print("Failures:", failures[:10])
        return False

    metric_result, metric_info = check_invariant_metric(
        A, MODEL_DATA["kinetic_metric"]
    )

    if metric_result is None:
        print("NOT EVALUATED: invariant kinetic metric")
    else:
        print(
            "PASS" if metric_result else "FAIL",
            "Invariant kinetic metric"
        )
        overall &= metric_result

    sectors = MODEL_DATA["sectors"]

    if sectors:
        closure = check_subalgebra_closure(A, sectors)

        for name, result in closure.items():
            print(
                "PASS" if result["closed"] else "FAIL",
                f"{name} subalgebra closure"
            )
            overall &= result["closed"]

        cross = check_cross_sector_commutation(A, sectors)

        for pair, result in cross.items():

            if mode == "independent":
                passed = result["commute"]
            else:
                # Nonzero cross-sector brackets are permitted
                # in a larger unified algebra.
                passed = True

            description = (
                "commute"
                if result["commute"]
                else "have nonzero cross-sector brackets"
            )

            print(f"{pair[0]} / {pair[1]}: {description}")

            if mode == "independent":
                print(
                    "PASS" if passed else "FAIL",
                    "Direct-product condition"
                )
                overall &= passed

    for name, matrices in MODEL_DATA["representations"].items():

        passed, info = check_representation(A, matrices)

        if passed is None:
            print(f"NOT EVALUATED: {name} representation")
        else:
            print(
                "PASS" if passed else "FAIL",
                f"{name} representation"
            )
            print("Commutator pairs:", info["checked_pairs"])
            overall &= passed

    print()
    print(
        "ALL SUPPLIED ALGEBRA CHECKS PASSED."
        if overall
        else "ONE OR MORE ALGEBRA CHECKS FAILED."
    )

    return bool(overall)


if __name__ == "__main__":

    if MODEL_DATA["structure_constants"]:
        run_algebra_audit()
    else:
        report_unresolved()
