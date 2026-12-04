#!/usr/bin/env python3
"""Stage 16L diagnostic: characterize the quartic minimum direction."""

import numpy as np
import torch

import v4_e6_650_projector as proj
import v4_e6_650_invariants as inv_mod
import v4_e6_650_hessian as hess
import v4_e6_650_boundedness as bd


def main():
    torch.set_default_dtype(torch.float64)

    C, L, R, generators = proj.build_e6_generators()
    gens_np = [inv_mod.to_np(T) for T in generators]
    d_np = hess.build_d_tensor()
    basis_mats, _, _ = hess.build_650_basis(gens_np)
    E = torch.tensor(basis_mats, dtype=torch.complex128)
    d = torch.tensor(d_np, dtype=torch.complex128)
    M2, m1, m2, lams = hess.benchmark_params()

    def q_of(c):
        c = torch.tensor(np.atleast_2d(c), dtype=torch.float64)
        with torch.no_grad():
            return bd.quartic_potential(c, E, d, lams).numpy()

    # singlet directions, unit norm
    S, A = hess.singlet_mats(gens_np)
    for name, M in (("S", S), ("A", A)):
        c = np.einsum("aij,ji->a", basis_mats, M).real * 2.0
        c /= np.linalg.norm(c)
        print(f"Q(unit {name}) = {q_of(c)[0]:.6e}")

    # vacuum direction
    s_vac, _, _, _ = hess.vacuum_point()
    Xv = s_vac * S
    cv = np.einsum("aij,ji->a", basis_mats, Xv).real * 2.0
    cv /= np.linalg.norm(cv)
    print(f"Q(unit vacuum dir) = {q_of(cv)[0]:.6e}")

    # rerun descent, keep best direction
    q, dirs, best = bd.minimize(24, 600, 0.03, E, d, lams, seed=999)
    print(f"\nmin Q = {q[0]:.6e}")
    cstar = dirs[0]

    # singlet overlap of the minimizing direction
    cS = np.einsum("aij,ji->a", basis_mats, S).real * 2.0
    cA = np.einsum("aij,ji->a", basis_mats, A).real * 2.0
    cS /= np.linalg.norm(cS)
    cA /= np.linalg.norm(cA)
    print(f"overlap with S: {abs(np.dot(cstar, cS)):.4f}")
    print(f"overlap with A: {abs(np.dot(cstar, cA)):.4f}")

    # is the min direction (approximately) an eigenvector of
    # the Hessian at the vacuum? compare spectra
    H = np.load("hessian_650.npy")
    w, V = np.linalg.eigh(H)
    proj_coeff = V.T @ cstar
    top = np.argsort(-np.abs(proj_coeff))[:6]
    print("\nmin-direction overlap with Hessian eigenvectors:")
    for i in top:
        print(f"  eigval {w[i]:10.5f}  overlap {proj_coeff[i]:+.4f}")

    # distinctness of batch minima: pairwise distances of top dirs
    print(f"\nbatch minima spread: min={q.min():.6e} "
          f"max(top5)={q[:5].max():.6e}")


if __name__ == "__main__":
    main()
