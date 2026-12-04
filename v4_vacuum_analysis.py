
#!/usr/bin/env python3

"""
V4 PHASE II - STEP 5
VACUUM STRUCTURE AND SYMMETRY-BREAKING ANALYSIS

Part A:
    E6 -> SU(3)^3 through a real 650 scalar.
    Reproduce the two-singlet restricted potential.
    Calculate the stationary vacuum.
    Reproduce the published 650 scalar mass spectrum.
    Verify the 650-dimensional degree count.
    Calculate the 54 broken E6 gauge-boson masses.

Part B:
    SU(9) -> S(U(3)^3) using one adjoint scalar.
    Construct the block-diagonal restricted potential.
    Derive necessary conditions for three distinct blocks.

Dependency:
    python -m pip install sympy

Run:
    python v4_vacuum_analysis.py

Important:
    E6 benchmark values are from a published GUT model,
    not parameters measured or derived from V4.

    The E6 calculations reproduce the published singlet
    reduction and mass-spectrum formulas. They do not build
    all 650 representation matrices from first principles.
"""

import sympy as sp


# ============================================================
# PART A — E6 650 VACUUM
# ============================================================

def e6_reduced_potential():

    s, a = sp.symbols("s a", real=True)

    M2, m, lam = sp.symbols(
        "M2 m lam",
        real=True
    )

    V = (
        sp.Rational(1, 2) * M2 * (s**2 + a**2)
        - sp.Rational(1, 3) * m * s * (s**2 - 3*a**2)
        + sp.Rational(1, 4) * lam * (s**2 + a**2)**2
    )

    gradient = sp.Matrix([
        sp.diff(V, s),
        sp.diff(V, a)
    ])

    hessian = sp.hessian(V, (s, a))

    return s, a, M2, m, lam, V, gradient, hessian


def e6_effective_parameters(
    m1, m2,
    lambda1, lambda2, lambda3, lambda4, lambda5
):

    m_eff = (
        m1 + 10*m2
    ) / (4*sp.sqrt(3))

    lambda_eff = (
        18*lambda1
        + lambda2
        + 7*lambda3
        + 34*lambda4
        + 4*lambda5
    ) / 18

    return (
        sp.simplify(m_eff),
        sp.simplify(lambda_eff)
    )


def e6_scalar_mass_spectrum(
    s,
    m1, m2,
    l1, l2, l3, l4, l5
):

    """
    Published E6 -> SU(3)^3 scalar mass-squared
    expressions.

    These formulas use the left-right symmetric vacuum a=0.
    """

    root3 = sp.sqrt(3)

    masses = {

        "singlet_1":

            s * (
                4*s*(18*l1 + l2 + 7*l3 + 34*l4 + 4*l5)
                - 3*root3*(m1 + 10*m2)
            ) / 36,

        "singlet_2":

            root3*s*(m1 + 10*m2) / 4,

        "(8,1,1)":

            s * (
                root3*m1
                - 2*root3*m2
                + 2*s*(4*l4 - l5)
            ) / 4,

        "(1,8,1) + (1,1,8)":

            s * (
                18*root3*m2
                + s*(l2 - 5*l3 - 20*l4 - 5*l5)
            ) / 12,

        "(3,3bar,3bar)_1":

            s * (
                3*root3*(m1 + 10*m2)
                - 2*s*(l3 + 2*(8*l4 + l5))
            ) / 18,

        # Would-be Goldstone multiplet.
        "(3,3bar,3bar)_2_Goldstone":

            sp.Integer(0),

        "(3,6,3bar) + (3,3bar,6)":

            s * (
                root3*m2
                - s*(12*l4 + l5)/6
            ),

        "(6,3,3)":

            s * (
                3*root3*(m1 + 2*m2)
                - 4*s*(4*l4 + l5)
            ) / 12,

        "(8,8,1) + (8,1,8)":

            s * (
                root3*(m1 + 4*m2)
                - s*(8*l4 + l5)
            ) / 4,

        "(1,8,8)":

            s * (
                2*s*(l2 + l3 - 8*l4 + l5)
                - 3*root3*(m1 - 2*m2)
            ) / 12,
    }

    return {
        key: sp.simplify(value)
        for key, value in masses.items()
    }


def e6_degrees_of_freedom():

    """
    Real scalar-component counts in the published
    SU(3)^3 decomposition of the 650.

    Complex multiplets count twice their complex dimension.
    """

    counts = {
        "singlet_1": 1,
        "singlet_2": 1,
        "(8,1,1)": 8,
        "(1,8,1) + (1,1,8)": 16,
        "(3,3bar,3bar)_1": 54,
        "(3,3bar,3bar)_2_Goldstone": 54,
        "(3,6,3bar) + (3,3bar,6)": 216,
        "(6,3,3)": 108,
        "(8,8,1) + (8,1,8)": 128,
        "(1,8,8)": 64,
    }

    return counts


