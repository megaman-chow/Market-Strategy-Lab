
#!/usr/bin/env python3

"""
V4 PHASE II - STEP 4
MASS SPECTRUM AND STABILITY ENGINE

Capabilities:
    1. Gauge-boson mass matrix from scalar VEVs.
    2. Noncanonical gauge kinetic metric normalization.
    3. Broken and unbroken generator counts.
    4. Goldstone-direction counting.
    5. Physical scalar Hessian eigenvalues.
    6. Local stability checks.
    7. Higgs-mechanism degree-of-freedom conservation.

Assumptions:
    - Four-dimensional spacetime.
    - Complex scalar multiplets.
    - Hermitian gauge generators.
    - Positive-definite gauge kinetic metric.
    - Canonical scalar kinetic terms.

Dependencies:
    python -m pip install sympy numpy

IMPORTANT:
    The built-in U(1) example validates the calculations.
    It does not assign U(1), E6, or SU(9) to the original
    V4 fields.

Run:
    python v4_spectrum_audit.py
"""

import numpy as np
import sympy as sp


# ============================================================
# 1. NUMERICAL CONVERSION
# ============================================================

def numeric_vector(value):

    if not isinstance(value, sp.MatrixBase):
        value = sp.Matrix(value)

    return np.asarray(
        value.evalf(),
        dtype=np.complex128
    ).reshape(-1)


def numeric_matrix(value):

    if isinstance(value, sp.MatrixBase):
        return np.asarray(
            value.evalf(),
            dtype=np.complex128
        )

    return np.asarray(value, dtype=np.complex128)


def relative_rank(singular_values, tolerance=1e-9):

    if len(singular_values) == 0:
        return 0

    scale = max(
        float(np.max(np.abs(singular_values))),
        1e-30
    )

    return int(
        np.sum(
            singular_values > tolerance * scale
        )
    )


# ============================================================
# 2. GAUGE MASS MATRIX
# ============================================================

def build_gauge_mass_matrix(
    scalar_multiplets,
    generator_count
):
    """
    Each scalar multiplet is a dictionary:

        {
            "generators": [T0, T1, ...],
            "vev": column_vector,
            "couplings": [g0, g1, ...]
        }

    For canonical complex scalars:

        M_AB^2 = sum_r g_A g_B
                 v_r^dagger {T_A,T_B} v_r

    This implementation uses the equivalent expression:

        M_AB^2 =
        2 Re[(g_A T_A v)^dagger(g_B T_B v)]

    The Goldstone matrix uses real coordinates ordered as:

        (h_1,...,h_n,a_1,...,a_n)

        H_i = (h_i + i a_i)/sqrt(2)
    """

    if not scalar_multiplets:
        raise ValueError("At least one scalar multiplet is required.")

    mass_squared = np.zeros(
        (generator_count, generator_count),
        dtype=np.float64
    )

    goldstone_blocks = []
    total_real_scalars = 0

    for multiplet_index, multiplet in enumerate(scalar_multiplets):

        generators = multiplet["generators"]
        vev = numeric_vector(multiplet["vev"])

        couplings = multiplet.get(
            "couplings",
            [1.0] * generator_count
        )

        if len(generators) != generator_count:
            raise ValueError(
                f"Multiplet {multiplet_index}: generator count mismatch."
            )

        if len(couplings) != generator_count:
            raise ValueError(
                f"Multiplet {multiplet_index}: coupling count mismatch."
            )

        if len(vev) == 0:
            raise ValueError("Scalar VEV cannot be empty.")

        scalar_dimension = len(vev)

        # Store g_A T_A v for all generators.
        gauge_actions = []

        for A, generator in enumerate(generators):

            T = numeric_matrix(generator)

            if T.shape != (
                scalar_dimension,
                scalar_dimension
            ):
                raise ValueError(
                    f"Generator {A} has the wrong dimension."
                )

            if not np.allclose(
                T,
                T.conjugate().T,
                atol=1e-9,
                rtol=1e-9
            ):
                raise ValueError(
                    f"Generator {A} is not Hermitian."
                )

            g = float(couplings[A])

            if not np.isfinite(g) or g == 0:
                raise ValueError(
                    f"Generator {A} has invalid or zero coupling."
                )

            gauge_actions.append(
                g * (T @ vev)
            )

        # ----------------------------------------------------
        # Gauge-boson mass matrix
        # ----------------------------------------------------

        for A in range(generator_count):

            for B in range(generator_count):

                overlap = np.vdot(
                    gauge_actions[A],
                    gauge_actions[B]
                )

                mass_squared[A, B] += (
                    2.0 * np.real(overlap)
                )

        # ----------------------------------------------------
        # Goldstone directions
        # ----------------------------------------------------

        goldstones = np.zeros(
            (2 * scalar_dimension, generator_count),
            dtype=np.float64
        )

        for A in range(generator_count):

            delta = 1j * gauge_actions[A]

            goldstones[:scalar_dimension, A] = (
                np.sqrt(2.0) * np.real(delta)
            )

            goldstones[scalar_dimension:, A] = (
                np.sqrt(2.0) * np.imag(delta)
            )

        goldstone_blocks.append(goldstones)

        total_real_scalars += 2 * scalar_dimension

    # Combine Goldstone directions from all multiplets.
    goldstone_matrix = np.vstack(goldstone_blocks)

    mass_squared = (
        mass_squared + mass_squared.T
    ) / 2.0

    return (
        mass_squared,
        goldstone_matrix,
        total_real_scalars
    )


