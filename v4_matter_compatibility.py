
#!/usr/bin/env python3

"""
V4 MATTER COMPATIBILITY ENGINE
Phase I - Step 5

Tests:
    1. Lie-algebra representation homomorphisms.
    2. Dual representations.
    3. Trilinear invariant tensors.
    4. Yukawa interaction compatibility.

Convention:
    delta(phi) = rho(T_A) * phi

For a tensor C_ijk defining

    I = C_ijk phi1_i phi2_j phi3_k

invariance requires:

    delta_A I = 0

Dependencies:
    sympy

Run:
    python -m pip install sympy
    python v4_matter_compatibility.py

The built-in SU(2) test is only a demonstration.
It does not assign SU(2) to the original V4 fields.
"""

from collections import defaultdict
from itertools import combinations

import sympy as sp


# ============================================================
# 1. EXACT ARITHMETIC UTILITIES
# ============================================================

def zero(value):
    return sp.simplify(value) == 0


def zero_matrix(M):
    return all(zero(x) for x in M)


def clean_tensor(tensor):

    return {
        key: sp.simplify(value)
        for key, value in tensor.items()
        if not zero(value)
    }


# ============================================================
# 2. REPRESENTATION HOMOMORPHISM
# ============================================================

def verify_representation(
    structure_constants,
    representation,
    algebra_dimension=None
):
    """
    Check:

        [rho(T_A), rho(T_B)]
          = f_AB^C rho(T_C)

    structure_constants:
        {(A, B, C): coefficient}

    representation:
        [rho(T_0), rho(T_1), ...]

    Returns a detailed report.
    """

    if algebra_dimension is None:
        algebra_dimension = len(representation)

    if len(representation) != algebra_dimension:
        raise ValueError(
            "One matrix is required per algebra generator."
        )

    shape = representation[0].shape

    if shape[0] != shape[1]:
        raise ValueError("Representation matrices must be square.")

    if any(M.shape != shape for M in representation):
        raise ValueError("Representation matrix dimensions differ.")

    failures = []
    checked = 0

    for A, B in combinations(
        range(algebra_dimension), 2
    ):

        lhs = (
            representation[A] * representation[B]
            -
            representation[B] * representation[A]
        )

        rhs = sp.zeros(*shape)

        for C in range(algebra_dimension):

            coefficient = structure_constants.get(
                (A, B, C), 0
            )

            if not zero(coefficient):
                rhs += coefficient * representation[C]

        checked += 1

        if not zero_matrix(lhs - rhs):
            failures.append((A, B))

    return {
        "passed": not failures,
        "checked_pairs": checked,
        "failures": failures,
    }


# ============================================================
# 3. DUAL REPRESENTATION
# ============================================================

def dual_representation(representation):
    """
    For a representation rho(T), the dual representation is:

        rho_dual(T) = -rho(T)^T

    This is the Lie-algebra action on the dual vector space.
    """

    return [
        -M.T
        for M in representation
    ]


# ============================================================
# 4. TRILINEAR INVARIANT TENSOR
# ============================================================

def verify_trilinear_invariant(
    rep1,
    rep2,
    rep3,
    tensor
):
    """
    Test a sparse tensor C_ijk.

    The associated polynomial is:

        I = sum C_ijk phi1_i phi2_j phi3_k

    Under:

        delta(phi_r) = rho_r(T_A) phi_r

    the invariance condition is:

        sum_i rho1[i,a] C[i,j,k]
      + sum_j rho2[j,b] C[i,j,k]
      + sum_k rho3[k,c] C[i,j,k]
      = 0

    for every generator and every component triple.

    tensor:
        {(i,j,k): exact coefficient}
    """

    if not rep1 or not rep2 or not rep3:
        raise ValueError("All three representations are required.")

    n_generators = len(rep1)

    if not (
        len(rep2) == n_generators
        and len(rep3) == n_generators
    ):
        raise ValueError(
            "All representations must use the same algebra basis."
        )

    n1 = rep1[0].rows
    n2 = rep2[0].rows
    n3 = rep3[0].rows

    for matrix in rep1:
        if matrix.shape != (n1, n1):
            raise ValueError("Invalid first representation matrix.")

    for matrix in rep2:
        if matrix.shape != (n2, n2):
            raise ValueError("Invalid second representation matrix.")

    for matrix in rep3:
        if matrix.shape != (n3, n3):
            raise ValueError("Invalid third representation matrix.")

    for (i, j, k), value in tensor.items():

        if not (
            0 <= i < n1
            and 0 <= j < n2
            and 0 <= k < n3
        ):
            raise ValueError(
                f"Tensor index out of range: {(i,j,k)}"
            )

        if not sp.sympify(value).is_finite:
            raise ValueError(
                f"Non-finite tensor coefficient: {(i,j,k)}"
            )

    failures = []

    for A in range(n_generators):

        rho1 = rep1[A]
        rho2 = rep2[A]
        rho3 = rep3[A]

        residual = defaultdict(lambda: 0)

        for (i, j, k), coefficient in tensor.items():

            if zero(coefficient):
                continue

            # Variation of the first field.
            for a in range(n1):

                residual[(a, j, k)] += (
                    rho1[i, a] * coefficient
                )

            # Variation of the second field.
            for b in range(n2):

                residual[(i, b, k)] += (
                    rho2[j, b] * coefficient
                )

            # Variation of the third field.
            for c in range(n3):

                residual[(i, j, c)] += (
                    rho3[k, c] * coefficient
                )

        residual = clean_tensor(residual)

        if residual:

            failures.append({
                "generator": A,
                "nonzero_components": len(residual),
                "examples": list(residual.items())[:5],
            })

    return {
        "passed": not failures,
        "generators_checked": n_generators,
        "tensor_entries": len(tensor),
        "failures": failures,
    }


