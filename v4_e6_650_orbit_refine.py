#!/usr/bin/env python3
"""
V4 STAGE 18.3b — ORBIT-EQUIVALENCE REFINEMENT

The first census used single-start LBFGS shooting, which produced
false "distinct" verdicts (the identity-transform check mapped
orbit 3 onto orbits {3,5}, impossible for true distinct orbits).

This script re-tests every pair of orbit representatives within
each energy cluster using:

  1. Stabilizer dimension as a cheap PROVABLE orbit invariant
     (different stab dim => distinct orbits, no shooting needed).
  2. Warm-started shooting: c0 = lstsq(J_X, phi_Y - phi_X)
     (linearized orbit tangent), plus random restarts.
  3. Union-find merging of matched orbits.

Outputs stage183b_orbit_classes.json / .npz.
"""

import json
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_symmetry_audit as sa
import v4_e6_650_stabilizer_classify as sc


CENSUS_NPZ = "stage183_orbit_census.npz"
OUT_JSON = "stage183b_orbit_classes.json"
OUT_NPZ = "stage183b_orbit_classes.npz"

SAME_TOL = 1e-4
N_RANDOM = 6
MAX_ITER = 300


def stab_dim(phi, E_np, gens_np):
    J = sa.orbit_matrix(phi, E_np, gens_np)
    sv = np.linalg.svd(J, compute_uv=False)
    ratios = sv[:-1] / np.maximum(sv[1:], 1e-300)
    rank = int(np.argmax(ratios)) + 1
    return 78 - rank


def warm_start_c(phi_x, phi_y, E_np, gens_np):
    """Linearized orbit displacement: J c ~ phi_y - phi_x."""
    J = sa.orbit_matrix(phi_x, E_np, gens_np)
    d = phi_y - phi_x
    c, *_ = np.linalg.lstsq(J, d, rcond=None)
    return c


def shoot2(phi_x, phi_y, E_np, gens_np, device):
    """Returns (best_dist, n_evals)."""
    X = np.einsum("a,aij->ij", phi_x, E_np)
    Y = np.einsum("a,aij->ij", phi_y, E_np)
    c0 = warm_start_c(phi_x, phi_y, E_np, gens_np)

    best = np.inf
    starts = [c0]
    rng = np.random.default_rng(777)
    for _ in range(N_RANDOM):
        starts.append(c0 + 0.5 * rng.normal(size=78))

    X_t = torch.tensor(X, dtype=torch.complex128, device=device)
    Y_t = torch.tensor(Y, dtype=torch.complex128, device=device)
    gens_t = torch.tensor(gens_np, dtype=torch.complex128,
                          device=device)

    for s, c_init in enumerate(starts):
        c = torch.tensor(c_init, dtype=torch.float64,
                         device=device, requires_grad=True)
        opt = torch.optim.LBFGS(
            [c], lr=0.5, max_iter=MAX_ITER,
            tolerance_grad=1e-12, tolerance_change=1e-16,
            history_size=30, line_search_fn="strong_wolfe")

        def closure():
            opt.zero_grad(set_to_none=True)
            loss = sc.orbit_distance_sq(c, X_t, Y_t, gens_t)
            loss.backward()
            return loss

        try:
            opt.step(closure)
            with torch.no_grad():
                d = float(torch.sqrt(sc.orbit_distance_sq(
                    c, X_t, Y_t, gens_t)).item())
            best = min(best, d)
            if best < 1e-6:
                break
        except Exception:
            continue
    return best, len(starts)


def main():
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")

    print("=" * 78)
    print("V4 STAGE 18.3b — ORBIT-EQUIVALENCE REFINEMENT")
    print("=" * 78)

    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()

    cen = np.load(CENSUS_NPZ, allow_pickle=True)
    orbit_phis = cen["orbit_phis"]
    orbit_clusters = cen["orbit_clusters"]
    orbit_cands = cen["orbit_cands"]
    n_orb = len(orbit_phis)

    # stabilizer dims (provable orbit invariant)
    sd = [stab_dim(p, E_np, gens_np) for p in orbit_phis]
    print("\norbit reps:", n_orb)
    for i in range(n_orb):
        print(f"  orbit {i}: cluster {orbit_clusters[i]} "
              f"cand {orbit_cands[i]} stab_dim={sd[i]}")

    # union-find
    parent = list(range(n_orb))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    pair_results = []
    for i in range(n_orb):
        for j in range(i + 1, n_orb):
            if orbit_clusters[i] != orbit_clusters[j]:
                continue
            if sd[i] != sd[j]:
                pair_results.append({
                    "i": i, "j": j, "cluster": int(orbit_clusters[i]),
                    "stab_i": sd[i], "stab_j": sd[j],
                    "dist": None, "verdict": "DISTINCT(stabdim)"})
                continue
            d, ne = shoot2(orbit_phis[i], orbit_phis[j],
                           E_np, gens_np, device)
            verdict = ("SAME" if d < SAME_TOL else "DISTINCT")
            pair_results.append({
                "i": i, "j": j, "cluster": int(orbit_clusters[i]),
                "stab_i": sd[i], "stab_j": sd[j],
                "dist": float(d), "evals": ne,
                "verdict": verdict})
            print(f"  pair ({i},{j}) cl{orbit_clusters[i]}: "
                  f"dist={d:.3e} -> {verdict}")
            if d < SAME_TOL:
                union(i, j)

    # classes
    classes = {}
    for i in range(n_orb):
        classes.setdefault(find(i), []).append(i)
    class_list = sorted(classes.values(),
                        key=lambda c: min(c))

    print("\nORBIT CLASSES")
    for ci, members in enumerate(class_list):
        cls = orbit_clusters[members[0]]
        print(f"  class {ci}: cluster {cls}, "
              f"orbits {members}, stab={sd[members[0]]}")

    # per-cluster counts
    per = {}
    for members in class_list:
        c = int(orbit_clusters[members[0]])
        per[c] = per.get(c, 0) + 1
    print(f"\nTOTAL orbit classes: {len(class_list)}")
    for c in sorted(per):
        print(f"  cluster {c}: {per[c]} orbit class(es)")

    out = {
        "n_orbit_reps": n_orb,
        "stab_dims": sd,
        "pairs": pair_results,
        "classes": class_list,
        "class_clusters": [int(orbit_clusters[m[0]])
                           for m in class_list],
        "tolerance": SAME_TOL,
        "note": "SAME requires shooting residual < 1e-4; "
                "DISTINCT is numerical evidence only.",
    }
    with open(OUT_JSON, "w") as f:
        json.dump(out, f, indent=2)

    np.savez_compressed(
        OUT_NPZ,
        class_reps=np.array([m[0] for m in class_list]),
        class_members=np.array(
            [np.array(m) for m in class_list], dtype=object),
        orbit_phis=orbit_phis,
        orbit_clusters=orbit_clusters,
        orbit_cands=orbit_cands,
    )
    print(f"\nsaved {OUT_JSON}, {OUT_NPZ}")
    print("DONE")


if __name__ == "__main__":
    main()