# ============================================================
# 3. NORMALIZE THE GAUGE KINETIC METRIC
# ============================================================

def canonicalize_gauge_mass_matrix(
    mass_squared,
    kinetic_metric=None,
    tolerance=1e-9
):
    """
    With kinetic matrix K_AB, physical vector masses solve:

        M^2 u = m^2 K u

    We transform to canonical kinetic coordinates and
    calculate ordinary symmetric eigenvalues.
    """

    n = mass_squared.shape[0]

    if kinetic_metric is None:
        K = np.eye(n)
    else:
        K = np.asarray(
            kinetic_metric,
            dtype=np.float64
        )

    if K.shape != (n, n):
        raise ValueError(
            "Gauge kinetic metric has incorrect dimensions."
        )

    if not np.allclose(
        K,
        K.T,
        atol=tolerance,
        rtol=tolerance
    ):
        raise ValueError(
            "Gauge kinetic metric must be symmetric."
        )

    kinetic_eigenvalues, U = np.linalg.eigh(K)

    if np.min(kinetic_eigenvalues) <= tolerance:
        raise ValueError(
            "Gauge kinetic metric is not positive definite."
        )

    inverse_sqrt = (
        U
        @ np.diag(1.0 / np.sqrt(kinetic_eigenvalues))
        @ U.T
    )

    canonical_mass = (
        inverse_sqrt
        @ mass_squared
        @ inverse_sqrt
    )

    canonical_mass = (
        canonical_mass + canonical_mass.T
    ) / 2.0

    return canonical_mass, kinetic_eigenvalues


# ============================================================
# 4. GAUGE SPECTRUM AND SYMMETRY BREAKING
# ============================================================

