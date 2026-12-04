#!/usr/bin/env python3
"""
V4 STAGE 18.3c — ROBUST ORBIT CENSUS (multi-start shooting)

The orbit-distance landscape has deep local minima: single-start
and warm-started LBFGS both give false DISTINCT verdicts, while
8+ random restarts find the true zero. This script therefore uses
many independent random starts per pair.

Strategy per energy cluster:
  - candidates sorted by gradient norm
  - greedy orbit reps; each candidate tested against every rep
  - a match requires min distance over N_STARTS < SAME_TOL
  - ambiguous band triggers one extra round of restarts

Usage:
    python v4_e6_650_orbit_census2.py --clusters 0
    python v4_e6_650_orbit_census2.py --clusters 3,4

Outputs stage183c_cluster{N}.json per cluster; merge with
--merge to produce stage183c_orbit_census.json/.npz.
"""

import argparse
import json
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_stabilizer_classify as sc


NPZ17 = "stage17_vacuum_search.npz"
SAME_TOL = 1e-4
AMBIG_LO = 1e-4
AMBIG_HI = 5e-2
MAX_ITER = 300


def shoot_heavy(X_np, Y_np, gens_t, device,
                n_starts=16, seed=0):
    """Min orbit distance with many random restarts.
    Returns (best_dist, best_c_norm)."""
    X_t = torch.tensor(X_np, dtype=torch.complex128,
                       device=device)
    Y_t = torch.tensor(Y_np, dtype=torch.complex128,
                       device=device)
    best = np.inf
    rng = np.random.default_rng(seed)
    for s in range(n_starts):
        if s == 0:
            c_init = np.zeros(78)
        else:
            sigma = [0.7, 1.5, 3.0][s % 3]
            c_init = sigma * rng.normal(size=78)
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
            if np.isfinite(d):
                best = min(best, d)
            if best < 1e-6:
                break
        except Exception:
            continue
    return best


def run_cluster(cid, coords, energies, cids, grads, E_np,
                gens_np, device):
    idxs = np.where(cids == cid)[0]
    idxs = sorted(idxs, key=lambda i: grads[i])
    Xs = {i: np.einsum("a,aij->ij", coords[i], E_np)
          for i in idxs}
    gens_t = torch.tensor(gens_np, dtype=torch.complex128,
                          device=device)

    reps = []           # candidate indices that are orbit reps
    assignment = {}     # cand -> rep cand index
    comparisons = []

    for pos, i in enumerate(idxs):
        matched = None
        best_d = np.inf
        for r in reps:
            d = shoot_heavy(Xs[r], Xs[i], gens_t, device,
                            n_starts=16, seed=1000 + i * 31 + r)
            comparisons.append({"cand": int(i), "rep": int(r),
                                "dist": d})
            best_d = min(best_d, d)
            if d < SAME_TOL:
                matched = r
                break
            if AMBIG_LO <= d <= AMBIG_HI:
                # one extra round with different seed
                d2 = shoot_heavy(Xs[r], Xs[i], gens_t, device,
                                 n_starts=16, seed=555 + i + r)
                comparisons.append({"cand": int(i), "rep": int(r),
                                    "dist": d2, "retry": True})
                best_d = min(best_d, d2)
                if d2 < SAME_TOL:
                    matched = r
                    break
        if matched is None:
            reps.append(i)
            assignment[i] = i
            print(f"  cluster {cid}: NEW orbit rep cand {i} "
                  f"(best_dist={best_d:.3e})", flush=True)
        else:
            assignment[i] = matched
            print(f"  cluster {cid}: cand {i} -> orbit of "
                  f"cand {matched} (dist={best_d:.2e})",
                  flush=True)

    out = {
        "cluster": cid,
        "members": [int(i) for i in idxs],
        "reps": [int(r) for r in reps],
        "assignment": {str(k): int(v) for k, v in
                       assignment.items()},
        "comparisons": comparisons,
        "n_orbits": len(reps),
    }
    fn = f"stage183c_cluster{cid}.json"
    with open(fn, "w") as f:
        json.dump(out, f, indent=2)
    print(f"cluster {cid}: {len(idxs)} candidates -> "
          f"{len(reps)} orbits  (saved {fn})")
    return out


def merge():
    import glob
    files = sorted(glob.glob("stage183c_cluster*.json"))
    all_comparisons = []
    assignments = {}
    orbit_list = []
    for fn in files:
        d = json.load(open(fn))
        cid = d["cluster"]
        # remap rep cand -> global orbit id
        rep_map = {}
        for r in d["reps"]:
            rep_map[r] = len(orbit_list)
            orbit_list.append({"cluster": cid, "rep_cand": r,
                               "members": []})
        for m in d["members"]:
            rep_cand = d["assignment"][str(m)]
            oid = rep_map[rep_cand]
            assignments[m] = oid
            orbit_list[oid]["members"].append(m)
        all_comparisons += d["comparisons"]

    np.savez_compressed(
        "stage183c_orbit_census.npz",
        assignments=np.array(
            [assignments[i] for i in sorted(assignments)]),
        member_ids=np.array(sorted(assignments)),
        orbit_rep_cands=np.array(
            [o["rep_cand"] for o in orbit_list]),
        orbit_clusters=np.array(
            [o["cluster"] for o in orbit_list]),
    )
    summary = {
        "n_orbits": len(orbit_list),
        "per_cluster": {},
        "orbits": orbit_list,
        "comparisons": all_comparisons,
    }
    for o in orbit_list:
        summary["per_cluster"][str(o["cluster"])] = \
            summary["per_cluster"].get(str(o["cluster"]), 0) + 1
    with open("stage183c_orbit_census.json", "w") as f:
        json.dump(summary, f, indent=2)
    print(f"merged: {len(orbit_list)} orbits -> "
          f"stage183c_orbit_census.json/.npz")
    for c, k in sorted(summary["per_cluster"].items()):
        print(f"  cluster {c}: {k} orbit(s)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clusters", type=str, default="")
    ap.add_argument("--merge", action="store_true")
    args = ap.parse_args()

    if args.merge:
        merge()
        return

    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")

    cids = [int(x) for x in args.clusters.split(",") if x.strip()]
    if not cids:
        cids = list(range(9))

    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()

    d17 = np.load(NPZ17)
    coords, energies = d17["coordinates"], d17["energies"]
    allc, grads = d17["cluster_ids"], d17["gradient_norms"]

    for cid in cids:
        print(f"\n=== cluster {cid} ===", flush=True)
        run_cluster(cid, coords, energies, allc, grads,
                    E_np, gens_np, device)


if __name__ == "__main__":
    main()
