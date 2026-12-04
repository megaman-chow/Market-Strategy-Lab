#!/usr/bin/env python3
"""
V4 STAGE 16I — REAL E6 650 AND INVARIANT POTENTIAL

Builds the real 650 representation and all 7 non-quadratic
renormalizable invariants using the E6 fundamental d tensor.

Dependencies:
    numpy
    sympy

Existing project files:
    v4_e6_650_projector.py
    v4_e6_cubic_invariant.py

Run:
    python v4_e6_650_invariants.py
"""

import numpy as np
import sympy as sp

import v4_e6_650_projector as proj
import v4_e6_cubic_invariant as cubic


N = 27
I27 = np.eye(N, dtype=complex)


# ============================================================
# 1. CONVERT SYMBOLIC GENERATORS
# ============================================================

def to_np(M):
    return np.array(
        [
            [complex(sp.N(M[i, j], 15)) for j in range(N)]
            for i in range(N)
        ],
        dtype=complex
    )


# ============================================================
# 2. BUILD THE E6 PROJECTORS
# ============================================================

def build_generators():

    C, L, R, generators = proj.build_e6_generators()

    return [to_np(T) for T in generators]


def project_singlet(X):
    return np.trace(X) / N * I27


def project_adjoint(X, generators):

    result = np.zeros_like(X, dtype=complex)

    for T in generators:
        result += T * np.trace(T.conj().T @ X) / 3.0

    return result


def project_650(X, generators):

    return (
        X
        - project_singlet(X)
        - project_adjoint(X, generators)
    )


# ============================================================
# 3. BUILD THE FUNDAMENTAL E6 d TENSOR
# ============================================================

def build_d_tensor():

    C, L, R, t, tbar = cubic.build_e6_generators()

    all_generators = cubic.verify_e6_brackets(
        C, L, R, t, tbar
    )

    Q, d_dict, polynomial = cubic.build_and_verify_cubic(
        all_generators
    )

    d = np.zeros((N, N, N), dtype=float)

    for indices, value in d_dict.items():
        d[indices] = float(sp.N(value))

    return d


# ============================================================
# 4. REAL-STRUCTURE AND DIMENSION AUDIT
# ============================================================

def hermitian_basis():

    basis = []

    # Diagonal real matrices.
    for i in range(N):
        E = np.zeros((N, N), dtype=complex)
        E[i, i] = 1
        basis.append(E)

    # Real symmetric and imaginary antisymmetric matrices.
    for i in range(N):
        for j in range(i + 1, N):

            E = np.zeros((N, N), dtype=complex)
            E[i, j] = 1
            E[j, i] = 1
            basis.append(E)

            E = np.zeros((N, N), dtype=complex)
            E[i, j] = 1j
            E[j, i] = -1j
            basis.append(E)

    return basis


def audit_real_structure(generators):

    rng = np.random.default_rng(16)

    Z = (
        rng.normal(size=(N, N))
        + 1j * rng.normal(size=(N, N))
    )

    residual = np.max(
        np.abs(
            project_650(Z.conj().T, generators)
            - project_650(Z, generators).conj().T
        )
    )

    basis = hermitian_basis()

    columns = np.column_stack([
        project_650(E, generators).reshape(-1)
        for E in basis
    ])

    real_matrix = np.vstack([
        columns.real,
        columns.imag
    ])

    real_rank = np.linalg.matrix_rank(
        real_matrix,
        tol=1e-8
    )

    print("REAL STRUCTURE")
    print("-" * 60)
    print("Hermitian compatibility residual:", residual)
    print("Hermitian basis dimension:", len(basis))
    print("Real 650 rank:", real_rank)

    assert residual < 1e-10
    assert real_rank == 650


# ============================================================
# 5. INVARIANT POLYNOMIALS
# ============================================================

def invariants(X, d):

    X2 = X @ X

    # Quadratic.
    I2 = np.trace(X2)

    # Cubic invariant 1.
    I3a = np.trace(X2 @ X)

    # Cubic invariant 2.
    I3b = np.einsum(
        "il,jm,kn,lmn,ijk->",
        X, X, X, d, d,
        optimize=True
    )

    # Quartic invariant 1.
    I4a = I2 ** 2

    # Quartic invariant 2.
    I4b = np.trace(X2 @ X2)

    # Quartic invariant 3.
    I4c = np.einsum(
        "ki,lj,ijm,klm->",
        X2, X2, d, d,
        optimize=True
    )

    # Quartic invariant 4.
    #
    # Define K = d^T (X tensor X) d.
    # This avoids constructing a dense 729 x 729
    # intermediate tensor.

    K = np.einsum(
        "ijm,ik,jl,kln->mn",
        d, X, X, d,
        optimize=True
    )

    I4d = np.trace(K @ K)

    # Quartic invariant 5.
    I4e = np.einsum(
        "il,jm,kn,lmn,ijk->",
        X, X, X2, d, d,
        optimize=True
    )

    return {
        "I2": I2,
        "I3a": I3a,
        "I3b": I3b,
        "I4a": I4a,
        "I4b": I4b,
        "I4c": I4c,
        "I4d": I4d,
        "I4e": I4e
    }


