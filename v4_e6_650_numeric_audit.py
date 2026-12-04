#!/usr/bin/env python3
"""
STAGE 16H — NUMERICAL FULL-BASIS AUDIT OF THE E6 650 SUBSPACE

The symbolic projector script tests [T,Y] invariance on ONE sample
matrix. This audit tests the commutator action of all 78 generators
on ALL 729 basis elements of End(27), numerically, and verifies:

  1. rank(P650) = 650 exactly
  2. P650 is idempotent and orthogonal to P1, P78
  3. ad_T preserves the 650 subspace for every generator T
  4. The quadratic Casimir eigenvalue on the 650 subspace
  5. S and A singlet directions: membership, normalization,
     SU(3)^3 commutativity
"""

import numpy as np
import sympy as sp
import importlib.util
import sys

spec = importlib.util.spec_from_file_location(
    "proj", "v4_e6_650_projector.py"
)
proj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proj)


def to_np(M):
    return np.array(
        [[complex(sp.N(M[i, j], 15)) for j in range(27)]
         for i in range(27)],
        dtype=complex,
    )


def main():
    C, L, R, generators = proj.build_e6_generators()
    gens = [to_np(T) for T in generators]
    sub = [to_np(T) for T in C + L + R]

    I27 = np.eye(27, dtype=complex)
    assert len(gens) == 78

    # Hilbert-Schmidt inner product <A,B> = Tr(A^dag B)
    def hs(A, B):
        return np.trace(A.conj().T @ B)

    # Projector matrices as superoperators on vec(End(27)).
    # Work directly on the 27x27 matrix level instead.

    def project_singlet(X):
        return np.trace(X) / 27 * I27

    def project_adjoint(X):
        out = np.zeros((27, 27), dtype=complex)
        for T in gens:
            out += T * np.trace(T.conj().T @ X) / 3
        return out

    def project_650(X):
        return X - project_singlet(X) - project_adjoint(X)

    # --- rank of P650 via action on basis -------------------------
    basis = []
    for i in range(27):
        for j in range(27):
            E = np.zeros((27, 27), dtype=complex)
            E[i, j] = 1
            basis.append(E)

    P650_cols = np.stack(
        [project_650(E).reshape(-1) for E in basis], axis=1
    )
    rank650 = np.linalg.matrix_rank(P650_cols, tol=1e-8)
    print(f"rank(P650) = {rank650}  (expect 650)")

    # --- idempotence / orthogonality on random samples -----------
    rng = np.random.default_rng(0)
    max_idem = max_orth = 0.0
    for _ in range(200):
        X = rng.standard_normal((27, 27)) + 1j * rng.standard_normal((27, 27))
        Y = project_650(X)
        max_idem = max(max_idem, np.abs(project_650(Y) - Y).max())
        # orthogonality: P650 output must be traceless and
        # orthogonal to every generator
        tr = abs(np.trace(Y))
        gen_ip = max(abs(hs(T, Y)) for T in gens)
        max_orth = max(max_orth, tr, gen_ip)
    print(f"max |P650^2 - P650| sample = {max_idem:.3e}")
    print(f"max singlet/adjoint leakage   = {max_orth:.3e}")

    # --- ad-invariance on the FULL basis -------------------------
    # For every E_ij and every generator T:
    #   P650([T, P650(E_ij)]) == [T, P650(E_ij)]
    # and P650([T,E_ij]) stays in 650 (equivalent).
    worst = 0.0
    for T in gens:
        for E in basis:
            Y = project_650(E)
            comm = T @ Y - Y @ T
            proj_comm = project_650(comm)
            resid = np.abs(proj_comm - comm).max()
            if resid > worst:
                worst = resid
    print(f"max 650-invariance residual over all 78 x 729 = {worst:.3e}")

    # --- Casimir eigenvalue on 650 -------------------------------
    # C2 = sum_A T_A^2 acts on End(27) by commutator:
    #   C2 . X = sum_A [T_A, [T_A, X]]
    # Pick a random 650 element, measure eigenvalue.
    X = project_650(
        rng.standard_normal((27, 27)) + 1j * rng.standard_normal((27, 27))
    )
    C2X = np.zeros_like(X)
    for T in gens:
        C2X += T @ (T @ X - X @ T) - (T @ X - X @ T) @ T
    # Rayleigh quotient <X, C2 X>/<X,X>
    num = hs(X, C2X)
    den = hs(X, X)
    casimir = (num / den).real
    print(f"quadratic Casimir eigenvalue on 650 ~ {casimir:.6f}")
    # For comparison, on the adjoint subspace it should be 2 h* (E6: 2h*=24 in
    # conventions where Tr(TT)=3 delta -> C2 = 12? compute empirically below)
    Y = project_adjoint(rng.standard_normal((27, 27)) + 1j * rng.standard_normal((27, 27)))
    C2Y = np.zeros_like(Y)
    for T in gens:
        C2Y += T @ (T @ Y - Y @ T) - (T @ Y - Y @ T) @ T
    cas_adj = (hs(Y, C2Y) / hs(Y, Y)).real
    print(f"quadratic Casimir eigenvalue on 78  ~ {cas_adj:.6f}")

    # --- singlet directions ---------------------------------------
    QL, QM, QN = proj.build_block_projectors()
    QLn, QMn, QNn = to_np(QL), to_np(QM), to_np(QN)

    S = (QLn - 2 * QMn + QNn) / (6 * np.sqrt(3))
    A = (QLn - QNn) / 6

    for name, M in (("S", S), ("A", A)):
        Mn = to_np(M)
        in650 = np.abs(project_650(Mn) - Mn).max()
        comm_max = max(
            np.abs(T @ Mn - Mn @ T).max() for T in sub
        )
        norm = np.trace(Mn.conj().T @ Mn).real
        print(
            f"{name}: 650-residual={in650:.3e} "
            f"SU(3)^3-comm={comm_max:.3e} Tr(M^dag M)={norm:.6f}"
        )

    print("DONE")


if __name__ == "__main__":
    main()
