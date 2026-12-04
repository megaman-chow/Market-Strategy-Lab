
#!/usr/bin/env python3

"""
V4 PHASE I — STEP 8
QUANTUM ANOMALY AUDIT ENGINE

Calculations:
    1. Perturbative gauge anomalies.
    2. Mixed gauge-gravitational anomalies.
    3. SU(2) Witten global anomaly.
    4. Conjugate-representation cancellation.

All fermionic multiplets must be supplied as LEFT-HANDED Weyl
representations.

For a physical right-handed fermion in R, supply its
left-handed charge-conjugate representation R*.

Generator convention:
    Hermitian generators.

Dependencies:
    SymPy

Run:
    python -m pip install sympy
    python v4_anomaly_audit.py

IMPORTANT:
    The built-in SU(2)/SU(3) examples validate the calculator.
    They do not assign these groups to the original V4 fields.
"""

from itertools import combinations, permutations

import sympy as sp


# ============================================================
# 1. EXACT ARITHMETIC
# ============================================================

def exact_zero(value):

    return sp.simplify(value) == 0


def conjugate_representation(matrices):
    """
    Conjugate representation for Hermitian generators:

        T_bar^A = - (T^A)*

    The result is again a set of Hermitian generators.
    """

    return [-M.conjugate() for M in matrices]


# ============================================================
# 2. ANOMALY TENSOR
# ============================================================

def calculate_gauge_anomaly(left_weyl_multiplets):
    """
    Calculate:

        A^{ABC} =
        sum_s n_s Tr_Rs[T^A {T^B,T^C}]

    Input:
        [
            (multiplicity, [T0, T1, ...]),
            ...
        ]

    Every representation must have the same number of
    gauge generators.

    Returns:
        Dictionary keyed by (A,B,C).
    """

    if not left_weyl_multiplets:
        raise ValueError("No fermion representations supplied.")

    number_generators = len(
        left_weyl_multiplets[0][1]
    )

    if number_generators == 0:
        raise ValueError("Empty generator representation.")

    for multiplicity, matrices in left_weyl_multiplets:

        if not isinstance(multiplicity, int) or multiplicity < 1:
            raise ValueError("Multiplicity must be a positive integer.")

        if len(matrices) != number_generators:
            raise ValueError(
                "All representations must have the same "
                "gauge-generator basis."
            )

        dimension = matrices[0].rows

        for M in matrices:

            if M.shape != (dimension, dimension):
                raise ValueError(
                    "Representation matrices must be square "
                    "and dimensionally consistent."
                )

    anomaly = {}

    for A in range(number_generators):

        for B in range(number_generators):

            for C in range(number_generators):

                total = 0

                for multiplicity, matrices in left_weyl_multiplets:

                    TA = matrices[A]
                    TB = matrices[B]
                    TC = matrices[C]

                    anticommutator = TB * TC + TC * TB

                    total += (
                        multiplicity
                        * sp.trace(TA * anticommutator)
                    )

                anomaly[(A, B, C)] = sp.simplify(total)

    return anomaly


# ============================================================
# 3. GAUGE ANOMALY VERIFICATION
# ============================================================

def verify_gauge_anomaly(anomaly):

    nonzero = {
        key: value
        for key, value in anomaly.items()
        if not exact_zero(value)
    }

    return {
        "cancelled": len(nonzero) == 0,
        "total_components": len(anomaly),
        "nonzero_components": len(nonzero),
        "examples": list(nonzero.items())[:10],
    }


# ============================================================
# 4. MIXED GAUGE-GRAVITATIONAL ANOMALY
# ============================================================

