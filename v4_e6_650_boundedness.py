#!/usr/bin/env python3
"""
V4 STAGE 16L — GLOBAL BOUNDEDNESS OF THE E6 650 POTENTIAL

Question: is V(X) bounded below on the real 650-dimensional
field space at Benchmark C?

Strategy:
  At large |X| the quartic part dominates:

      V(t X) = t^2 * (mass/cubic terms) + t^4 * Q(X)

  so V is bounded below only if the quartic form

      Q(X) = lam1 I4a + lam2 I4b + lam3 I4c + lam4 I4d + lam5 I4e

  is non-negative on the unit sphere (and strictly positive
  unless lower-order terms save flat directions).

  We therefore minimize Q on S^649 numerically:
    1. Survey: random directions, coordinate axes, singlets.
    2. Batched Adam descent with many random restarts.

  A negative minimum is a proof of unboundedness (the cubic
  and mass terms are lower order).  A positive minimum is
  strong numerical evidence, not a proof.

Run:
    python v4_e6_650_boundedness.py
"""

import numpy as np
import torch

import v4_e6_650_projector as proj
import v4_e6_650_invariants as inv_mod
import v4_e6_650_hessian as hess


N = 27
DIM = 650


# ============================================================
# 1. QUARTIC FORM  (batched over leading dimension)
# ============================================================

def quartic_invariants(X, d):
    """X: (B,27,27) complex.  Returns dict of (B,) tensors."""
    X2 = X @ X

    I2 = torch.einsum("bii->b", X2)
    I4a = I2 * I2
    I4b = torch.einsum("bii->b", X2 @ X2)

    # I4c = sum X2_ki X2_lj d_ijm d_klm
    # contract d_klm with X2_lj first (27^3 intermediates only)
    U = torch.einsum("klm,blj->bkmj", d, X2)
    T = torch.einsum("bki,bkmj->bijm", X2, U)
    I4c = torch.einsum("bijm,ijm->b", T, d)

    # K_mn = sum d_ijm X_ik X_jl d_kln ; I4d = Tr(K^2)
    P1 = torch.einsum("ijm,bik->bjkm", d, X)
    P2 = torch.einsum("bjkm,bjl->bklm", P1, X)
    K = torch.einsum("bklm,kln->bmn", P2, d)
    I4d = torch.einsum("bmn,bnm->b", K, K)

    # I4e = sum X_il X_jm (X2)_kn d_lmn d_ijk
    D1 = torch.einsum("lmn,bkn->blmk", d, X2)
    D2 = torch.einsum("blmk,bjm->bljk", D1, X)
    D3 = torch.einsum("bljk,bil->bijk", D2, X)
    I4e = torch.einsum("bijk,ijk->b", D3, d)

    return {
        "I4a": I4a, "I4b": I4b, "I4c": I4c,
        "I4d": I4d, "I4e": I4e,
    }


def quartic_potential(c, E, d, lams):
    """c: (B,650) real coords.  Returns (B,) quartic values."""
    X = (c.view(-1, DIM, 1, 1) * E).sum(1)
    v = quartic_invariants(X, d)
    l1, l2, l3, l4, l5 = lams
    return (l1 * v["I4a"] + l2 * v["I4b"] + l3 * v["I4c"]
            + l4 * v["I4d"] + l5 * v["I4e"]).real


def full_potential_ray(c, E, d, params):
    """V(t * X(c)) expanded: returns V as function of t (B,)."""
    M2, m1, m2, lams = params
    X = (c.view(-1, DIM, 1, 1) * E).sum(1)
    X2 = X @ X

    I2 = torch.einsum("bii->b", X2)
    I3a = torch.einsum("bii->b", X2 @ X)

    C1 = torch.einsum("lmn,bkn->blmk", d, X)
    C2 = torch.einsum("blmk,bjm->bljk", C1, X)
    C3 = torch.einsum("bljk,bil->bijk", C2, X)
    I3b = torch.einsum("bijk,ijk->b", C3, d)

    v = quartic_invariants(X, d)
    l1, l2, l3, l4, l5 = lams
    Q = (l1 * v["I4a"] + l2 * v["I4b"] + l3 * v["I4c"]
         + l4 * v["I4d"] + l5 * v["I4e"]).real

    # V(tX) = M2 t^2 I2 + (m1 I3a + m2 I3b) t^3 + Q t^4
    return I2, I3a, I3b, Q


# ============================================================
# 2. SURVEY
# ============================================================

def survey(E, d, lams, basis_mats, gens_np):

    rng = np.random.default_rng(1234)
    results = []

    def eval_q(c_np):
        c = torch.tensor(c_np, dtype=torch.float64)
        with torch.no_grad():
            return quartic_potential(
                c.unsqueeze(0), E, d, lams
            ).item()

    # random directions
    for _ in range(300):
        c = rng.normal(size=DIM)
        c /= np.linalg.norm(c)
        results.append(("random", eval_q(c)))

    # coordinate axes
    for a in range(DIM):
        c = np.zeros(DIM)
        c[a] = 1.0
        results.append(("axis", eval_q(c)))

    # singlet directions S, A
    S, A = hess.singlet_mats(gens_np)
    for name, M in (("S", S), ("A", A)):
        c = np.einsum("aij,ji->a", basis_mats, M).real * 2.0
        c /= np.linalg.norm(c)
        results.append((f"singlet-{name}", eval_q(c)))

    vals = np.array([r[1] for r in results])
    print("QUARTIC SURVEY (unit-norm directions)")
    print("-" * 60)
    print(f"  samples: {len(results)}")
    print(f"  min Q = {vals.min():.6e}")
    print(f"  max Q = {vals.max():.6e}")
    print(f"  mean Q = {vals.mean():.6e}")
    neg = [(n, v) for n, v in results if v < 0]
    print(f"  negative samples: {len(neg)}")
    for n, v in sorted(neg, key=lambda t: t[1])[:10]:
        print(f"    {n}: {v:.6e}")
    return vals.min()