def analyze_gauge_spectrum(
    scalar_multiplets,
    generator_count,
    kinetic_metric=None,
    expected_unbroken_dimension=None,
    tolerance=1e-9
):

    (
        mass_squared,
        goldstone_matrix,
        scalar_count
    ) = build_gauge_mass_matrix(
        scalar_multiplets,
        generator_count
    )

    canonical_mass, kinetic_eigenvalues = (
        canonicalize_gauge_mass_matrix(
            mass_squared,
            kinetic_metric
        )
    )

    eigenvalues = np.linalg.eigvalsh(
        canonical_mass
    )

    scale = max(
        float(np.max(np.abs(eigenvalues))),
        1e-30
    )

    threshold = tolerance * scale

    negative = eigenvalues < -threshold
    positive = eigenvalues > threshold
    zero = ~(negative | positive)

    broken = int(np.sum(positive))
    unbroken = int(np.sum(zero))
    tachyonic = int(np.sum(negative))

    singular_values = np.linalg.svd(
        goldstone_matrix,
        compute_uv=False
    )

    goldstone_rank = relative_rank(
        singular_values,
        tolerance
    )

    # A consistent ordinary Higgs mechanism should have
    # one independent Goldstone direction per broken
    # gauge generator.
    goldstone_match = (
        goldstone_rank == broken
    )

    if broken > scalar_count:
        raise RuntimeError(
            "More generators are broken than available "
            "real scalar directions."
        )

    dof_before = (
        2 * generator_count + scalar_count
    )

    physical_scalars = (
        scalar_count - goldstone_rank
    )

    dof_after = (
        2 * unbroken
        + 3 * broken
        + physical_scalars
    )

    dof_match = (
        dof_before == dof_after
    )

    expected_match = None

    if expected_unbroken_dimension is not None:

        expected_match = (
            unbroken == expected_unbroken_dimension
        )

    return {
        "mass_matrix": mass_squared,
        "canonical_mass_matrix": canonical_mass,
        "mass_squared_eigenvalues": eigenvalues,
        "gauge_masses": np.sqrt(
            np.maximum(eigenvalues, 0)
        ),
        "kinetic_eigenvalues": kinetic_eigenvalues,
        "generator_count": generator_count,
        "broken_generators": broken,
        "unbroken_generators": unbroken,
        "tachyonic_vector_modes": tachyonic,
        "goldstone_rank": goldstone_rank,
        "goldstone_matrix": goldstone_matrix,
        "total_real_scalars": scalar_count,
        "physical_scalars": physical_scalars,
        "dof_before": dof_before,
        "dof_after": dof_after,
        "dof_conservation": dof_match,
        "goldstone_match": goldstone_match,
        "expected_unbroken_match": expected_match,
    }


# ============================================================
# 5. SCALAR HESSIAN
# ============================================================

def analyze_scalar_hessian(
    real_fields,
    potential,
    vacuum,
    goldstone_matrix=None,
    tolerance=1e-9
):
    """
    Calculates the Hessian in real canonical scalar coordinates.

    Checks:
        - Stationarity.
        - Hessian symmetry.
        - Goldstone directions.
        - Physical scalar eigenvalues.
        - Local stability.

    Does NOT prove global boundedness of the potential.
    """

    fields = list(real_fields)

    gradient = sp.Matrix([
        sp.diff(potential, field)
        for field in fields
    ])

    hessian = sp.hessian(
        potential,
        fields
    )

    gradient_at_vacuum = np.asarray(
        [
            complex(sp.N(x.subs(vacuum)))
            for x in gradient
        ],
        dtype=np.complex128
    )

    H = np.asarray(
        [
            [
                float(sp.N(
                    hessian[i, j].subs(vacuum)
                ))
                for j in range(len(fields))
            ]
            for i in range(len(fields))
        ],
        dtype=np.float64
    )

    H = (H + H.T) / 2.0

    if not np.allclose(
        H,
        H.T,
        atol=tolerance,
        rtol=tolerance
    ):
        raise ValueError("Scalar Hessian is not symmetric.")

    gradient_norm = float(
        np.linalg.norm(gradient_at_vacuum)
    )

    stationary = gradient_norm <= tolerance

    if goldstone_matrix is None:

        Q = np.eye(len(fields))
        goldstone_rank = 0
        goldstone_residual = 0.0

    else:

        G = np.asarray(
            goldstone_matrix,
            dtype=np.float64
        )

        if G.shape[0] != len(fields):
            raise ValueError(
                "Goldstone matrix has wrong scalar dimension."
            )

        U, singular_values, _ = np.linalg.svd(
            G,
            full_matrices=True
        )

        goldstone_rank = relative_rank(
            singular_values,
            tolerance
        )

        # Orthogonal complement of the gauge orbit.
        Q = U[:, goldstone_rank:]

        goldstone_residual = float(
            np.linalg.norm(H @ G)
        )

    physical_hessian = Q.T @ H @ Q

    if physical_hessian.shape[0] == 0:

        physical_eigenvalues = np.array(
            [],
            dtype=np.float64
        )

        stable = True

    else:

        physical_hessian = (
            physical_hessian
            + physical_hessian.T
        ) / 2.0

        physical_eigenvalues = np.linalg.eigvalsh(
            physical_hessian
        )

        scale = max(
            float(np.max(np.abs(physical_eigenvalues))),
            1e-30
        )

        stable = bool(
            np.min(physical_eigenvalues)
            >= -tolerance * scale
        )

    return {
        "stationary": stationary,
        "gradient_norm": gradient_norm,
        "full_hessian": H,
        "goldstone_rank": goldstone_rank,
        "goldstone_residual": goldstone_residual,
        "physical_hessian": physical_hessian,
        "physical_scalar_mass_squared": physical_eigenvalues,
        "locally_stable": stable,
    }


