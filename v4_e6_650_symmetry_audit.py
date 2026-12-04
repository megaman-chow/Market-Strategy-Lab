#!/usr/bin/env python3
"""
V4 STAGE 18.1 — SYMMETRY / HESSIAN CONSISTENCY AUDIT

Resolves the orbit-dimension vs Hessian-nullity discrepancy
for the nine Stage-17 candidates.

For each representative phi_*:

  1. Polish to tighter stationarity (LBFGS restart).
  2. Orbit tangent matrix J (650 x 78):
         J_{aA} = 2 Tr(E_a * i[T_A, X_*])
     rank(J) = orbit dimension  (SVD, gap-based)
  3. Hessian H (650 x 650) via autograd -> eigenvalues.
  4. Consistency tests:
       - || H J_normalized ||_F          (orbit dirs are zero modes)
       - principal angles: orbit space vs Hessian near-null space
       - Hessian nullity at several tolerances

Sanity anchor: cluster 0 must give orbit=54, nullity=54, HJ~0.

Run:
    python v4_e6_650_symmetry_audit.py
"""

import os
import json
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc


DIM = 650
NPZ = "stage17_vacuum_search.npz"
GEN_FILE = "e6_generators_78.npy"
OUT_NPZ = "stage181_orbit_audit.npz"
OUT_JSON = "stage181_orbit_audit.json"


def orbit_matrix(phi, E_np, gens_np):
    """J[a,A] = 2Tr(E_a * i[T_A, X]).  Returns (650,78)."""
    X = np.einsum("a,aij->ij", phi, E_np)
    J = np.zeros((DIM, 78))
    for A, T in enumerate(gens_np):
        comm = 1j * (T @ X - X @ T)
        J[:, A] = np.einsum(
            "aij,ji->a", E_np, comm).real * 2.0
    return J


def svd_rank_gap(sv):
    """Pick rank at the largest relative gap in the spectrum."""
    ratios = sv[:-1] / np.maximum(sv[1:], 1e-300)
    k = int(np.argmax(ratios)) + 1     # rank = k
    return k, ratios[k - 1], sv


def polish(phi0, potential, device, rounds=3):
    """Repeated LBFGS restarts to tighten stationarity."""
    phi = phi0.copy()
    for r in range(rounds):
        res = vs.minimize_from_start(phi, potential, device,
                                     max_iter=1500)
        if not res["finite"]:
            break
        phi = res["coordinates"]
        if res["gradient_norm"] < 1e-9:
            break
    return phi, res


def hessian_of(potential, phi, device):
    c = torch.tensor(phi, dtype=torch.float64,
                     device=device, requires_grad=True)
    H = torch.autograd.functional.hessian(
        lambda x: potential(x), c.detach())
    H = 0.5 * (H + H.T)
    return H.detach().cpu().numpy()


def principal_angles(U1, U2):
    """Principal angles between column spaces of U1, U2."""
    M = U1.T @ U2
    s = np.linalg.svd(M, compute_uv=False)
    return np.arccos(np.clip(s, -1, 1))


