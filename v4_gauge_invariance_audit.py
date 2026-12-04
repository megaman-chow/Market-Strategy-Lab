
#!/usr/bin/env python3

"""
V4 PHASE I — STEP 7
GAUGE INVARIANCE AUDIT ENGINE

Checks:
    1. Lie algebra representation consistency.
    2. Dual representations.
    3. Invariant gauge kinetic metric.
    4. Scalar-potential invariance.
    5. Yukawa singlet invariance.

Uses an SU(2) demonstration to validate the engine.

Important:
    SU(2) is NOT assigned to the original V4 fields.

Install:
    python -m pip install sympy

Run:
    python v4_gauge_invariance_audit.py
"""

from itertools import combinations, permutations
import sympy as sp

I = sp.I


# ============================================================
# 1. BASIC VALIDATION
# ============================================================

def assert_zero_matrix(M, message):

    if any(sp.simplify(x) != 0 for x in M):
        raise AssertionError(message)


# ============================================================
# 2. REPRESENTATION HOMOMORPHISM
# ============================================================

def verify_representation(structure_constants, matrices,
                          name="representation"):

    n = len(matrices)

    if not matrices:
        raise ValueError("No representation matrices supplied.")

    shape = matrices[0].shape

    if shape[0] != shape[1]:
        raise ValueError("Matrices must be square.")

    if any(M.shape != shape for M in matrices):
        raise ValueError("Inconsistent matrix dimensions.")

    checked = 0

    for a, b in combinations(range(n), 2):

        rhs = sp.zeros(*shape)

        for c in range(n):

            rhs += (
                I
                * structure_constants.get((a, b, c), 0)
                * matrices[c]
            )

        lhs = (
            matrices[a] * matrices[b]
            - matrices[b] * matrices[a]
        )

        assert_zero_matrix(
            lhs - rhs,
            f"{name}: commutator failed at {(a,b)}"
        )

        checked += 1

    return checked


# ============================================================
# 3. DUAL REPRESENTATION
# ============================================================

def dual_representation(matrices):

    return [-M.T for M in matrices]


# ============================================================
# 4. INVARIANT GAUGE KINETIC METRIC
# ============================================================

def verify_invariant_metric(structure_constants, K):

    n = K.rows

    if K.shape != (n, n) or K != K.T:
        raise ValueError("K must be symmetric and square.")

    for d in range(n):
        for a in range(n):
            for b in range(n):

                value = sum(
                    structure_constants.get((d, a, e), 0)
                    * K[e, b]

                    + structure_constants.get((d, b, e), 0)
                    * K[a, e]

                    for e in range(n)
                )

                if sp.simplify(value) != 0:
                    raise AssertionError(
                        f"K invariance failed at {(d,a,b)}"
                    )

    return True


# ============================================================
# 5. INVARIANT POLYNOMIAL
# ============================================================

def verify_polynomial_invariance(
    fields,
    representations,
    polynomial,
    name
):

    """
    Each field is a column of independent symbolic components.

    Infinitesimal transformation:

        delta(phi) = i * theta * T * phi

    For a conjugate field, supply its dual representation.
    """

    if len(fields) != len(representations):
        raise ValueError("Every field needs a representation.")

    n_generators = len(representations[0])

    if any(
        len(rep) != n_generators
        for rep in representations
    ):
        raise ValueError("Generator bases do not match.")

    for A in range(n_generators):

        variation = 0

        for field, rep in zip(fields, representations):

            if rep[A].shape != (field.rows, field.rows):
                raise ValueError("Field dimension mismatch.")

            delta = I * rep[A] * field

            variation += sum(
                sp.diff(polynomial, field[i]) * delta[i]
                for i in range(field.rows)
            )

        if sp.simplify(sp.expand(variation)) != 0:

            raise AssertionError(
                f"{name}: nonzero variation for generator {A}"
            )

    return True


# ============================================================
# 6. SU(2) DEMONSTRATION
# ============================================================

def su2_demo():

    sigma = [
        sp.Matrix([[0, 1], [1, 0]]),

        sp.Matrix([
            [0, -I],
            [I, 0]
        ]),

        sp.Matrix([
            [1, 0],
            [0, -1]
        ]),
    ]

    T = [s / 2 for s in sigma]

    # [T_a,T_b] = i epsilon_abc T_c

    structure_constants = {}

    for p in permutations(range(3)):

        inversions = sum(
            p[i] > p[j]
            for i in range(3)
            for j in range(i + 1, 3)
        )

        structure_constants[p] = (-1) ** inversions

    # Fundamental representation.
    verify_representation(
        structure_constants,
        T,
        "fundamental"
    )

    # Dual representation.
    Tdual = dual_representation(T)

    verify_representation(
        structure_constants,
        Tdual,
        "dual"
    )

    # Invariant adjoint kinetic metric.
    verify_invariant_metric(
        structure_constants,
        sp.eye(3)
    )

    # --------------------------------------------------------
    # Scalar potential: (Hbar H)^2
    # --------------------------------------------------------

    Hbar = sp.Matrix(sp.symbols("hb0:2"))
    H = sp.Matrix(sp.symbols("h0:2"))

    scalar_product = (Hbar.T * H)[0]

    V = scalar_product ** 2

    verify_polynomial_invariance(
        [Hbar, H],
        [Tdual, T],
        V,
        "scalar potential"
    )

    # --------------------------------------------------------
    # Yukawa interaction:
    #
    # bar(psi_L) H psi_R
    #
    # psi_R is a singlet.
    # --------------------------------------------------------

    bar_psi = sp.Matrix(sp.symbols("b0:2"))
    H_yukawa = sp.Matrix(sp.symbols("H0:2"))
    psi_R = sp.Matrix([sp.Symbol("chi")])

    singlet_rep = [
        sp.zeros(1, 1)
        for _ in range(3)
    ]

    Yukawa = (
        (bar_psi.T * H_yukawa)[0]
        * psi_R[0]
    )

    verify_polynomial_invariance(
        [bar_psi, H_yukawa, psi_R],
        [Tdual, T, singlet_rep],
        Yukawa,
        "Yukawa interaction"
    )

    print("PASS: Fundamental representation")
    print("PASS: Dual representation")
    print("PASS: Gauge kinetic metric")
    print("PASS: Scalar potential")
    print("PASS: Yukawa singlet")

    print()
    print("DEMONSTRATION ONLY:")
    print("SU(2) has not been assigned to V4 F/G/W.")


# ============================================================
# 7. MAIN
# ============================================================

def main():

    print()
    print("V4 GAUGE INVARIANCE AUDIT")
    print("=" * 64)

    print("Original V4 assignments:")
    print("  F: unresolved")
    print("  G: unresolved")
    print("  W: unresolved")
    print("  psi: representations unresolved")
    print("  H: representation unresolved")

    print()
    print("Running mathematical validation example...")

    su2_demo()

    print()
    print("ENGINE VALIDATION COMPLETED.")
    print("V4 physical compatibility remains to be established.")


if __name__ == "__main__":
    main()