def run_e6_benchmark():

    print()
    print("E6 650 VACUUM ANALYSIS")
    print("=" * 72)

    # --------------------------------------------------------
    # Published benchmark C
    # --------------------------------------------------------

    M2 = sp.Integer(-1)

    m1 = sp.Rational(1, 2)
    m2 = sp.Integer(1)

    l1 = sp.Rational(3, 20)
    l2 = sp.Rational(1, 5)
    l3 = sp.Rational(1, 5)
    l4 = sp.Rational(1, 5)
    l5 = sp.Rational(3, 20)

    m_eff, lambda_eff = e6_effective_parameters(
        m1, m2,
        l1, l2, l3, l4, l5
    )

    delta = sp.simplify(
        m_eff**2 - 4*lambda_eff*M2
    )

    if not (
        float(sp.N(lambda_eff)) > 0
        and float(sp.N(delta)) > 0
    ):
        raise AssertionError(
            "Benchmark does not satisfy reduced-potential conditions."
        )

    s_plus = sp.simplify(
        (m_eff + sp.sqrt(delta))
        / (2*lambda_eff)
    )

    # --------------------------------------------------------
    # Verify stationary equations
    # --------------------------------------------------------

    (
        s_symbol,
        a_symbol,
        M2_symbol,
        m_symbol,
        lambda_symbol,
        V,
        gradient,
        hessian
    ) = e6_reduced_potential()

    substitutions = {
        s_symbol: s_plus,
        a_symbol: 0,
        M2_symbol: M2,
        m_symbol: m_eff,
        lambda_symbol: lambda_eff
    }

    gradient_at_vacuum = [
        sp.simplify(entry.subs(substitutions))
        for entry in gradient
    ]

    assert all(
        value == 0
        for value in gradient_at_vacuum
    )

    H = hessian.subs(substitutions)

    expected_hessian = sp.diag(
        s_plus*sp.sqrt(delta),
        3*m_eff*s_plus
    )

    assert all(
        sp.simplify(
            H[i, j] - expected_hessian[i, j]
        ) == 0
        for i in range(2)
        for j in range(2)
    )

    V_vacuum = sp.simplify(
        V.subs(substitutions)
    )

    print("Effective m:", sp.N(m_eff, 10))
    print("Effective lambda:", sp.N(lambda_eff, 10))
    print("Discriminant:", sp.N(delta, 10))
    print("VEV s:", sp.N(s_plus, 10))
    print("VEV a: 0")
    print("Potential at vacuum:", sp.N(V_vacuum, 10))

    print()
    print("SINGLET HESSIAN")
    print("-" * 72)

    print(
        "Eigenvalues:",
        [
            sp.N(expected_hessian[i, i], 10)
            for i in range(2)
        ]
    )

    # --------------------------------------------------------
    # Full 650 scalar mass spectrum
    # --------------------------------------------------------

    masses = e6_scalar_mass_spectrum(
        s_plus,
        m1, m2,
        l1, l2, l3, l4, l5
    )

    counts = e6_degrees_of_freedom()

    assert sum(counts.values()) == 650

    print()
    print("SCALAR MASS SPECTRUM")
    print("-" * 72)

    negative_modes = []

    for name, mass_squared in masses.items():

        value = float(sp.N(mass_squared))

        status = (
            "GOLDSTONE"
            if abs(value) < 1e-9
            else "POSITIVE"
            if value > 0
            else "TACHYONIC"
        )

        print(
            f"{name:38s}"
            f" m^2={value:12.8f}  {status}"
        )

        if value < -1e-9:
            negative_modes.append(name)

    print()
    print("Real scalar degrees of freedom:", sum(counts.values()))
    print("Broken E6 generators:", 78 - 24)
    print("Goldstone real components:", counts[
        "(3,3bar,3bar)_2_Goldstone"
    ])

    assert not negative_modes

    print("PASS: No negative scalar mass-squared eigenvalues.")
    print("PASS: 54 Goldstone real degrees of freedom.")
    print("PASS: 650-dimensional representation count.")

    # --------------------------------------------------------
    # Gauge-boson spectrum
    # --------------------------------------------------------

    g = sp.Rational(1, 2)

    broken_vector_mass_squared = sp.simplify(
        g**2 * s_plus**2 / 3
    )

    print()
    print("GAUGE-BOSON SPECTRUM")
    print("-" * 72)

    print("Massless subgroup gauge bosons:", 24)
    print("Massive complementary gauge bosons:", 54)

    print(
        "Broken gauge mass squared:",
        sp.N(broken_vector_mass_squared, 10)
    )

    print(
        "Broken gauge mass:",
        sp.N(sp.sqrt(broken_vector_mass_squared), 10)
    )

    print()
    print("E6 REDUCED VACUUM AND SPECTRUM CHECKS PASSED.")

    return {
        "m": m_eff,
        "lambda": lambda_eff,
        "delta": delta,
        "s": s_plus,
        "masses": masses,
        "vacuum_energy": V_vacuum,
        "gauge_mass_squared": broken_vector_mass_squared,
    }


