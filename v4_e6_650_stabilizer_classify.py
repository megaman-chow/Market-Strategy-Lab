#!/usr/bin/env python3
"""
V4 STAGE 18.2 — STABILIZER SUBGROUP ID + ORBIT EQUIVALENCE

Part A: For each cluster representative, extract the stabilizer
subalgebra (null space of the orbit-tangent matrix J), compute its
structure constants, center, derived algebra and Killing form, and
report a candidate identification.

Part B: For multi-member clusters, test whether pairs of Stage-17
candidates lie on the same E6 orbit by minimizing
    D(c) = || exp(i sum c_A T_A) . X - Y ||_F^2
over c in R^78 (L-BFGS with torch autograd through matrix_exp).

Run:
    python v4_e6_650_stabilizer_classify.py
"""

import json
import numpy as np
import torch
from scipy.linalg import expm

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_symmetry_audit as sa


NPZ17 = "stage17_vacuum_search.npz"
NPZ18 = "stage181_orbit_audit.npz"
OUT_JSON = "stage182_stabilizer_orbit.json"

TOL_SV = 1e-6


# ============================================================
# PART A — stabilizer algebra
# ============================================================

def stabilizer_algebra(phi, E_np, gens_np):
    """Return (k, B) where B[k,27,27] are anti-Hermitian
    stabilizer generators i*sum c_A T_A."""
    J = sa.orbit_matrix(phi, E_np, gens_np)
    U, sv, Vt = np.linalg.svd(J, full_matrices=False)
    # rank by gap
    ratios = sv[:-1] / np.maximum(sv[1:], 1e-300)
    rank = int(np.argmax(ratios)) + 1
    C = Vt[rank:].conj().T          # (78, k) stabilizer coeffs
    # B_k = i * sum_A C[A,k] T_A
    B = 1j * np.einsum("ak,aij->kij", C, gens_np)
    return B, rank


def classify_algebra(B):
    k = B.shape[0]
    # structure constants: [B_i,B_j] = sum_m f[i,j,m] B_m
    # f[i,j,m] = (1/3) Tr(B_m^dag [B_i,B_j])
    f = np.zeros((k, k, k))
    comms = np.zeros((k, k, 27, 27), dtype=np.complex128)
    for i in range(k):
        for j in range(i + 1, k):
            comms[i, j] = B[i] @ B[j] - B[j] @ B[i]
            comms[j, i] = -comms[i, j]
    for i in range(k):
        for j in range(k):
            for m in range(k):
                f[i, j, m] = np.trace(
                    B[m].conj().T @ comms[i, j]).real / 3.0
    maxf = float(np.max(np.abs(f)))

    # center: vectors v with [sum v_i B_i, B_j] = 0 for all j
    # M[(j,m), i] = f[i,j,m]  -> null space gives center
    M = f.transpose(1, 2, 0).reshape(k * k, k)  # wait dims
    # build properly: for each (j,m): coeff_i = f[i,j,m]
    M = np.zeros((k * k, k))
    for j in range(k):
        for m in range(k):
            M[j * k + m, :] = f[:, j, m]
    _, svM, _ = np.linalg.svd(M)
    rankM = int((svM > max(svM[0] * 1e-8, 1e-10)).sum()) \
        if svM.size else 0
    center_dim = k - rankM

    # derived algebra dimension: rank of all commutators
    comm_vecs = comms.reshape(k * k, -1)
    _, svC, _ = np.linalg.svd(comm_vecs)
    rankC = int((svC > max(svC[0] * 1e-8, 1e-10)).sum()) \
        if svC.size else 0
    derived_dim = rankC

    # Killing form K_ij = sum_{k,m} f[i,k,m] f[j,k,m]
    K = np.einsum("ikm,jkm->ij", f, f)
    evK = np.linalg.eigvalsh(K)
    tolK = max(evK.max() * 1e-8, 1e-10) if evK.size else 0
    kill_pos = int((evK > tolK).sum())
    kill_neg = int((evK < -tolK).sum())
    kill_zero = k - kill_pos - kill_neg

    return {
        "dim": k,
        "abelian": bool(maxf < 1e-8),
        "max_structure_constant": maxf,
        "center_dim": center_dim,
        "derived_dim": derived_dim,
        "killing_pos": kill_pos,
        "killing_neg": kill_neg,
        "killing_zero": kill_zero,
        "killing_eigs": evK.tolist(),
    }


def guess_label(info):
    k = info["dim"]
    if info["abelian"]:
        return f"u(1)^{k}"
    c, d, r = (info["center_dim"], info["derived_dim"],
               info["killing_pos"])
    return (f"semisimple_part~{r}D center~{c}D "
            f"(derived {d}D)")


# ============================================================
# PART B — orbit equivalence via geodesic shooting
# ============================================================

