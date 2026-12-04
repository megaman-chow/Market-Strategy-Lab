#!/usr/bin/env python3
"""
V4 STAGE 16M — CLASSIFY THE QUARTIC MINIMUM ORBIT

Tests:
  M.1  Reproduce Q_min with more restarts / tighter convergence.
  M.2  Constrained stationarity on S^649 (projected gradient ~ 0).
  M.3  Stabilizer dimension:  dim ker(T -> i[T, X_min]).
  M.4  Orbit identification: stabilizer sector content,
       X_min eigenvalue spectrum, comparison with vacuum orbit.

Run:
    python v4_e6_650_minimum_classify.py
"""

import numpy as np
import torch

import v4_e6_650_projector as proj
import v4_e6_650_invariants as inv_mod
import v4_e6_650_hessian as hess
import v4_e6_650_boundedness as bd


N = 27
DIM = 650
BASIS_CACHE = "e6_basis_650.npy"


def load_basis(gens_np):
    import os
    if os.path.exists(BASIS_CACHE):
        return np.load(BASIS_CACHE)
    basis_mats, _, _ = hess.build_650_basis(gens_np)
    np.save(BASIS_CACHE, basis_mats)
    return basis_mats


def sphere_stationarity(c, E, d, lams):
    """|| grad Q - (grad Q . c) c || at unit c."""
    ct = torch.tensor(c, dtype=torch.float64,
                      requires_grad=True)
    q = bd.quartic_potential(ct.unsqueeze(0), E, d, lams).sum()
    g = torch.autograd.grad(q, ct)[0]
    gtan = g - torch.dot(g, ct) * ct
    return float(gtan.norm()), float(g.norm())


def stabilizer_analysis(cstar, basis_mats, gens_np):
    """Build M[a,A] = 2Tr(E_a * i[T_A, X_min]); stabilizer = ker M."""
    X = np.einsum("a,aij->ij", cstar, basis_mats)
    M = np.zeros((DIM, 78))
    for A, T in enumerate(gens_np):
        comm = 1j * (T @ X - X @ T)   # Hermitian
        M[:, A] = np.einsum(
            "aij,ji->a", basis_mats, comm
        ).real * 2.0
    sv = np.linalg.svd(M, compute_uv=False)
    tol = sv.max() * 1e-8
    rank = int((sv > tol).sum())
    stab_dim = 78 - rank
    # kernel basis = right singular vectors with sv ~ 0
    U, S, Vt = np.linalg.svd(M)
    kernel = Vt[rank:]              # rows = kernel vectors in T_A basis
    return stab_dim, rank, kernel, sv, X


def sector_content(kernel):
    """kernel rows are vectors in the 78-generator basis.
    Generators: 0-7 C, 8-15 L, 16-23 R, 24-77 t/tbar."""
    if len(kernel) == 0:
        return {}
    K = np.abs(kernel) ** 2
    K /= K.sum(axis=1, keepdims=True)
    sectors = {"C": K[:, 0:8].sum(1), "L": K[:, 8:16].sum(1),
               "R": K[:, 16:24].sum(1), "t": K[:, 24:].sum(1)}
    out = {}
    for name, arr in sectors.items():
        out[name] = (float(arr.mean()), float(arr.max()))
    return out


def main():
    torch.set_default_dtype(torch.float64)

    print("=" * 74)
    print("V4 STAGE 16M — CLASSIFY THE QUARTIC MINIMUM ORBIT")
    print("=" * 74)

    print("\n[1/6] Building generators, d, basis...")
    C, L, R, generators = proj.build_e6_generators()
    gens_np = [inv_mod.to_np(T) for T in generators]
    d_np = hess.build_d_tensor()
    basis_mats = load_basis(gens_np)
    E = torch.tensor(basis_mats, dtype=torch.complex128)
    d = torch.tensor(d_np, dtype=torch.complex128)
    M2, m1, m2, lams = hess.benchmark_params()

    # ---- M.1 reproduce minimum ----------------------------------
    print("\n[2/6] M.1 — reproducing Q_min (8 groups x 32)...")
    all_q, all_dirs = [], []
    for g in range(8):
        q, dirs, _ = bd.minimize(32, 1200, 0.02, E, d, lams,
                                 seed=5000 + g)
        all_q.extend(q.tolist())
        all_dirs.extend(dirs[:3])
        print(f"      group {g}: min={q[0]:.8e}")
    all_q = np.array(all_q)
    gmin = float(all_q.min())
    # take the best direction overall
    cstar = all_dirs[int(np.argmin(
        [bd.quartic_potential(
            torch.tensor(x, dtype=torch.float64).unsqueeze(0),
            E, d, lams).item() for x in all_dirs]))]
    print(f"      global min Q = {gmin:.8e}")
    print(f"      spread of batch minima: "
          f"[{all_q.min():.6e}, {np.median(all_q):.6e}]")

    # ---- M.2 sphere stationarity --------------------------------
    print("\n[3/6] M.2 — constrained stationarity on S^649...")
    gtan, gfull = sphere_stationarity(cstar, E, d, lams)
    print(f"      |grad Q| = {gfull:.3e}")
    print(f"      |tangential grad| = {gtan:.3e}")
    print("      PASS" if gtan < 1e-8 else "      CHECK TOLERANCE")

    # ---- M.3 stabilizer ------------------------------------------
    print("\n[4/6] M.3 — stabilizer dimension...")
    stab_dim, rank, kernel, sv, X = stabilizer_analysis(
        cstar, basis_mats, gens_np)
    print(f"      rank[T -> i[T,X_min]] = {rank}")
    print(f"      stabilizer dimension = {stab_dim}")
    print(f"      orbit dimension = {rank}")
    print(f"      singular values near cutoff: "
          f"{sv[max(0,rank-3):rank+3]}")

    # ---- M.4 identify orbit --------------------------------------
    print("\n[5/6] M.4 — orbit identification...")
    print(f"      X_min eigenvalues (27):")
    ev = np.linalg.eigvalsh(X)
    print("      " + " ".join(f"{v:+.4f}" for v in ev))

    sec = sector_content(kernel)
    print("      stabilizer sector content (mean/max weight):")
    for name, (mn, mx) in sec.items():
        print(f"        {name}: mean={mn:.3f} max={mx:.3f}")

    # compare with vacuum orbit: stabilizer of X_vac = s*S
    s_vac, _, _, _ = hess.vacuum_point()
    S, A = hess.singlet_mats(gens_np)
    cvac = np.einsum("aij,ji->a", basis_mats, s_vac * S
                     ).real * 2.0
    cvac /= np.linalg.norm(cvac)
    # stabilizer of S direction: compute directly on S matrix
    Mvac = np.zeros((DIM, 78))
    for A_, T in enumerate(gens_np):
        comm = 1j * (T @ S - S @ T)
        Mvac[:, A_] = np.einsum(
            "aij,ji->a", basis_mats, comm).real * 2.0
    svac = np.linalg.svd(Mvac, compute_uv=False)
    tol = svac.max() * 1e-8
    print(f"\n      vacuum (S) orbit: stabilizer dim = "
          f"{78 - int((svac > tol).sum())}  "
          f"(expect 24 = SU(3)^3, orbit dim = "
          f"{int((svac > tol).sum())})")

    print("\n[6/6] DONE")


if __name__ == "__main__":
    main()