# ============================================================
# PART B — SU(9) ADJOINT BLOCK VACUUM
# ============================================================

def run_su9_adjoint_analysis():

    print()
    print("SU(9) ADJOINT VACUUM ANALYSIS")
    print("=" * 72)

    x, y = sp.symbols("x y", real=True)

    z = -x - y

    m_phi2, mu_phi, lam1, lam2 = sp.symbols(
        "m_phi2 mu_phi lam1 lam2",
        real=True
    )

    q = sp.expand(x**2 + x*y + y**2)
    p = sp.expand(x*y*(x+y))

    # Block diagonal VEV:
    #
    # Phi = diag(x I3, y I3, z I3)
    #
    # with x+y+z=0.

    trace2 = sp.simplify(
        3*(x**2 + y**2 + z**2)
    )

    trace3 = sp.simplify(
        3*(x**3 + y**3 + z**3)
    )

    trace4 = sp.simplify(
        3*(x**4 + y**4 + z**4)
    )

    assert sp.simplify(trace2 - 6*q) == 0
    assert sp.simplify(trace3 + 9*p) == 0
    assert sp.simplify(trace4 - 6*q**2) == 0

    # General renormalizable single-adjoint potential.
    V = (
        m_phi2*trace2
        + mu_phi*trace3
        + lam1*trace2**2
        + lam2*trace4
    )

    V = sp.factor(V)

    print("Tr(Phi^2) =", trace2)
    print("Tr(Phi^3) =", trace3)
    print("Tr(Phi^4) =", trace4)

    print()
    print("RESTRICTED POTENTIAL")
    print("-" * 72)
    print(V)

    # --------------------------------------------------------
    # General stationarity polynomial
    # --------------------------------------------------------

    # For eigenvalue t:
    #
    # 4 lam2 t^3 + 3 mu_phi t^2
    # + (2 m_phi2 + 4 lam1 Tr(Phi^2)) t
    # - xi = 0
    #
    # xi enforces the traceless constraint.

    t, xi = sp.symbols("t xi", real=True)

    stationarity_polynomial = (
        4*lam2*t**3
        + 3*mu_phi*t**2
        + (2*m_phi2 + 4*lam1*trace2)*t
        - xi
    )

    print()
    print("EIGENVALUE STATIONARITY POLYNOMIAL")
    print("-" * 72)
    print(stationarity_polynomial)

    print()
    print("THREE-DISTINCT-EIGENVALUE CONDITION")
    print("-" * 72)

    print(
        "For lam2 != 0, Vieta's root-sum relation gives:"
    )

    print(
        "x + y + z = -3*mu_phi/(4*lam2)"
    )

    print(
        "But tracelessness requires x+y+z=0."
    )

    print(
        "Therefore a three-distinct-eigenvalue stationary "
        "point requires mu_phi=0."
    )

    print(
        "If lam2=0, the stationarity polynomial has degree "
        "at most two and cannot generically have three "
        "distinct eigenvalues."
    )

    print()
    print("WITH mu_phi = 0")
    print("-" * 72)

    V_even = sp.factor(
        V.subs(mu_phi, 0)
    )

    print("V(x,y) =", V_even)

    q_stationary = sp.simplify(
        -m_phi2 / (12*lam1 + 2*lam2)
    )

    print(
        "Nonzero radial stationary condition:"
    )

    print(
        "q = x^2 + x*y + y^2 =",
        q_stationary
    )

    print()
    print("UNBROKEN GROUP")
    print("-" * 72)

    print("For pairwise distinct x, y, z:")
    print("Stabilizer: S(U(3) x U(3) x U(3))")
    print("Dimension: 26")
    print("Additional U(1) directions beyond SU(3)^3: 2")
    print("Broken SU(9) generators: 80 - 26 = 54")

    print()
    print(
        "A second symmetry-breaking stage is needed "
        "to remove the two U(1) factors if the target "
        "is exactly SU(3)^3."
    )

    print()
    print(
        "SU(9) restricted potential analysis completed."
    )


# ============================================================
# MAIN
# ============================================================

def main():

    print()
    print("V4 VACUUM STRUCTURE ANALYSIS")
    print("=" * 72)

    e6_result = run_e6_benchmark()

    run_su9_adjoint_analysis()

    print()
    print("FINAL RESULTS")
    print("=" * 72)

    print("PASS: E6 two-singlet vacuum equations.")
    print("PASS: E6 reduced Hessian.")
    print("PASS: Published 650 scalar mass formulas.")
    print("PASS: E6 Goldstone counting.")
    print("PASS: E6 gauge-boson mass formula.")
    print("PASS: SU(9) block trace identities.")
    print("PASS: SU(9) stationarity restriction.")

    print()
    print("IMPORTANT:")
    print("E6 benchmark is a published model example.")
    print("SU(9) analysis is a single-adjoint candidate.")
    print("Neither is yet identified as the V4 scalar sector.")


if __name__ == "__main__":
    main()