# ============================================================
# 6. DEMONSTRATION: ABELIAN HIGGS MODEL
# ============================================================

def run_abelian_demo():

    print()
    print("V4 SPECTRUM ENGINE VALIDATION")
    print("=" * 68)

    # One U(1) gauge generator with unit charge.
    T = sp.Matrix([[1]])

    # Numerical parameters:
    g = 0.5
    v = 2.0
    lam = 0.25

    # Actual complex VEV:
    vev = sp.Matrix([
        v / sp.sqrt(2)
    ])

    multiplets = [{
        "generators": [T],
        "vev": vev,
        "couplings": [g],
    }]

    gauge = analyze_gauge_spectrum(
        multiplets,
        generator_count=1,
        expected_unbroken_dimension=0
    )

    print("GAUGE SPECTRUM")
    print("-" * 68)

    print(
        "Gauge mass squared:",
        np.round(
            gauge["mass_squared_eigenvalues"],
            8
        )
    )

    print(
        "Gauge mass:",
        np.round(
            gauge["gauge_masses"],
            8
        )
    )

    print(
        "Broken generators:",
        gauge["broken_generators"]
    )

    print(
        "Goldstone directions:",
        gauge["goldstone_rank"]
    )

    print(
        "Unbroken generators:",
        gauge["unbroken_generators"]
    )

    print(
        "PASS: Goldstone count"
        if gauge["goldstone_match"]
        else "FAIL: Goldstone count"
    )

    # --------------------------------------------------------
    # Scalar potential:
    #
    # V = lambda/4 * (h^2 + a^2 - v^2)^2
    # --------------------------------------------------------

    h, a = sp.symbols("h a", real=True)

    potential = (
        sp.Rational(1, 4)
        * sp.Float(lam)
        * (h**2 + a**2 - sp.Float(v)**2)**2
    )

    vacuum = {
        h: sp.Float(v),
        a: sp.Float(0)
    }

    scalar = analyze_scalar_hessian(
        real_fields=[h, a],
        potential=potential,
        vacuum=vacuum,
        goldstone_matrix=gauge["goldstone_matrix"]
    )

    print()
    print("SCALAR SPECTRUM")
    print("-" * 68)

    print(
        "Stationary vacuum:",
        scalar["stationary"]
    )

    print(
        "Physical scalar mass squared:",
        np.round(
            scalar["physical_scalar_mass_squared"],
            8
        )
    )

    print(
        "Local stability:",
        scalar["locally_stable"]
    )

    # --------------------------------------------------------
    # Degree-of-freedom conservation
    # --------------------------------------------------------

    print()
    print("DEGREE-OF-FREEDOM CHECK")
    print("-" * 68)

    print("Before:", gauge["dof_before"])
    print("After:", gauge["dof_after"])

    print(
        "PASS: Degree-of-freedom conservation"
        if gauge["dof_conservation"]
        else "FAIL: Degree-of-freedom conservation"
    )

    print()
    print("DEMONSTRATION EXPECTED VALUES")
    print("-" * 68)

    print("Gauge mass squared = 1.0")
    print("Physical scalar mass squared = 2.0")
    print("One broken generator")
    print("One Goldstone direction")
    print("One physical scalar")

    # --------------------------------------------------------
    # Assertions
    # --------------------------------------------------------

    assert gauge["broken_generators"] == 1
    assert gauge["unbroken_generators"] == 0
    assert gauge["goldstone_rank"] == 1
    assert gauge["goldstone_match"]
    assert gauge["dof_conservation"]

    assert scalar["stationary"]
    assert scalar["locally_stable"]

    assert np.allclose(
        gauge["mass_squared_eigenvalues"],
        [1.0]
    )

    assert np.allclose(
        scalar["physical_scalar_mass_squared"],
        [2.0]
    )

    print()
    print("ALL SPECTRUM ENGINE DEMONSTRATION TESTS PASSED.")


if __name__ == "__main__":
    run_abelian_demo()