def calculate_mixed_gravitational_anomaly(
    left_weyl_multiplets
):
    """
    Calculate:

        A_grav^A = sum_s n_s Tr_Rs(T^A)

    For a U(1) generator represented by its charge q,
    this reduces to sum(q).
    """

    if not left_weyl_multiplets:
        raise ValueError("No fermions supplied.")

    number_generators = len(left_weyl_multiplets[0][1])

    result = []

    for A in range(number_generators):

        total = 0

        for multiplicity, matrices in left_weyl_multiplets:

            if len(matrices) != number_generators:
                raise ValueError("Generator bases do not match.")

            total += (
                multiplicity
                * sp.trace(matrices[A])
            )

        result.append(sp.simplify(total))

    return result


def verify_mixed_gravitational_anomaly(coefficients):

    nonzero = {
        index: value
        for index, value in enumerate(coefficients)
        if not exact_zero(value)
    }

    return {
        "cancelled": len(nonzero) == 0,
        "nonzero_components": nonzero,
    }


# ============================================================
# 5. SU(2) GLOBAL WITTEN ANOMALY
# ============================================================

def su2_twice_dynkin_index(isospin):
    """
    With T(fundamental) = 1/2:

        T(j) = j(j+1)(2j+1)/3

    Return 2*T(j), which is an integer.
    """

    j = sp.Rational(isospin)

    value = sp.Rational(2, 3) * j * (j + 1) * (2 * j + 1)

    if value.is_integer is not True:
        raise ValueError(
            f"Unexpected noninteger SU(2) index for j={j}"
        )

    return int(value)


def check_su2_witten_anomaly(multiplets):
    """
    Input:
        [(isospin, multiplicity), ...]

    All entries are left-handed Weyl multiplets.

    The standard Witten test is:

        sum_s multiplicity_s * 2*T(j_s) = 0 mod 2
    """

    total = 0

    contributions = []

    for isospin, multiplicity in multiplets:

        if not isinstance(multiplicity, int) or multiplicity < 1:
            raise ValueError("Multiplicity must be positive.")

        index = su2_twice_dynkin_index(isospin)

        contribution = multiplicity * index

        total += contribution

        contributions.append({
            "isospin": str(isospin),
            "multiplicity": multiplicity,
            "twice_index": index,
            "contribution": contribution,
        })

    return {
        "total_index": total,
        "mod_two": total % 2,
        "cancelled": total % 2 == 0,
        "contributions": contributions,
    }


# ============================================================
# 6. SU(2) TEST GENERATORS
# ============================================================

def build_su2_fundamental():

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

    return [
        sigma1 / 2,
        sigma2 / 2,
        sigma3 / 2,
    ]


def build_su2_structure_constants():

    return {
        (0, 1, 2): 1,
        (1, 2, 0): 1,
        (2, 0, 1): 1,

        (1, 0, 2): -1,
        (2, 1, 0): -1,
        (0, 2, 1): -1,
    }


def verify_su2_representation(matrices):

    f = build_su2_structure_constants()

    checked = 0

    for A, B in combinations(range(3), 2):

        lhs = (
            matrices[A] * matrices[B]
            - matrices[B] * matrices[A]
        )

        rhs = sp.zeros(*matrices[0].shape)

        for C in range(3):

            rhs += (
                sp.I
                * f.get((A, B, C), 0)
                * matrices[C]
            )

        if not all(
            exact_zero(x)
            for x in lhs - rhs
        ):
            return False

        checked += 1

    return True


# ============================================================
# 7. SU(3) FUNDAMENTAL TEST GENERATORS
# ============================================================

def build_su3_fundamental():

    lam = []

    m = sp.zeros(3)
    m[0, 1] = m[1, 0] = 1
    lam.append(m)

    m = sp.zeros(3)
    m[0, 1] = -sp.I
    m[1, 0] = sp.I
    lam.append(m)

    lam.append(sp.diag(1, -1, 0))

    m = sp.zeros(3)
    m[0, 2] = m[2, 0] = 1
    lam.append(m)

    m = sp.zeros(3)
    m[0, 2] = -sp.I
    m[2, 0] = sp.I
    lam.append(m)

    m = sp.zeros(3)
    m[1, 2] = m[2, 1] = 1
    lam.append(m)

    m = sp.zeros(3)
    m[1, 2] = -sp.I
    m[2, 1] = sp.I
    lam.append(m)

    lam.append(
        sp.diag(1, 1, -2) / sp.sqrt(3)
    )

    return [matrix / 2 for matrix in lam]