# ============================================================
# 3. GRADIENT-DESCENT MINIMIZATION ON S^649
# ============================================================

def minimize(basis_size, iters, lr, E, d, lams, seed):

    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)

    y = torch.tensor(
        rng.normal(size=(basis_size, DIM)),
        dtype=torch.float64,
        requires_grad=True,
    )
    opt = torch.optim.Adam([y], lr=lr)

    best = (np.inf, None)
    for it in range(iters):
        yn = y / y.norm(dim=1, keepdim=True)
        q = quartic_potential(yn, E, d, lams)
        loss = q.sum()
        opt.zero_grad()
        loss.backward()
        opt.step()
        with torch.no_grad():
            qn = q.detach().numpy()
            i = int(qn.argmin())
            if qn[i] < best[0]:
                best = (float(qn[i]),
                        yn[i].detach().numpy().copy())

    # final polish: report all batch minima
    with torch.no_grad():
        yn = y / y.norm(dim=1, keepdim=True)
        q = quartic_potential(yn, E, d, lams).numpy()
    order = np.argsort(q)
    return q[order], [yn[i].detach().numpy().copy()
                      for i in order[:5]], best


# ============================================================
# 4. MAIN
# ============================================================

def main():

    torch.set_default_dtype(torch.float64)

    print("=" * 74)
    print("V4 STAGE 16L — GLOBAL BOUNDEDNESS AUDIT")
    print("=" * 74)

    print("\n[1/5] Building generators, d tensor, 650 basis...")
    C, L, R, generators = proj.build_e6_generators()
    gens_np = [inv_mod.to_np(T) for T in generators]
    d_np = hess.build_d_tensor()
    basis_mats, basis_vecs, sv = hess.build_650_basis(gens_np)
    E = torch.tensor(basis_mats, dtype=torch.complex128)
    d = torch.tensor(d_np, dtype=torch.complex128)
    print(f"      basis ready ({len(basis_mats)} directions)")

    M2, m1, m2, lams = hess.benchmark_params()

    print("\n[2/5] Quartic survey on unit sphere...")
    survey_min = survey(E, d, lams, basis_mats, gens_np)

    print("\n[3/5] Batched gradient descent on S^649...")
    all_minima = []
    all_dirs = []
    n_groups, batch, iters = 6, 24, 600
    for g in range(n_groups):
        q, dirs, _ = minimize(
            batch, iters, lr=0.03, E=E, d=d, lams=lams,
            seed=1000 + g,
        )
        all_minima.extend(q.tolist())
        all_dirs.extend(dirs)
        print(f"      group {g}: batch min = {q[0]:.6e}, "
              f"median = {np.median(q):.6e}")

    all_minima = np.array(all_minima)
    gmin = float(all_minima.min())
    print(f"\n      GLOBAL MIN Q found = {gmin:.6e}")
    print(f"      (# of batch minima below 1e-3: "
          f"{int((all_minima < 1e-3).sum())}/{len(all_minima)})")

    print("\n[4/5] Interpretation...")
    if gmin < -1e-8:
        print("      NEGATIVE QUARTIC DIRECTION FOUND.")
        print("      V(tX) -> -inf unless cubic/mass terms "
              "rescue it -> check explicitly.")
        # find the direction and test the full ray
        # (re-run minimize storing best dir)
        _, dirs, best = minimize(
            batch, iters, lr=0.03, E=E, d=d, lams=lams,
            seed=7777,
        )
        cstar = torch.tensor(dirs[0], dtype=torch.float64)
        I2, I3a, I3b, Q = full_potential_ray(
            cstar.unsqueeze(0), E, d,
            (M2, m1, m2, lams),
        )
        cubic_term = (m1 * I3a + m2 * I3b)
        print(f"      along min direction: I2={I2.item():.4e} "
              f"I3={I3a.item():.4e}/{I3b.item():.4e} "
              f"Q={Q.item():.4e}")
        for t in [1, 10, 100]:
            Vt = (M2 * t**2 * I2
                  + t**3 * cubic_term
                  + t**4 * Q)
            print(f"        V(t={t}) = {Vt.item():.6e}")
    else:
        print(f"      min Q = {gmin:.6e} >= 0 "
              f"(survey min {survey_min:.6e})")
        print("      Quartic form appears positive on S^649.")
        print("      => V bounded below (numerical evidence).")

    print("\n[5/5] Saving results...")
    np.save("boundedness_minima.npy", all_minima)
    print("      saved boundedness_minima.npy")
    print("\nDONE")


if __name__ == "__main__":
    main()
