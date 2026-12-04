#!/usr/bin/env python3
"""
V4 STAGE 16K.1–16K.2
REAL 650 BASIS + FULL-SPACE STATIONARITY AUDIT

Builds:
  - The 78 Hermitian E6 generators.
  - The real Hermitian 650-dimensional representation.
  - An orthonormal basis under 2 Tr(A B) = delta_ab.
  - The complete E6 650 scalar potential.
  - The full 650-component gradient at Benchmark C.

Also performs:
  - Projector rank and eigenvalue checks.
  - Basis orthonormality and Hermiticity checks.
  - Vacuum reconstruction check.
  - Eight directional finite-difference derivative checks.

Required local modules:
  v4_e6_cubic_invariant.py
  v4_e6_650_projector.py

Run:
  python v4_e6_650_stationarity.py

Dependencies:
  numpy, sympy, torch
"""

import numpy as np
import sympy as sp
import torch

import v4_e6_cubic_invariant as cubic
import v4_e6_650_projector as projector


np.set_printoptions(precision=6, suppress=True)
torch.set_default_dtype(torch.float64)


# ============================================================
# 1. BENCHMARK C
# ============================================================

PARAMS = {
    "M2": -1.0,
    "m1": 0.5,
    "m2": 1.0,
    "lam1": 0.15,
    "lam2": 0.20,
    "lam3": 0.20,
    "lam4": 0.20,
    "lam5": 0.15,
}


# ============================================================
# 2. GENERATORS AND CUBIC TENSOR
# ============================================================

def build_generators_and_d():

    # The cubic engine uses the complex root basis
    # to verify the E6 cubic invariant.

    C, L, R, t, tbar = cubic.build_e6_generators()

    root_generators = cubic.verify_e6_brackets(
        C, L, R, t, tbar
    )

    Q, d_dict, _ = cubic.build_and_verify_cubic(
        root_generators
    )

    # IMPORTANT:
    # The real 650 projector requires the Hermitian
    # generator basis from the projector module.
    #
    # Do not use the complex root basis here.

    _, _, _, hermitian_generators = (
        projector.build_e6_generators()
    )

    generators = np.asarray([
        np.asarray(g.evalf(), dtype=np.complex128)
        for g in hermitian_generators
    ])

    if generators.shape != (78, 27, 27):
        raise AssertionError(
            f"Unexpected generator shape: {generators.shape}"
        )

    # Convert the sparse symmetric d tensor
    # into a dense numerical tensor.

    d = np.zeros(
        (27, 27, 27),
        dtype=np.float64
    )

    for (i, j, k), value in d_dict.items():

        vv = complex(sp.N(value))

        if abs(vv.imag) > 1e-12:
            raise RuntimeError(
                f"Unexpected imaginary d entry: {vv}"
            )

        d[i, j, k] = vv.real

    return generators, d


# ============================================================
# 3. AMBIENT HERMITIAN BASIS
# ============================================================

def hermitian_orthonormal_basis():

    """
    Construct 729 Hermitian matrices B_a satisfying:

        2 Tr(B_a B_b) = delta_ab

    This is an orthonormal real basis for Hermitian
    27 x 27 matrices.
    """

    B = []

    # 27 diagonal directions.

    for i in range(27):

        x = np.zeros(
            (27, 27),
            dtype=np.complex128
        )

        x[i, i] = 1.0 / np.sqrt(2.0)

        B.append(x)

    # 351 real-symmetric off-diagonal directions
    # and 351 imaginary-Hermitian directions.

    for i in range(27):

        for j in range(i + 1, 27):

            x = np.zeros(
                (27, 27),
                dtype=np.complex128
            )

            x[i, j] = 0.5
            x[j, i] = 0.5

            B.append(x)

            y = np.zeros(
                (27, 27),
                dtype=np.complex128
            )

            y[i, j] = 0.5j
            y[j, i] = -0.5j

            B.append(y)

    B = np.asarray(B)

    if B.shape != (729, 27, 27):
        raise AssertionError(B.shape)

    gram = 2.0 * np.einsum(
        "aij,bji->ab",
        B,
        B
    ).real

    error = np.max(
        np.abs(gram - np.eye(729))
    )

    if error > 1e-12:
        raise AssertionError(
            f"Ambient basis orthonormality failed: {error}"
        )

    return B


