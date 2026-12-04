#!/usr/bin/env python3
"""
V4 STAGE 16K — FULL 650-DIMENSIONAL VACUUM ANALYSIS

Tests, in order:
  16K.1  Real orthonormal basis of the 650 (2Tr(E_a E_b) = delta_ab)
  16K.2  Stationarity of the trinification vacuum in all 650 directions
  16K.3  Full 650 x 650 Hessian: zero modes, negative eigenvalues,
         comparison with the published BBS scalar spectrum

Method:
  - Hermitian 27x27 matrices <-> R^729 via
        v(H) = [sqrt(2) Re H_ii ; 2 Re H_ij ; 2 Im H_ij]
    so that |v(H)|^2 = 2 Tr(H^2).  SVD of the projected basis
    therefore yields an orthonormal basis in exactly the
    convention 2Tr(E_a E_b) = delta_ab.
  - Potential and its derivatives are evaluated with torch
    autograd (complex128), so the Hessian is exact to machine
    precision, not finite-differenced.

Benchmark parameters (BBS benchmark C):
    M2 = -1, m1 = 1/2, m2 = 1
    lam1..lam5 = 3/20, 1/5, 1/5, 1/5, 3/20

Run:
    python v4_e6_650_hessian.py
"""

import os
import numpy as np
import sympy as sp
import torch

import v4_e6_650_projector as proj
import v4_e6_cubic_invariant as cubic
import v4_e6_650_invariants as inv_mod


N = 27
DIM = 650
D_CACHE = "e6_d_tensor.npy"


# ============================================================
# 1. d TENSOR (cached)
# ============================================================

def build_d_tensor():

    if os.path.exists(D_CACHE):
        return np.load(D_CACHE)

    groups = cubic.build_e6_generators()
    all_generators = []
    for group in groups:
        all_generators.extend(group.values())

    Q, d_dict, poly = cubic.build_and_verify_cubic(
        all_generators
    )

    d = np.zeros((N, N, N), dtype=np.float64)
    for indices, value in d_dict.items():
        d[indices] = float(sp.N(value))

    np.save(D_CACHE, d)
    return d


# ============================================================
# 2. REAL COORDINATE MAP  Hermitian <-> R^729
# ============================================================

def hermitian_basis_mats():
    """729 Hermitian matrices spanning u(N)."""
    mats = []
    kinds = []
    for i in range(N):
        E = np.zeros((N, N), dtype=complex)
        E[i, i] = 1.0
        mats.append(E)
        kinds.append(("d", i, i))
    for i in range(N):
        for j in range(i + 1, N):
            E = np.zeros((N, N), dtype=complex)
            E[i, j] = E[j, i] = 1.0
            mats.append(E)
            kinds.append(("r", i, j))
            E = np.zeros((N, N), dtype=complex)
            E[i, j] = 1j
            E[j, i] = -1j
            mats.append(E)
            kinds.append(("i", i, j))
    return mats, kinds


def vec_hermitian(H):
    """H (27x27 Hermitian) -> R^729 with |v|^2 = 2 Tr(H^2)."""
    v = np.empty(729)
    k = 0
    for i in range(N):
        v[k] = np.sqrt(2.0) * H[i, i].real
        k += 1
    for i in range(N):
        for j in range(i + 1, N):
            v[k] = 2.0 * H[i, j].real
            k += 1
            v[k] = 2.0 * H[i, j].imag
            k += 1
    return v


def unvec_hermitian(v):
    """R^729 -> 27x27 Hermitian."""
    H = np.zeros((N, N), dtype=complex)
    k = 0
    for i in range(N):
        H[i, i] = v[k] / np.sqrt(2.0)
        k += 1
    for i in range(N):
        for j in range(i + 1, N):
            H[i, j] = (v[k] + 1j * v[k + 1]) / 2.0
            H[j, i] = (v[k] - 1j * v[k + 1]) / 2.0
            k += 2
    return H


# ============================================================
# 3. BUILD ORTHONORMAL 650 BASIS  (16K.1)
# ============================================================