def orbit_distance_sq(c, X_t, Y_t, gens_t):
    """|| exp(i sum c_A T_A) X exp(-i ...) - Y ||_F^2"""
    xi = torch.einsum("a,aij->ij",
                      c.to(torch.complex128), gens_t)
    G = torch.matrix_exp(1j * xi)
    Yp = G @ X_t @ G.conj().T
    D = Yp - Y_t
    return torch.sum(D.real ** 2 + D.imag ** 2)


def same_orbit(X_np, Y_np, gens_np, device, n_starts=3,
               max_iter=300):
    """Return (min_distance, converged_flag)."""
    X_t = torch.tensor(X_np, dtype=torch.complex128,
                       device=device)
    Y_t = torch.tensor(Y_np, dtype=torch.complex128,
                       device=device)
    gens_t = torch.tensor(gens_np, dtype=torch.complex128,
                          device=device)

    best = np.inf
    for s in range(n_starts):
        if s == 0:
            c0 = torch.zeros(78, dtype=torch.float64,
                             device=device)
        else:
            g = torch.Generator(device="cpu").manual_seed(9000 + s)
            c0 = 0.3 * torch.randn(
                78, generator=g, dtype=torch.float64
            ).to(device)
        c = c0.clone().requires_grad_(True)
        opt = torch.optim.LBFGS([c], lr=0.5, max_iter=max_iter,
                                tolerance_grad=1e-12,
                                tolerance_change=1e-16,
                                history_size=30,
                                line_search_fn="strong_wolfe")

        def closure():
            opt.zero_grad(set_to_none=True)
            loss = orbit_distance_sq(c, X_t, Y_t, gens_t)
            loss.backward()
            return loss

        try:
            opt.step(closure)
            with torch.no_grad():
                d = float(torch.sqrt(orbit_distance_sq(
                    c, X_t, Y_t, gens_t)).item())
            best = min(best, d)
            if best < 1e-6:
                break
        except Exception:
            continue
    return best


def main():
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")

    print("=" * 78)
    print("V4 STAGE 18.2 — STABILIZER ID + ORBIT EQUIVALENCE")
    print("=" * 78)

    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()

    aud = np.load(NPZ18)
    d17 = np.load(NPZ17)
    coords17 = d17["coordinates"]
    cids17 = d17["cluster_ids"]
    grads17 = d17["gradient_norms"]

    # aud keys are phi_clusterN
    cluster_ids = sorted(int(k.split("cluster")[1])
                         for k in aud.files)

    report = {"stabilizers": {}, "orbits": []}

    # ---------------- Part A -------------------------------
    print("\nPART A — STABILIZER ALGEBRAS")
    print("-" * 78)
    print(f"{'cl':>3} {'dim':>4} {'abel':>5} {'ctr':>4} "
          f"{'drv':>4} {'K+':>3} {'K-':>3} {'K0':>3}  guess")
    stab_mats = {}
    for cid in cluster_ids:
        phi = aud[f"phi_cluster{cid}"]
        X = np.einsum("a,aij->ij", phi, E_np)
        B, rank = stabilizer_algebra(phi, E_np, gens_np)
        info = classify_algebra(B)
        info["guess"] = guess_label(info)
        report["stabilizers"][str(cid)] = info
        stab_mats[cid] = B
        print(f"{cid:>3} {info['dim']:>4} "
              f"{str(info['abelian']):>5} "
              f"{info['center_dim']:>4} "
              f"{info['derived_dim']:>4} "
              f"{info['killing_pos']:>3} "
              f"{info['killing_neg']:>3} "
              f"{info['killing_zero']:>3}  "
              f"{info['guess']}")

    # ---------------- Part B -------------------------------
    print("\nPART B — ORBIT EQUIVALENCE (within clusters)")
    print("-" * 78)

    rng = np.random.default_rng(182)
    for cid in cluster_ids:
        idxs = np.where(cids17 == cid)[0]
        if len(idxs) < 2:
            continue
        # pick up to 4 pairs: rep (audited) vs other members
        rep_phi = aud[f"phi_cluster{cid}"]
        X_rep = np.einsum("a,aij->ij", rep_phi, E_np)
        pairs = []
        others = np.array([i for i in idxs
                           if np.linalg.norm(
                               coords17[i] - rep_phi) > 1e-6])
        rng.shuffle(others)
        for i in others[:4]:
            Xo = np.einsum("a,aij->ij", coords17[i], E_np)
            pairs.append((int(i), Xo))

        print(f"cluster {cid}: {len(idxs)} members, "
              f"testing {len(pairs)} pairs vs representative")
        for i, Xo in pairs:
            dist = same_orbit(X_rep, Xo, gens_np, device,
                              n_starts=2, max_iter=200)
            verdict = ("SAME ORBIT" if dist < 1e-4
                       else "DISTINCT" if dist > 1e-2
                       else "AMBIGUOUS")
            print(f"  member {i}: dist={dist:.3e}  {verdict}")
            report["orbits"].append({
                "cluster": cid, "member": i,
                "distance": dist, "verdict": verdict})

    with open(OUT_JSON, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nsaved {OUT_JSON}")
    print("DONE")


if __name__ == "__main__":
    main()