# ============================================================
# 4. E6 650 PROJECTOR
# ============================================================

def project_650_matrix(X, generators):

    identity = np.eye(
        27,
        dtype=np.complex128
    )

    # Remove the E6 singlet.

    out = (
        X
        - np.trace(X) / 27.0 * identity
    )

    # Remove the E6 adjoint.

    for T in generators:

        out = out - T * (
            np.trace(T @ X) / 3.0
        )

    return out


# ============================================================
# 5. CONSTRUCT REAL 650 BASIS
# ============================================================

def build_real_650_basis(generators):

    B = hermitian_orthonormal_basis()

    # Matrix representation of the 650 projector
    # in the ambient 729-dimensional real basis.

    P = np.empty(
        (729, 729),
        dtype=np.float64
    )

    for j in range(729):

        Y = project_650_matrix(
            B[j],
            generators
        )

        P[:, j] = (
            2.0 * np.einsum(
                "aij,ji->a",
                B,
                Y
            )
        ).real

    symmetry_error = np.max(
        np.abs(P - P.T)
    )

    P = 0.5 * (P + P.T)

    eigenvalues, eigenvectors = np.linalg.eigh(P)

    selected = np.where(
        eigenvalues > 0.5
    )[0]

    if len(selected) != 650:

        raise AssertionError(
            "Expected real 650-dimensional subspace. "
            f"Found {len(selected)} eigenvalues above 0.5."
        )

    # Transform eigenvectors back into 27 x 27 matrices.

    E = np.einsum(
        "ja,jmn->amn",
        eigenvectors[:, selected],
        B
    )

    gram = 2.0 * np.einsum(
        "aij,bji->ab",
        E,
        E
    ).real

    orth_error = np.max(
        np.abs(gram - np.eye(650))
    )

    herm_error = np.max(
        np.abs(
            E - E.conj().transpose(0, 2, 1)
        )
    )

    projector_error = max(
        np.max(
            np.abs(
                project_650_matrix(e, generators) - e
            )
        )
        for e in E
    )

    audit = {
        "projector_symmetry": symmetry_error,
        "orthonormality": orth_error,
        "hermiticity": herm_error,
        "subspace_residual": projector_error,
        "projector_eigen_min": eigenvalues[0],
        "projector_eigen_max": eigenvalues[-1],
    }

    return E, audit


# ============================================================
# 6. COMPLETE POTENTIAL INVARIANTS
# ============================================================

def invariants_torch(X, d):

    X2 = X @ X
    X3 = X2 @ X
    X4 = X2 @ X2

    # Quadratic.

    I2 = torch.trace(X2)

    # Cubic trace.

    I3a = torch.trace(X3)

    # Cubic d-tensor contraction.

    I3b = torch.einsum(
        "il,jm,kn,lmn,ijk->",
        X, X, X, d, d
    )

    # Quartic trace invariants.

    I4a = I2 * I2

    I4b = torch.trace(X4)

    # Quartic lambda_3 contraction.

    I4c = torch.einsum(
        "ki,lj,ijm,klm->",
        X2, X2, d, d
    )

    # Quartic lambda_4 contraction.

    K = torch.einsum(
        "ijm,ik,jl,kln->mn",
        d, X, X, d
    )

    I4d = torch.trace(K @ K)

    # Quartic lambda_5 contraction.

    I4e = torch.einsum(
        "il,jm,kn,lmn,ijk->",
        X, X, X2, d, d
    )

    return (
        I2,
        I3a,
        I3b,
        I4a,
        I4b,
        I4c,
        I4d,
        I4e,
    )


# ============================================================
# 7. FULL 650 POTENTIAL
# ============================================================