def build_650_basis(generators):

    mats, _ = hermitian_basis_mats()

    W = np.empty((729, 729))
    for k, H in enumerate(mats):
        W[:, k] = vec_hermitian(
            inv_mod.project_650(H, generators)
        )

    U, sv, Vt = np.linalg.svd(W, full_matrices=False)

    tol = sv.max() * 1e-10
    rank = int((sv > tol).sum())
    assert rank == DIM, f"650-subspace rank = {rank}"

    basis_vecs = U[:, :DIM]          # orthonormal columns
    basis_mats = np.stack(
        [unvec_hermitian(basis_vecs[:, a]) for a in range(DIM)]
    )

    # Verify: in 650, Hermitian, orthonormal under 2Tr.
    E = basis_mats
    gram = np.einsum(
        "aij,bji->ab", E, E
    ).real * 2.0
    assert np.abs(gram - np.eye(DIM)).max() < 1e-9

    for a in range(0, DIM, 97):  # spot check membership
        resid = np.abs(
            inv_mod.project_650(E[a], generators) - E[a]
        ).max()
        assert resid < 1e-9, f"basis {a} not in 650: {resid}"

    return basis_mats, basis_vecs, sv


# ============================================================
# 4. VACUUM
# ============================================================

def benchmark_params():
    M2 = -1.0
    m1, m2 = 0.5, 1.0
    lams = [0.15, 0.20, 0.20, 0.20, 0.15]
    return M2, m1, m2, lams


def vacuum_point():
    M2, m1, m2, lams = benchmark_params()
    m_eff = (m1 + 10 * m2) / (4 * np.sqrt(3))
    lam_eff = (
        18 * lams[0] + lams[1] + 7 * lams[2]
        + 34 * lams[3] + 4 * lams[4]
    ) / 18
    s = (m_eff + np.sqrt(m_eff**2 - 4 * lam_eff * M2)) / (2 * lam_eff)
    return s, 0.0, m_eff, lam_eff


def singlet_mats(generators):
    QL, QM, QN = proj.build_block_projectors()
    QLn, QMn, QNn = (
        inv_mod.to_np(Q) for Q in (QL, QM, QN)
    )
    S = (QLn - 2 * QMn + QNn) / (6 * np.sqrt(3))
    A = (QLn - QNn) / 6
    return S, A


# ============================================================
# 5. TORCH POTENTIAL
# ============================================================

def make_torch_potential(d_t, params):
    M2, m1, m2, lams = params
    d = torch.tensor(d_t, dtype=torch.complex128)
    l1, l2, l3, l4, l5 = lams

    def potential(c, E):
        X = (c.view(-1, 1, 1) * E).sum(0)
        X2 = X @ X

        I2 = torch.trace(X2)
        I3a = torch.trace(X2 @ X)
        I4a = I2 ** 2
        I4b = torch.trace(X2 @ X2)

        # I3b = sum X_il X_jm X_kn d_lmn d_ijk
        # contract d_lmn with the three column indices first
        C1 = torch.einsum("lmn,kn->lmk", d, X)
        C2 = torch.einsum("lmk,jm->ljk", C1, X)
        C3 = torch.einsum("ljk,il->ijk", C2, X)
        I3b = torch.einsum("ijk,ijk->", C3, d)

        # I4c = sum (X2)_ki (X2)_lj d_ijm d_klm
        # merge the two d's over m first
        E1 = torch.einsum("ijm,klm->ijkl", d, d)
        G1 = torch.einsum("ijkl,ki->ijl", E1, X2)
        I4c = torch.einsum("ijl,lj->", G1, X2)

        # K_mn = sum d_ijm X_ik X_jl d_kln ; I4d = Tr(K^2)
        P1 = torch.einsum("ijm,ik->jkm", d, X)
        P2 = torch.einsum("jkm,jl->klm", P1, X)
        K = torch.einsum("klm,kln->mn", P2, d)
        I4d = torch.trace(K @ K)

        # I4e = sum X_il X_jm (X2)_kn d_lmn d_ijk
        D1 = torch.einsum("lmn,kn->lmk", d, X2)
        D2 = torch.einsum("lmk,jm->ljk", D1, X)
        D3 = torch.einsum("ljk,il->ijk", D2, X)
        I4e = torch.einsum("ijk,ijk->", D3, d)

        V = (
            M2 * I2
            + m1 * I3a
            + m2 * I3b
            + l1 * I4a
            + l2 * I4b
            + l3 * I4c
            + l4 * I4d
            + l5 * I4e
        )
        return V.real

    return potential