def audit_one(cid, idx, phi, E_np, gens_np, potential, device):
    # polish
    phi_p, res = polish(phi, potential, device)
    gnorm = res["gradient_norm"] if res["finite"] else np.inf
    energy = res["energy"] if res["finite"] else np.nan

    # orbit matrix + SVD
    J = orbit_matrix(phi_p, E_np, gens_np)
    Uj, svJ, VtJ = np.linalg.svd(J, full_matrices=False)
    rankJ, gapJ, svJ_full = svd_rank_gap(svJ)
    orbit_dim = rankJ
    stab_dim = 78 - rankJ

    # normalized orbit directions
    Jn = J / np.linalg.norm(J, axis=0, keepdims=True)

    # Hessian
    H = hessian_of(potential, phi_p, device)
    ev, V = np.linalg.eigh(H)

    # ||H J|| per column (unnormalized J cols ~ orbit tangent)
    HJ = H @ Jn
    hj_norms = np.linalg.norm(HJ, axis=0)
    hj_max = float(hj_norms.max())
    hj_med = float(np.median(hj_norms))

    # Hessian nullity at several tolerances
    null_counts = {
        "1e-8": int((np.abs(ev) < 1e-8).sum()),
        "1e-6": int((np.abs(ev) < 1e-6).sum()),
        "1e-4": int((np.abs(ev) < 1e-4).sum()),
        "1e-2": int((np.abs(ev) < 1e-2).sum()),
    }

    # orbit subspace vs Hessian near-null subspace
    # near-null = eigenvectors with |ev| < 1e-4 (generous)
    null_mask = np.abs(ev) < 1e-4
    Nnull = V[:, null_mask]
    if Nnull.shape[1] > 0 and orbit_dim > 0:
        Uorb = Uj[:, :orbit_dim]
        ang = principal_angles(Uorb, Nnull)
        # fraction of orbit dims inside nullspace:
        # cos^2 summed = ||Uorb^T Nnull||_F^2 / orbit_dim
        overlap = float(np.sum(
            np.linalg.svd(Uorb.T @ Nnull,
                          compute_uv=False) ** 2
        ) / orbit_dim)
    else:
        ang = np.array([])
        overlap = 0.0

    # smallest Hessian eigenvalues for inspection
    ev_tail = ev[:8].tolist()

    return {
        "cluster": cid, "index": int(idx),
        "energy": float(energy), "grad": float(gnorm),
        "orbit_dim": orbit_dim, "stab_dim": stab_dim,
        "svJ_tail": svJ_full[-6:].tolist(),
        "gapJ": float(gapJ),
        "HJ_max": hj_max, "HJ_median": hj_med,
        "null_counts": null_counts,
        "orbit_in_null_frac": overlap,
        "eig_min": float(ev[0]), "eig_max": float(ev[-1]),
        "neg": int((ev < -1e-6).sum()),
        "ev_tail": ev_tail,
        "phi": phi_p,
    }


def main():
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")

    print("=" * 78)
    print("V4 STAGE 18.1 — SYMMETRY/HESSIAN CONSISTENCY AUDIT")
    print("=" * 78)

    E_np, d_np = vs.load_artifacts()
    E, d, potential = vs.make_potential(E_np, d_np, device)
    gens_np = vc.load_generators()

    data = np.load(NPZ)
    coords = data["coordinates"]
    energies = data["energies"]
    grads = data["gradient_norms"]
    cids = data["cluster_ids"]

    reps = []
    for cid in sorted(set(cids.tolist())):
        idxs = np.where(cids == cid)[0]
        best = idxs[np.argmin(grads[idxs])]
        reps.append((int(cid), int(best)))

    # cluster 0: use exact benchmark coordinates instead
    bench_phi = data["benchmark_coordinates"]

    results = []
    for cid, idx in reps:
        phi = bench_phi if cid == 0 else coords[idx]
        print(f"\n--- cluster {cid} (candidate {idx}) ---")
        r = audit_one(cid, idx, phi, E_np, gens_np,
                      potential, device)
        results.append(r)
        print(f"  polished |grad| = {r['grad']:.3e}  "
              f"V = {r['energy']:.10f}")
        print(f"  orbit dim = {r['orbit_dim']}  "
              f"stab = {r['stab_dim']}  "
              f"(svJ tail: {np.array2string(np.array(r['svJ_tail']), precision=2)})")
        print(f"  ||HJ|| max/med = {r['HJ_max']:.3e} / "
              f"{r['HJ_median']:.3e}")
        print(f"  Hessian nullity: {r['null_counts']}")
        print(f"  orbit-in-null fraction = "
              f"{r['orbit_in_null_frac']:.4f}")
        print(f"  eig min = {r['eig_min']:.3e}  "
              f"neg = {r['neg']}")

    # ---------------- summary table -------------------------
    print("\n" + "=" * 78)
    print(f"{'cl':>3} {'V':>13} {'|grad|':>9} {'orb':>4} "
          f"{'stab':>5} {'null@1e-4':>9} {'HJmax':>10} "
          f"{'inNull':>7} {'neg':>4}")
    for r in results:
        print(f"{r['cluster']:>3} {r['energy']:>13.6f} "
              f"{r['grad']:>9.1e} {r['orbit_dim']:>4} "
              f"{r['stab_dim']:>5} {r['null_counts']['1e-4']:>9} "
              f"{r['HJ_max']:>10.2e} "
              f"{r['orbit_in_null_frac']:>7.3f} {r['neg']:>4}")

    # save
    np.savez_compressed(
        OUT_NPZ,
        **{f"phi_cluster{r['cluster']}": r["phi"]
           for r in results},
    )
    report = [{k: v for k, v in r.items() if k != "phi"}
              for r in results]
    with open(OUT_JSON, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nsaved {OUT_NPZ}, {OUT_JSON}")
    print("DONE")


if __name__ == "__main__":
    main()