# ============================================================
# 6. COMPLETE RENORMALIZABLE 650 POTENTIAL
# ============================================================

def potential(
    X,
    d,
    M2,
    m1,
    m2,
    lam1,
    lam2,
    lam3,
    lam4,
    lam5
):

    v = invariants(X, d)

    return (
        M2 * v["I2"]
        + m1 * v["I3a"]
        + m2 * v["I3b"]
        + lam1 * v["I4a"]
        + lam2 * v["I4b"]
        + lam3 * v["I4c"]
        + lam4 * v["I4d"]
        + lam5 * v["I4e"]
    )


# ============================================================
# 7. RANDOM REAL 650 FIELD
# ============================================================

def random_650(rng, generators):

    Z = (
        rng.normal(size=(N, N))
        + 1j * rng.normal(size=(N, N))
    )

    H = Z + Z.conj().T

    return project_650(H, generators)


# ============================================================
# 8. E6 TRANSFORMATION
# ============================================================

def transform(X, T, theta=0.23):

    eigenvalues, eigenvectors = np.linalg.eigh(T)

    U = (
        eigenvectors
        * np.exp(-1j * theta * eigenvalues)
    ) @ eigenvectors.conj().T

    return U @ X @ U.conj().T


# ============================================================
# 9. INVARIANCE AUDIT
# ============================================================

def audit_invariance(generators, d):

    rng = np.random.default_rng(2026)

    X = random_650(rng, generators)

    original = invariants(X, d)

    residuals = {
        key: 0.0 for key in original
    }

    for T in generators:

        Xt = transform(X, T)

        transformed = invariants(Xt, d)

        for key in original:

            error = abs(
                transformed[key] - original[key]
            ) / (1.0 + abs(original[key]))

            residuals[key] = max(
                residuals[key],
                float(error)
            )

    print()
    print("E6 INVARIANCE AUDIT")
    print("-" * 60)

    for key, value in residuals.items():
        print(f"{key}: {value:.3e}")
        assert value < 1e-9


# ============================================================
# 10. NUMERICAL INDEPENDENCE AUDIT
# ============================================================

def audit_independence(generators, d):

    rng = np.random.default_rng(650)

    cubic_values = []
    quartic_values = []

    for _ in range(20):

        X = random_650(rng, generators)
        v = invariants(X, d)

        cubic_values.append([
            np.real(v["I3a"]),
            np.real(v["I3b"])
        ])

        quartic_values.append([
            np.real(v["I4a"]),
            np.real(v["I4b"]),
            np.real(v["I4c"]),
            np.real(v["I4d"]),
            np.real(v["I4e"])
        ])

    C = np.asarray(cubic_values)
    Q = np.asarray(quartic_values)

    # Normalize columns before measuring rank.
    C /= np.linalg.norm(C, axis=0)
    Q /= np.linalg.norm(Q, axis=0)

    cubic_rank = np.linalg.matrix_rank(C, tol=1e-9)
    quartic_rank = np.linalg.matrix_rank(Q, tol=1e-9)

    print()
    print("INVARIANT INDEPENDENCE")
    print("-" * 60)
    print("Cubic invariant rank:", cubic_rank)
    print("Quartic invariant rank:", quartic_rank)

    assert cubic_rank == 2
    assert quartic_rank == 5


# ============================================================
# 11. MAIN
# ============================================================

def main():

    print()
    print("V4 STAGE 16I — E6 650 INVARIANTS")
    print("=" * 65)

    generators = build_generators()

    print("E6 generators:", len(generators))

    assert len(generators) == 78

    d = build_d_tensor()

    print("Fundamental d tensor constructed.")
    print(
        "d normalization residual:",
        np.max(
            np.abs(
                np.einsum("ikl,jkl->ij", d, d)
                - 10 * np.eye(N)
            )
        )
    )

    audit_real_structure(generators)
    audit_invariance(generators, d)
    audit_independence(generators, d)

    print()
    print("ALL STAGE 16I INVARIANT TESTS PASSED.")


if __name__ == "__main__":
    main()