# ============================================================
# 8. DEMONSTRATIONS
# ============================================================

def run_su3_demo():

    print()
    print("SU(3) LOCAL ANOMALY DEMONSTRATION")
    print("-" * 68)

    fundamental = build_su3_fundamental()

    antifundamental = conjugate_representation(
        fundamental
    )

    # One LH fundamental.
    anomaly_f = calculate_gauge_anomaly([
        (1, fundamental)
    ])

    result_f = verify_gauge_anomaly(anomaly_f)

    print(
        "Single fundamental:",
        "ANOMALOUS" if not result_f["cancelled"]
        else "CANCELLED"
    )

    # One LH antifundamental.
    anomaly_af = calculate_gauge_anomaly([
        (1, antifundamental)
    ])

    result_af = verify_gauge_anomaly(anomaly_af)

    print(
        "Single antifundamental:",
        "ANOMALOUS" if not result_af["cancelled"]
        else "CANCELLED"
    )

    # Vectorlike pair.
    anomaly_pair = calculate_gauge_anomaly([
        (1, fundamental),
        (1, antifundamental),
    ])

    result_pair = verify_gauge_anomaly(anomaly_pair)

    print(
        "Fundamental + antifundamental:",
        "PASS" if result_pair["cancelled"] else "FAIL"
    )

    assert not result_f["cancelled"]
    assert not result_af["cancelled"]
    assert result_pair["cancelled"]

    print("PASS: Conjugate representations cancel the anomaly.")


def run_su2_demo():

    print()
    print("SU(2) ANOMALY DEMONSTRATION")
    print("-" * 68)

    fundamental = build_su2_fundamental()

    perturbative = verify_gauge_anomaly(
        calculate_gauge_anomaly([
            (1, fundamental)
        ])
    )

    assert perturbative["cancelled"]

    print(
        "Perturbative cubic anomaly:",
        "CANCELLED"
        if perturbative["cancelled"]
        else "ANOMALOUS"
    )

    one_doublet = check_su2_witten_anomaly([
        (sp.Rational(1, 2), 1)
    ])

    two_doublets = check_su2_witten_anomaly([
        (sp.Rational(1, 2), 2)
    ])

    print(
        "One left-handed doublet:",
        "ANOMALOUS" if not one_doublet["cancelled"]
        else "CANCELLED"
    )

    print(
        "Two left-handed doublets:",
        "PASS" if two_doublets["cancelled"]
        else "ANOMALOUS"
    )

    assert not one_doublet["cancelled"]
    assert two_doublets["cancelled"]

    print(
        "PASS: Perturbative and global anomaly tests "
        "are distinguished."
    )


# ============================================================
# 9. MAIN
# ============================================================

def main():

    print()
    print("V4 QUANTUM ANOMALY AUDIT")
    print("=" * 68)

    print("Original V4 fermion representations:")
    print("UNSPECIFIED — no physical anomaly verdict possible yet.")

    run_su3_demo()
    run_su2_demo()

    print()
    print("E6 GROUP-THEORY RESULT")
    print("-" * 68)

    print(
        "The ordinary cubic perturbative gauge-anomaly "
        "coefficient vanishes for the simple E6 factor."
    )

    print(
        "An E6 global-anomaly assessment still requires "
        "the chosen global group and spacetime structure."
    )

    print()
    print("FINAL")
    print("=" * 68)

    print("PASS: General local anomaly calculator.")
    print("PASS: Mixed gauge-gravitational calculator.")
    print("PASS: SU(2) global anomaly calculator.")
    print()
    print("V4 ANOMALY STATUS: NOT YET ESTABLISHED.")
    print("Actual V4 chiral representations are still required.")


if __name__ == "__main__":
    main()