# ============================================================
# 6. MAIN
# ============================================================

def main():

    torch.set_default_dtype(torch.float64)

    print("=" * 74)
    print("V4 STAGE 16K — FULL 650-DIMENSIONAL VACUUM ANALYSIS")
    print("=" * 74)

    # ---- build generators / projectors -------------------------
    print("\n[1/6] Building E6 generators and projectors...")
    C, L, R, generators = proj.build_e6_generators()
    gens_np = [inv_mod.to_np(T) for T in generators]
    print(f"      {len(gens_np)} generators.")

    # ---- d tensor ----------------------------------------------
    print("\n[2/6] Building d tensor...")
    d = build_d_tensor()
    print(f"      d shape {d.shape}, nnz={np.count_nonzero(d)}")

    # ---- basis ---------------------------------------------------
    print("\n[3/6] 16K.1 — Building orthonormal 650 basis...")
    basis_mats, basis_vecs, sv = build_650_basis(gens_np)
    print(f"      rank = 650 confirmed; smallest kept singular value"
          f" = {sv[649]:.3e}, first dropped = {sv[650]:.3e}")

    # ---- vacuum --------------------------------------------------
    print("\n[4/6] Constructing benchmark vacuum...")
    s_vac, a_vac, m_eff, lam_eff = vacuum_point()
    S, A = singlet_mats(gens_np)
    X_vac = s_vac * S + a_vac * A

    # vacuum coordinates in the orthonormal basis:
    # c_a = 2 Tr(E_a X_vac)
    c_vac = np.einsum(
        "aij,ji->a", basis_mats, X_vac
    ).real * 2.0

    # cross-check: reconstruction
    X_rec = np.einsum("a,aij->ij", c_vac, basis_mats)
    rec_err = np.abs(X_rec - X_vac).max()
    print(f"      s = {s_vac:.10f}, a = {a_vac}")
    print(f"      m_eff = {m_eff:.10f}, lambda_eff = {lam_eff:.10f}")
    print(f"      vacuum reconstruction error = {rec_err:.3e}")
    assert rec_err < 1e-9

    # ---- torch setup ---------------------------------------------
    E_t = torch.tensor(basis_mats, dtype=torch.complex128)
    c = torch.tensor(c_vac, dtype=torch.float64,
                     requires_grad=True)
    params = benchmark_params()
    potential = make_torch_potential(d, params)

    V0 = potential(c, E_t)
    print(f"\n      V(vacuum) = {V0.item():.10f}")

    # ---- cross-check torch contractions vs verified numpy ------
    rng = np.random.default_rng(7)
    Z = rng.normal(size=(N, N)) + 1j * rng.normal(size=(N, N))
    H = Z + Z.conj().T
    Xr = inv_mod.project_650(H, gens_np)
    c_rand = torch.tensor(
        np.einsum("aij,ji->a", basis_mats, Xr).real * 2.0,
        dtype=torch.float64,
    )
    vn = inv_mod.invariants(Xr, d)
    M2, m1, m2, lams = params
    V_np = (
        M2 * vn["I2"] + m1 * vn["I3a"] + m2 * vn["I3b"]
        + lams[0] * vn["I4a"] + lams[1] * vn["I4b"]
        + lams[2] * vn["I4c"] + lams[3] * vn["I4d"]
        + lams[4] * vn["I4e"]
    )
    V_t = potential(c_rand, E_t).item()
    print(f"      torch/numpy potential cross-check: "
          f"{V_t:.10f} vs {float(np.real(V_np)):.10f} "
          f"(diff {abs(V_t - float(np.real(V_np))):.3e})")
    assert abs(V_t - float(np.real(V_np))) < 1e-8

    # ---- 16K.2 stationarity --------------------------------------
    print("\n[5/6] 16K.2 — Stationarity (all 650 directions)...")
    grad = torch.autograd.grad(V0, c)[0]
    g = grad.detach().numpy()
    gmax = np.abs(g).max()
    print(f"      max |grad_a| = {gmax:.3e}")

    # gradient should live only in span{S,A}; check overlap
    # with singlet directions via coords of S and A
    cS = np.einsum("aij,ji->a", basis_mats, S).real * 2.0
    cA = np.einsum("aij,ji->a", basis_mats, A).real * 2.0
    g_perp = g - np.dot(g, cS) * cS - np.dot(g, cA) * cA
    print(f"      gradient component along S = {np.dot(g, cS):.3e}")
    print(f"      gradient component along A = {np.dot(g, cA):.3e}")
    print(f"      max |grad| outside singlet plane = "
          f"{np.abs(g_perp).max():.3e}")

    if gmax > 1e-7:
        print("\n      *** VACUUM NOT STATIONARY — stopping before"
              " Hessian. ***")
        idx = np.argsort(-np.abs(g))[:10]
        for i in idx:
            print(f"        dir {i}: grad = {g[i]:.6e}")
        return

    print("      PASS: stationary in all 650 directions.")

    # ---- 16K.3 Hessian -------------------------------------------
    print("\n[6/6] 16K.3 — Full Hessian via autograd...")
    H = torch.autograd.functional.hessian(
        lambda cc: potential(cc, E_t), c.detach()
    ).numpy()
    H = 0.5 * (H + H.T)

    eigvals, eigvecs = np.linalg.eigh(H)

    # zero-mode count
    ztol = 1e-6
    n_zero = int((np.abs(eigvals) < ztol).sum())
    n_neg = int((eigvals < -ztol).sum())

    print(f"      zero modes (<{ztol}): {n_zero}   (expect 54)")
    print(f"      negative modes:       {n_neg}")

    # cluster positive eigenvalues
    pos = eigvals[eigvals > ztol]
    print(f"\n      positive eigenvalues: {len(pos)}")
    # simple clustering
    clusters = []
    for ev in pos:
        if clusters and abs(ev - clusters[-1][0]) < 1e-4:
            clusters[-1][1] += 1
            clusters[-1][0] = (clusters[-1][0] *
                               (clusters[-1][1] - 1) + ev) / clusters[-1][1]
        else:
            clusters.append([ev, 1])

    print("\n      eigenvalue clusters (value x multiplicity):")
    for val, cnt in clusters:
        print(f"        {val:12.6f}  x{cnt}")

    # compare with BBS Table 6 benchmark masses
    print("\n      BBS benchmark masses (benchmark_verify):")
    bbs = [
        ("(1,1,1)_1", 1, 6.346619787),
        ("(1,1,1)_2", 1, 13.039859362),
        ("(8,1,1)", 8, 0.810472842),
        ("(1,8,1)+(1,1,8)", 16, 3.647022589),
        ("(3,3bar,3bar)_1", 54, 5.311616803),
        ("Goldstone", 54, 0.0),
        ("(3,6,3bar)+(3,3bar,6)", 216, 1.471698687),
        ("(6,3,3)", 108, 0.499964933),
        ("(8,8,1)+(8,1,8)", 128, 1.989824760),
        ("(1,8,8)", 64, 0.423362494),
    ]
    for name, mult, mass in bbs:
        print(f"        {name:28s} x{mult:3d}   {mass:10.6f}")

    np.save("hessian_650.npy", H)
    np.save("hessian_eigvals.npy", eigvals)
    print("\n      saved hessian_650.npy, hessian_eigvals.npy")


if __name__ == "__main__":
    main()