def potential_from_X(X, d, p):

    values = invariants_torch(X, d)

    coefficients = [
        p["M2"],
        p["m1"],
        p["m2"],
        p["lam1"],
        p["lam2"],
        p["lam3"],
        p["lam4"],
        p["lam5"],
    ]

    V = sum(
        coefficient * invariant
        for coefficient, invariant
        in zip(coefficients, values)
    )

    return V, values


# ============================================================
# 8. MAIN
# ============================================================

def main():

    print("=" * 76)
    print("V4 STAGE 16K.1–16K.2")
    print("FULL 650 BASIS / STATIONARITY")
    print("=" * 76)

    # --------------------------------------------------------
    # Step 1
    # --------------------------------------------------------

    print("[1/6] Building E6 generators and cubic tensor...")

    generators, d_np = build_generators_and_d()

    print(
        f"PASS: generators={len(generators)}, "
        f"d nonzero={np.count_nonzero(d_np)}"
    )

    # --------------------------------------------------------
    # Step 2
    # --------------------------------------------------------

    print("[2/6] Constructing real Hermitian 650 basis...")

    E_np, audit = build_real_650_basis(
        generators
    )

    print("PASS: real 650 rank =", len(E_np))

    for name, value in audit.items():

        print(
            f"  {name}: {value:.3e}"
        )

    # --------------------------------------------------------
    # Step 3
    # --------------------------------------------------------

    print("[3/6] Building benchmark vacuum...")

    p = PARAMS

    m_eff = (
        p["m1"] + 10.0 * p["m2"]
    ) / (4.0 * np.sqrt(3.0))

    lambda_eff = (
        18.0 * p["lam1"]
        + p["lam2"]
        + 7.0 * p["lam3"]
        + 34.0 * p["lam4"]
        + 4.0 * p["lam5"]
    ) / 18.0

    discriminant = (
        m_eff**2
        - 4.0 * lambda_eff * p["M2"]
    )

    if discriminant < 0:
        raise RuntimeError(
            "Benchmark vacuum has a negative discriminant."
        )

    s0 = (
        m_eff + np.sqrt(discriminant)
    ) / (2.0 * lambda_eff)

    QL = np.diag(
        [1.0] * 9 + [0.0] * 18
    )

    QM = np.diag(
        [0.0] * 9 + [1.0] * 9 + [0.0] * 9
    )

    QN = np.diag(
        [0.0] * 18 + [1.0] * 9
    )

    S = (
        QL - 2.0 * QM + QN
    ) / (6.0 * np.sqrt(3.0))

    X0 = s0 * S

    print(f"  m_eff={m_eff:.12f}")
    print(f"  lambda_eff={lambda_eff:.12f}")
    print(f"  s0={s0:.12f}")
    print("  a0=0")

    print(
        f"  Tr(S^2)={np.trace(S @ S):.12f}"
    )

    print(
        f"  Tr(X0^2)={np.trace(X0 @ X0):.12f}"
    )

    # --------------------------------------------------------
    # Step 4
    # --------------------------------------------------------

    print("[4/6] Projecting vacuum into all 650 coordinates...")

    # Because 2 Tr(E_a E_b) = delta_ab,
    # phi_a = 2 Tr(E_a X).

    phi0_np = (
        2.0 * np.einsum(
            "aij,ji->a",
            E_np,
            X0
        )
    ).real

    X_reconstructed = np.einsum(
        "a,aij->ij",
        phi0_np,
        E_np
    )

    reconstruction_error = np.max(
        np.abs(X_reconstructed - X0)
    )

    print(
        f"PASS: reconstruction max error="
        f"{reconstruction_error:.3e}"
    )

    if reconstruction_error > 1e-10:
        raise AssertionError(
            "Vacuum reconstruction failed."
        )

    # --------------------------------------------------------
    # Step 5
    # --------------------------------------------------------

    E = torch.tensor(
        E_np,
        dtype=torch.complex128
    )

    d = torch.tensor(
        d_np,
        dtype=torch.complex128
    )

    phi = torch.tensor(
        phi0_np,
        dtype=torch.float64,
        requires_grad=True
    )

    X = torch.einsum(
        "a,aij->ij",
        phi.to(torch.complex128),
        E
    )

    Vcomplex, invariant_values = potential_from_X(
        X,
        d,
        p
    )

    imaginary_residual = abs(
        float(Vcomplex.imag.detach().cpu())
    )

    if imaginary_residual > 1e-9:
        raise AssertionError(
            "Potential has a significant imaginary component: "
            f"{imaginary_residual}"
        )

    V = Vcomplex.real

    gradient = torch.autograd.grad(
        V,
        phi
    )[0]

    gradient_np = (
        gradient.detach().cpu().numpy()
    )

    V_value = float(
        V.detach().cpu()
    )

    gradient_norm = float(
        np.linalg.norm(gradient_np)
    )

    gradient_max = float(
        np.max(np.abs(gradient_np))
    )

    print("[5/6] Full 650-component gradient...")

    print(
        f"  V(X0)={V_value:.12f}"
    )

    print(
        f"  potential imaginary residual="
        f"{imaginary_residual:.3e}"
    )

    print(
        f"  ||grad V||_2={gradient_norm:.6e}"
    )

    print(
        f"  max_a |dV/dphi_a|={gradient_max:.6e}"
    )

    print(
        f"  gradient components={len(gradient_np)}"
    )

    # --------------------------------------------------------
    # Step 6
    # --------------------------------------------------------

    print("[6/6] Directional finite-difference spot checks...")

    rng = np.random.default_rng(20261126)

    checks = []

    epsilon = 2e-6

    for q in range(8):

        direction = rng.normal(
            size=650
        )

        direction /= np.linalg.norm(
            direction
        )

        analytic = float(
            np.dot(
                gradient_np,
                direction
            )
        )

        with torch.no_grad():

            phi_plus = torch.tensor(
                phi0_np + epsilon * direction,
                dtype=torch.float64
            )

            phi_minus = torch.tensor(
                phi0_np - epsilon * direction,
                dtype=torch.float64
            )

            X_plus = torch.einsum(
                "a,aij->ij",
                phi_plus.to(torch.complex128),
                E
            )

            X_minus = torch.einsum(
                "a,aij->ij",
                phi_minus.to(torch.complex128),
                E
            )

            V_plus = potential_from_X(
                X_plus,
                d,
                p
            )[0].real

            V_minus = potential_from_X(
                X_minus,
                d,
                p
            )[0].real

            V_plus = float(V_plus)
            V_minus = float(V_minus)

        finite_difference = (
            V_plus - V_minus
        ) / (2.0 * epsilon)

        error = abs(
            finite_difference - analytic
        ) / max(
            1.0,
            abs(finite_difference),
            abs(analytic)
        )

        checks.append(error)

        print(
            f"  direction {q+1}: "
            f"analytic={analytic:+.4e}, "
            f"FD={finite_difference:+.4e}, "
            f"relerr={error:.3e}"
        )

    max_directional_error = max(checks)

    print(
        f"  max directional relative error="
        f"{max_directional_error:.3e}"
    )

    # --------------------------------------------------------
    # FINAL VERDICT
    # --------------------------------------------------------

    tolerance = (
        2e-7
        * max(
            1.0,
            abs(V_value),
            np.linalg.norm(phi0_np)
        )
    )

    stationary = (
        gradient_norm < tolerance
    )

    print()
    print(
        "STATIONARITY VERDICT:",
        "PASS" if stationary else "FAIL"
    )

    print(
        f"  tolerance={tolerance:.3e}"
    )

    if not stationary:

        indices = np.argsort(
            np.abs(gradient_np)
        )[-10:][::-1]

        print(
            "Largest gradient components:"
        )

        for index in indices:

            print(
                f"  {index:3d}: "
                f"{gradient_np[index]:+.6e}"
            )

        raise SystemExit(
            "Benchmark point is not stationary "
            "in the full 650."
        )

    if max_directional_error > 2e-5:

        raise SystemExit(
            "Directional derivative validation failed."
        )

    print()
    print(
        "STAGE 16K.1–16K.2 COMPLETE"
    )

    print(
        "REAL 650 BASIS AND FULL STATIONARITY VERIFIED."
    )


if __name__ == "__main__":
    main()