# ============================================================
# 5. YUKAWA COMPATIBILITY
# ============================================================

def verify_yukawa_interaction(
    structure_constants,
    rho_left,
    rho_higgs,
    rho_right,
    yukawa_tensor
):
    """
    Test the interaction:

        bar(psi_L) H psi_R

    The conjugate/dual left-handed representation is used:

        rho(bar(psi_L)) = -rho(psi_L)^T

    The invariant tensor must then be compatible with:

        R_left^* tensor R_H tensor R_right

    The tensor's index order is:

        (bar-psi_L, H, psi_R)
    """

    dual_left = dual_representation(rho_left)

    left_test = verify_representation(
        structure_constants,
        dual_left
    )

    higgs_test = verify_representation(
        structure_constants,
        rho_higgs
    )

    right_test = verify_representation(
        structure_constants,
        rho_right
    )

    invariant_test = verify_trilinear_invariant(
        dual_left,
        rho_higgs,
        rho_right,
        yukawa_tensor
    )

    return {
        "dual_left_representation": left_test,
        "higgs_representation": higgs_test,
        "right_representation": right_test,
        "invariant_tensor": invariant_test,
        "passed": all([
            left_test["passed"],
            higgs_test["passed"],
            right_test["passed"],
            invariant_test["passed"],
        ])
    }


# ============================================================
# 6. DEMONSTRATION: SU(2) FUNDAMENTAL INVARIANT
# ============================================================

def su2_demo():

    """
    A simple validation example.

    SU(2) has:

        2 tensor 2 -> 1 + 3

    The antisymmetric epsilon tensor gives its singlet.

    This example validates the engine, not the identity
    of any V4 field.
    """

    sigma1 = sp.Matrix([
        [0, 1],
        [1, 0]
    ])

    sigma2 = sp.Matrix([
        [0, -sp.I],
        [sp.I, 0]
    ])

    sigma3 = sp.Matrix([
        [1, 0],
        [0, -1]
    ])

    generators = [
        -sp.I * sigma / 2
        for sigma in (sigma1, sigma2, sigma3)
    ]

    # [T_a,T_b] = epsilon_abc T_c

    epsilon = {
        (0, 1, 2): 1,
        (1, 2, 0): 1,
        (2, 0, 1): 1,
        (1, 0, 2): -1,
        (2, 1, 0): -1,
        (0, 2, 1): -1,
    }

    rho_left = generators
    rho_right = generators

    # One-dimensional singlet representation.
    rho_scalar = [
        sp.zeros(1, 1)
        for _ in range(3)
    ]

    # Antisymmetric SU(2) invariant.
    C = {
        (0, 1, 0): 1,
        (1, 0, 0): -1,
    }

    print()
    print("SU(2) ENGINE VALIDATION")
    print("=" * 68)

    left_result = verify_representation(
        epsilon,
        rho_left
    )

    right_result = verify_representation(
        epsilon,
        rho_right
    )

    invariant_result = verify_trilinear_invariant(
        rho_left,
        rho_right,
        rho_scalar,
        C
    )

    print(
        "PASS" if left_result["passed"] else "FAIL",
        "First doublet representation"
    )

    print(
        "PASS" if right_result["passed"] else "FAIL",
        "Second doublet representation"
    )

    print(
        "PASS" if invariant_result["passed"] else "FAIL",
        "Antisymmetric invariant tensor"
    )

    print(
        "Generators checked:",
        invariant_result["generators_checked"]
    )

    print(
        "Invariant tensor entries:",
        invariant_result["tensor_entries"]
    )

    return all([
        left_result["passed"],
        right_result["passed"],
        invariant_result["passed"],
    ])


# ============================================================
# 7. MAIN
# ============================================================

def main():

    print()
    print("V4 MATTER COMPATIBILITY ENGINE")
    print("=" * 68)

    print("Canonical V4 representation assignments:")
    print("  F: unresolved")
    print("  G: unresolved")
    print("  W: unresolved")
    print("  psi_L: unresolved")
    print("  psi_R: unresolved")
    print("  H: unresolved")

    print()
    print("Running independent engine demonstration...")

    passed = su2_demo()

    print()
    print("FINAL RESULT")
    print("=" * 68)

    if passed:
        print("PASS: General representation-checking engine.")
        print("PASS: General invariant-tensor-checking engine.")
    else:
        print("FAIL: Demonstration requires investigation.")

    print()
    print(
        "V4 PHYSICAL MATTER ASSIGNMENTS: NOT YET TESTABLE."
    )


if __name__ == "__main__":
    main()
