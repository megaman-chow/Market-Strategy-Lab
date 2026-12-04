#!/usr/bin/env python3
"""
V4 STAGE 16J — EXACT E6 650 SINGLET REDUCTION

Purpose:
  1. Rebuild the E6 cubic d-tensor from the existing implementation.
  2. Construct the exact SU(3)^3 singlet directions S and A.
  3. Evaluate all eight independent potential invariants on X = s*S + a*A.
  4. Derive the exact map to the Babu-Bajc-Susic (BBS) parameters.
  5. Assert that the restricted potential matches the published form.

Dependencies:
  sympy

Required local module:
  v4_e6_cubic_invariant.py

Run:
  python v4_e6_650_singlet_reduction.py
"""

import sympy as sp

import v4_e6_cubic_invariant as cubic


# ============================================================
# 1. SYMBOLS
# ============================================================

s, a = sp.symbols("s a", real=True)

M2 = sp.symbols("M2", real=True)

m1, m2 = sp.symbols("m1 m2", real=True)

lam1, lam2, lam3, lam4, lam5 = sp.symbols(
    "lam1 lam2 lam3 lam4 lam5",
    real=True
)


# ============================================================
# 2. BUILD THE E6 CUBIC TENSOR
# ============================================================

def build_d_tensor():

    groups = cubic.build_e6_generators()

    all_generators = []

    for group in groups:
        all_generators.extend(group.values())

    if len(all_generators) != 78:
        raise AssertionError(
            f"Expected 78 E6 generators, got {len(all_generators)}"
        )

    Q, d, poly = cubic.build_and_verify_cubic(
        all_generators
    )

    if len(d) != 270:
        raise AssertionError(
            f"Expected 270 nonzero d entries, got {len(d)}"
        )

    return d


# ============================================================
# 3. EXACT SU(3)^3 SINGLET DIRECTIONS
# ============================================================

def build_singlets():

    QL = sp.diag(
        *([1] * 9 + [0] * 18)
    )

    QM = sp.diag(
        *([0] * 9 + [1] * 9 + [0] * 9)
    )

    QN = sp.diag(
        *([0] * 18 + [1] * 9)
    )

    S = (
        QL - 2 * QM + QN
    ) / (6 * sp.sqrt(3))

    A = (
        QL - QN
    ) / 6

    assert sp.simplify(sp.trace(S * S)) == sp.Rational(1, 2)
    assert sp.simplify(sp.trace(A * A)) == sp.Rational(1, 2)
    assert sp.simplify(sp.trace(S * A)) == 0

    return S, A


# ============================================================
# 4. DIAGONAL MATRIX REPRESENTATION
# ============================================================

def build_x_diagonal():

    # X = s*S + a*A.
    #
    # The 27-dimensional basis consists of three
    # consecutive 9-dimensional blocks.

    left = (
        s / (6 * sp.sqrt(3))
        + a / 6
    )

    middle = (
        -s / (3 * sp.sqrt(3))
    )

    right = (
        s / (6 * sp.sqrt(3))
        - a / 6
    )

    return (
        [left] * 9
        + [middle] * 9
        + [right] * 9
    )


# ============================================================
# 5. EXACT INVARIANT CONTRACTIONS
# ============================================================

def calculate_invariants(d):

    x = build_x_diagonal()

    # --------------------------------------------------------
    # Trace invariants
    # --------------------------------------------------------

    I2 = sp.expand(
        sum(xi**2 for xi in x)
    )

    I3a = sp.expand(
        sum(xi**3 for xi in x)
    )

    I4a = sp.expand(
        I2**2
    )

    I4b = sp.expand(
        sum(xi**4 for xi in x)
    )

    # --------------------------------------------------------
    # Cubic d-tensor invariant
    #
    # X^i_l X^j_m X^k_n d^lmn d_ijk
    #
    # X is diagonal, so l=i, m=j, n=k.
    # --------------------------------------------------------

    I3b = sp.Integer(0)

    for (i, j, k), value in d.items():

        I3b += (
            value**2
            * x[i]
            * x[j]
            * x[k]
        )

    I3b = sp.expand(I3b)

    # --------------------------------------------------------
    # Quartic lambda_3 invariant
    #
    # (X^2)^k_i (X^2)^l_j D^ij_kl
    #
    # For diagonal X:
    # sum_ijk d_ijk^2 x_i^2 x_j^2
    # --------------------------------------------------------

    I4c = sp.Integer(0)

    for (i, j, k), value in d.items():

        I4c += (
            value**2
            * x[i]**2
            * x[j]**2
        )

    I4c = sp.expand(I4c)

    # --------------------------------------------------------
    # Quartic lambda_4 invariant
    #
    # Define:
    #
    # K_mn = sum_ij d_ijm x_i x_j d_ijn
    #
    # Then:
    #
    # I4d = Tr(K^2)
    #
    # d is symmetric, so K is symmetric.
    # --------------------------------------------------------

    pair_map = {}

    for (i, j, m), value in d.items():

        pair_map.setdefault(
            (i, j), []
        ).append(
            (m, value)
        )

    K = sp.zeros(27, 27)

    for (i, j), entries in pair_map.items():

        for m, value_m in entries:

            for n, value_n in entries:

                K[m, n] += (
                    value_m
                    * value_n
                    * x[i]
                    * x[j]
                )

    I4d = sp.expand(
        sp.trace(K * K)
    )

    # --------------------------------------------------------
    # Quartic lambda_5 invariant
    #
    # X^i_l X^j_m (X^2)^k_n d^lmn d_ijk
    #
    # For diagonal X:
    # sum_ijk d_ijk^2 x_i x_j x_k^2
    # --------------------------------------------------------

    I4e = sp.Integer(0)

    for (i, j, k), value in d.items():

        I4e += (
            value**2
            * x[i]
            * x[j]
            * x[k]**2
        )

    I4e = sp.expand(I4e)

    return {
        "I2": I2,
        "I3a": I3a,
        "I3b": I3b,
        "I4a": I4a,
        "I4b": I4b,
        "I4c": I4c,
        "I4d": I4d,
        "I4e": I4e,
    }


# ============================================================
# 6. FULL POTENTIAL AND REDUCED POTENTIAL
# ============================================================

def build_potentials(inv):

    V650 = (
        M2 * inv["I2"]
        + m1 * inv["I3a"]
        + m2 * inv["I3b"]
        + lam1 * inv["I4a"]
        + lam2 * inv["I4b"]
        + lam3 * inv["I4c"]
        + lam4 * inv["I4d"]
        + lam5 * inv["I4e"]
    )

    m_effective = (
        m1 + 10 * m2
    ) / (4 * sp.sqrt(3))

    lambda_effective = (
        18 * lam1
        + lam2
        + 7 * lam3
        + 34 * lam4
        + 4 * lam5
    ) / 18

    V_reduced = (
        sp.Rational(1, 2)
        * M2
        * (s**2 + a**2)

        - sp.Rational(1, 3)
        * m_effective
        * s
        * (s**2 - 3 * a**2)

        + sp.Rational(1, 4)
        * lambda_effective
        * (s**2 + a**2)**2
    )

    return (
        sp.expand(V650),
        sp.expand(V_reduced),
        sp.simplify(m_effective),
        sp.simplify(lambda_effective)
    )


# ============================================================
# 7. EXACT ASSERTIONS
# ============================================================

def verify_reduction(inv, V650, V_reduced):

    expected = {

        "I2": (
            s**2 + a**2
        ) / 2,

        "I3a": (
            -s * (s**2 - 3*a**2)
            / (12 * sp.sqrt(3))
        ),

        "I3b": (
            -10 * s * (s**2 - 3*a**2)
            / (12 * sp.sqrt(3))
        ),

        "I4a": (
            s**2 + a**2
        )**2 / 4,

        "I4b": (
            s**2 + a**2
        )**2 / 72,

        "I4c": (
            7 * (s**2 + a**2)**2
            / 72
        ),

        "I4d": (
            17 * (s**2 + a**2)**2
            / 36
        ),

        "I4e": (
            s**2 + a**2
        )**2 / 18,
    }

    print()
    print("=" * 76)
    print("EXACT SINGLET INVARIANT REDUCTION")
    print("=" * 76)

    for name, target in expected.items():

        residual = sp.simplify(
            inv[name] - target
        )

        if residual != 0:
            raise AssertionError(
                f"{name} failed: residual = {residual}"
            )

        print(f"PASS {name}: {sp.factor(inv[name])}")

    # Entire potential must match exactly.
    potential_residual = sp.simplify(
        V650 - V_reduced
    )

    if potential_residual != 0:
        raise AssertionError(
            "Full potential does not match the reduced BBS form: "
            + str(potential_residual)
        )

    print()
    print("PASS: V650 - V_reduced = 0 exactly.")


# ============================================================
# 8. MAIN
# ============================================================

def main():

    print("=" * 76)
    print("V4 STAGE 16J — E6 650 SINGLET REDUCTION")
    print("=" * 76)

    print()
    print("[1/5] Building E6 cubic tensor...")

    d = build_d_tensor()

    print("PASS: 78 E6 generators.")
    print("PASS: 270 nonzero d-tensor entries.")

    print()
    print("[2/5] Building singlet directions...")

    S, A = build_singlets()

    print("PASS: Tr(S^2) = 1/2.")
    print("PASS: Tr(A^2) = 1/2.")
    print("PASS: Tr(SA) = 0.")

    print()
    print("[3/5] Computing exact invariant contractions...")

    inv = calculate_invariants(d)

    print()
    print("[4/5] Constructing full and reduced potentials...")

    (
        V650,
        V_reduced,
        m_effective,
        lambda_effective
    ) = build_potentials(inv)

    print()
    print("[5/5] Running exact symbolic assertions...")

    verify_reduction(
        inv,
        V650,
        V_reduced
    )

    print()
    print("=" * 76)
    print("DERIVED BBS PARAMETER MAP")
    print("=" * 76)

    print()
    print("m_effective =")
    print(sp.factor(m_effective))

    print()
    print("lambda_effective =")
    print(sp.factor(lambda_effective))

    print()
    print("Restricted potential:")
    print()
    print(sp.collect(
        sp.factor(V_reduced),
        [s, a]
    ))

    print()
    print("=" * 76)
    print("STAGE 16J: ALL EXACT TESTS PASSED")
    print("=" * 76)


if __name__ == "__main__":
    main()
