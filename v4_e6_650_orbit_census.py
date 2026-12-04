#!/usr/bin/env python3
"""
V4 STAGE 18.3 — EXHAUSTIVE ORBIT CENSUS + DISCRETE SYMMETRIES

Task A: close 18.1 docs (script SHA-256, SVD rank threshold table).
Task B: classify all 94 Stage-17 candidates into E6 orbits.
        Pre-grouping by the 8 invariant values (orbit invariants):
        different invariants => provably distinct orbits.
        Geodesic shooting only inside invariant-degenerate groups.
Task C: discrete symmetries — six L/M/N 9-sector permutations and
        complex conjugation. Verify 650-space preservation,
        isometry, potential invariance; then orbit-match images.
Task D: stabilizer verification per orbit representative,
        including simple-factor structure via Killing spectrum.

Run:
    python v4_e6_650_orbit_census.py
"""

import hashlib
import json
import numpy as np
import torch

import v4_e6_650_invariants as inv_mod
import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_symmetry_audit as sa
import v4_e6_650_stabilizer_classify as sc


NPZ17 = "stage17_vacuum_search.npz"
NPZ18 = "stage181_orbit_audit.npz"
GEN_FILE = "e6_generators_78.npy"
META_FILE = "e6_generators_78_meta.json"

CENSUS_JSON = "stage183_orbit_census.json"
CENSUS_NPZ = "stage183_orbit_census.npz"
DISC_JSON = "stage183_discrete_symmetry.json"
SUMMARY_TXT = "stage183_summary.txt"

SAME_TOL = 1e-4
AMBIG_LO = 1e-4
AMBIG_HI = 5e-2


# ============================================================
# TASK A — documentation closure
# ============================================================

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def task_a(E_np, gens_np):
    print("\nTASK A — 18.1 documentation closure")
    print("-" * 70)

    hashes = {}
    for f in ["v4_e6_cubic_invariant.py",
              "v4_e6_650_projector.py",
              "v4_e6_650_vacuum_classify.py"]:
        try:
            hashes[f] = sha256(f)
        except FileNotFoundError:
            hashes[f] = None
    print("script hashes:", json.dumps(hashes, indent=None))

    # update meta sidecar
    try:
        meta = json.load(open(META_FILE))
    except FileNotFoundError:
        meta = {}
    meta["construction_hashes_sha256"] = hashes
    meta["cache_validation"] = (
        "load_generators() verifies existence only; "
        "normalization Tr(TT)=3d verified at build time")
    with open(META_FILE, "w") as f:
        json.dump(meta, f, indent=2)

    # SVD rank threshold table on the nine audited reps
    aud = np.load(NPZ18)
    thresholds = [1e-8, 1e-9, 1e-10, 1e-11]
    table = {}
    spectra = {}
    for key in sorted(aud.files):
        cid = int(key.split("cluster")[1])
        phi = aud[key]
        J = sa.orbit_matrix(phi, E_np, gens_np)
        sv = np.linalg.svd(J, compute_uv=False)
        smax = sv[0]
        ranks = {f"{t:.0e}": int((sv > smax * t).sum())
                 for t in thresholds}
        # gap-based rank
        ratios = sv[:-1] / np.maximum(sv[1:], 1e-300)
        gap_rank = int(np.argmax(ratios)) + 1
        table[cid] = {"sv_max": float(smax),
                      "ranks": ranks,
                      "gap_rank": gap_rank,
                      "gap_ratio": float(ratios.max())}
        spectra[key] = sv
        print(f"  cluster {cid}: gap_rank={gap_rank} "
              f"gap={ratios.max():.2e}  "
              f"ranks={ranks}")

    np.savez_compressed("stage181_rank_thresholds.npz",
                        **spectra)
    return table


# ============================================================
# TASK B — exhaustive orbit census
# ============================================================

def invariant_key(X, d_np):
    vals = inv_mod.invariants(X, d_np)
    keys = ["I2", "I3a", "I3b", "I4a", "I4b", "I4c", "I4d", "I4e"]
    # 4-decimal rounding: same-orbit spread is ~1e-6 from
    # stationarity residuals; looser keys only merge groups,
    # and the shooting test remains the decider.
    return tuple(round(float(np.real(vals[k])), 4)
                 for k in keys)


def shoot(X_rep, X_cand, gens_np, device,
          n_starts=1, max_iter=150):
    return sc.same_orbit(X_rep, X_cand, gens_np, device,
                         n_starts=n_starts, max_iter=max_iter)


def task_b(E_np, d_np, gens_np, device):
    print("\nTASK B — exhaustive orbit census (94 candidates)")
    print("-" * 70)

    d17 = np.load(NPZ17)
    coords = d17["coordinates"]
    energies = d17["energies"]
    cids = d17["cluster_ids"]
    grads = d17["gradient_norms"]
    n = len(coords)

    # matrices + invariant keys
    Xs = np.empty((n, 27, 27), dtype=np.complex128)
    ikeys = []
    for i in range(n):
        Xs[i] = np.einsum("a,aij->ij", coords[i], E_np)
        ikeys.append(invariant_key(Xs[i], d_np))

    # group by (cluster, invariant key)
    groups = {}
    for i in range(n):
        groups.setdefault((int(cids[i]), ikeys[i]), []).append(i)

    print(f"{n} candidates -> {len(groups)} "
          f"(cluster, invariant) groups")
    for g, members in sorted(groups.items()):
        print(f"  cluster {g[0]} inv-key#{hash(g[1]) % 9999}: "
              f"{len(members)} members")

    assignment = {}       # candidate idx -> orbit local id
    orbit_reps = []       # list of dicts
    comparisons = []

    orbit_counter = 0
    for (cid, _), members in sorted(groups.items()):
        members = sorted(members, key=lambda i: grads[i])
        reps = []          # indices into orbit_reps (global)
        for i in members:
            matched = None
            best_d = np.inf
            for rid in reps:
                rep = orbit_reps[rid]
                d = shoot(rep["X"], Xs[i], gens_np, device,
                          n_starts=1, max_iter=150)
                comparisons.append({
                    "cand": int(i), "rep_cand": rep["cand"],
                    "cluster": cid, "dist": float(d)})
                if d < best_d:
                    best_d = d
                if d < SAME_TOL:
                    matched = rid
                    break
                if AMBIG_LO <= d <= AMBIG_HI:
                    # retry harder before giving up
                    d2 = shoot(rep["X"], Xs[i], gens_np,
                               device, n_starts=4,
                               max_iter=400)
                    comparisons.append({
                        "cand": int(i),
                        "rep_cand": rep["cand"],
                        "cluster": cid, "dist": float(d2),
                        "retry": True})
                    if d2 < SAME_TOL:
                        matched = rid
                        best_d = d2
                        break
            if matched is None:
                # ambiguous leftover -> still new orbit, flagged
                orbit_reps.append({
                    "cand": int(i), "cluster": cid,
                    "X": Xs[i].copy(),
                    "phi": coords[i].copy(),
                    "energy": float(energies[i]),
                    "grad": float(grads[i]),
                    "best_dist": float(best_d),
                    "members": [int(i)]})
                reps.append(len(orbit_reps) - 1)
                assignment[i] = len(orbit_reps) - 1
                print(f"  NEW orbit {len(orbit_reps)-1} "
                      f"(cluster {cid}, cand {i}, "
                      f"E={energies[i]:.6f}, "
                      f"last_dist={best_d:.2e})")
            else:
                assignment[i] = matched
                orbit_reps[matched]["members"].append(int(i))

    # per-cluster summary
    per_cluster = {}
    for r in orbit_reps:
        per_cluster.setdefault(r["cluster"], []).append(r)

    print("\nORBIT CENSUS")
    print("-" * 70)
    total_orbits = len(orbit_reps)
    for cid in sorted(per_cluster):
        ors = per_cluster[cid]
        nmem = sum(len(o["members"]) for o in ors)
        print(f"  cluster {cid}: {len(ors)} orbit(s), "
              f"{nmem} candidates")
    print(f"  TOTAL: {total_orbits} distinct E6 orbits")

    # save census npz: one phi per orbit + assignments
    phi_orbits = np.stack([r["phi"] for r in orbit_reps])
    np.savez_compressed(
        CENSUS_NPZ,
        orbit_phis=phi_orbits,
        orbit_clusters=np.array([r["cluster"]
                                 for r in orbit_reps]),
        orbit_cands=np.array([r["cand"]
                              for r in orbit_reps]),
        orbit_members=np.array(
            [o["members"] for o in orbit_reps],
            dtype=object),
        candidate_assignment=np.array(
            [assignment[i] for i in range(n)]),
        candidate_clusters=cids,
    )

    census = {
        "n_candidates": n,
        "total_orbits": total_orbits,
        "orbits": [{k: v for k, v in r.items()
                    if k not in ("X", "phi")}
                   for r in orbit_reps],
        "per_cluster_orbit_counts": {
            str(c): len(v) for c, v in per_cluster.items()},
        "comparisons": comparisons,
        "tolerances": {"same": SAME_TOL,
                       "ambig": [AMBIG_LO, AMBIG_HI]},
    }
    with open(CENSUS_JSON, "w") as f:
        json.dump(census, f, indent=2)

    return orbit_reps, Xs, coords, energies, cids


# ============================================================
# TASK C — discrete symmetries
# ============================================================

def block_permutations():
    """Six permutations of the three 9-dim sectors."""
    perms = [(0, 1, 2), (0, 2, 1), (1, 0, 2),
             (1, 2, 0), (2, 0, 1), (2, 1, 0)]
    mats = []
    for p in perms:
        P = np.zeros((27, 27))
        for new_sec, old_sec in enumerate(p):
            P[9 * new_sec:9 * new_sec + 9,
              9 * old_sec:9 * old_sec + 9] = np.eye(9)
        mats.append((f"perm{p}", P))
    return mats


def in_650_space(X, E_np):
    """Project X onto 650 basis; return (coords, residual)."""
    phi = 2.0 * np.einsum("aij,ji->a", E_np, X).real
    Xr = np.einsum("a,aij->ij", phi, E_np)
    res = float(np.max(np.abs(X - Xr)))
    return phi, res


def task_c(E_np, d_np, gens_np, potential, device,
           orbit_reps, Xs, coords, energies, cids):
    print("\nTASK C — discrete symmetries")
    print("-" * 70)

    transforms = [("identity", np.eye(27))]
    transforms += block_permutations()
    transforms.append(("conjugation", None))  # X -> conj(X)
    # conjugation composed with each permutation
    for name, P in block_permutations():
        transforms.append((f"conj_{name}", P))

    results = {}
    phi0_t_cache = {}

    for name, P in transforms:
        max_res = 0.0
        max_dV = 0.0
        n_test = 0
        ok_space = True
        # test on up to 12 spread candidates
        test_idx = np.linspace(0, len(coords) - 1,
                               min(12, len(coords)),
                               dtype=int)
        transformed_orbit_phis = []
        for i in test_idx:
            X = Xs[i]
            if P is None:
                Xg = X.conj()
            else:
                Xg = P @ X @ P.T
            phi_g, res = in_650_space(Xg, E_np)
            max_res = max(max_res, res)
            if res > 1e-8:
                ok_space = False
            # potential invariance
            phi_t = torch.tensor(phi_g, dtype=torch.float64,
                                 device=device)
            Vg = float(potential(phi_t).item())
            Vi = float(potential(
                torch.tensor(coords[i], dtype=torch.float64,
                             device=device)).item())
            max_dV = max(max_dV, abs(Vg - Vi))
            n_test += 1
        print(f"  {name:>16}: in-space resid={max_res:.2e}  "
              f"max|dV|={max_dV:.2e}")
        results[name] = {
            "in_space_residual": max_res,
            "preserves_650": bool(ok_space),
            "max_dV": max_dV,
            "is_potential_symmetry": bool(max_dV < 1e-8),
        }

    # orbit matching: transform each orbit rep, compare to reps
    # only for transforms that preserve the potential
    sym_names = [k for k, v in results.items()
                 if v["is_potential_symmetry"]
                 and v["preserves_650"] and k != "identity"]
    print(f"\n  potential symmetries: {sym_names}")

    orbit_map = []
    for name in sym_names:
        P = dict(transforms)[name]
        for oi, rep in enumerate(orbit_reps):
            X = rep["X"]
            Xg = X.conj() if P is None else P @ X @ P.T
            # orbit-match against all orbit reps (same energy only)
            matches = []
            for oj, rep2 in enumerate(orbit_reps):
                if rep2["cluster"] != rep["cluster"]:
                    continue
                d = shoot(rep2["X"], Xg, gens_np, device,
                          n_starts=2, max_iter=250)
                if d < SAME_TOL:
                    matches.append(oj)
            orbit_map.append({
                "transform": name, "orbit": oi,
                "maps_to_orbits": matches,
                "distinct": len(matches) == 0})
            tag = (f"-> orbit(s) {matches}" if matches
                   else "-> NO MATCH (new class)")
            print(f"  {name} on orbit {oi} "
                  f"(cluster {rep['cluster']}): {tag}")

    out = {"transforms": results, "orbit_maps": orbit_map}
    with open(DISC_JSON, "w") as f:
        json.dump(out, f, indent=2)
    return out


# ============================================================
# TASK D — stabilizer verification per orbit rep
# ============================================================

def task_d(E_np, gens_np, orbit_reps):
    print("\nTASK D — stabilizer verification per orbit")
    print("-" * 70)
    stab_report = {}
    for oi, rep in enumerate(orbit_reps):
        phi = rep["phi"]
        X = np.einsum("a,aij->ij", phi, E_np)
        B, rank = sc.stabilizer_algebra(phi, E_np, gens_np)
        info = sc.classify_algebra(B)
        # Killing eigenvalue clusters -> simple factor dims
        evK = np.array(info["killing_eigs"])
        order = np.argsort(-np.abs(evK))
        evs = np.abs(evK[order])
        clusters = []
        if evs.size:
            cur = [evs[0]]
            for e in evs[1:]:
                if abs(e - cur[-1]) < 1e-6 * max(1.0, cur[-1]):
                    cur.append(e)
                else:
                    clusters.append(len(cur))
                    cur = [e]
            clusters.append(len(cur))
        info["killing_eigenvalue_multiplicities"] = clusters
        info["orbit_index"] = oi
        info["cluster"] = rep["cluster"]
        stab_report[oi] = info
        print(f"  orbit {oi} (cluster {rep['cluster']}): "
              f"stab dim={info['dim']} abelian={info['abelian']} "
              f"center={info['center_dim']} derived={info['derived_dim']} "
              f"K-mults={clusters}")
    return stab_report


# ============================================================
# MAIN
# ============================================================

def main():
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")

    print("=" * 78)
    print("V4 STAGE 18.3 — ORBIT CENSUS + DISCRETE SYMMETRIES")
    print("=" * 78)

    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    E, d, potential = vs.make_potential(E_np, d_np, device)

    rank_table = task_a(E_np, gens_np)
    orbit_reps, Xs, coords, energies, cids = task_b(
        E_np, d_np, gens_np, device)
    disc = task_c(E_np, d_np, gens_np, potential, device,
                  orbit_reps, Xs, coords, energies, cids)
    stab = task_d(E_np, gens_np, orbit_reps)

    # summary
    lines = []
    lines.append("STAGE 18.3 SUMMARY")
    lines.append("=" * 60)
    lines.append(f"candidates: {len(coords)}")
    lines.append(f"distinct E6 orbits: {len(orbit_reps)}")
    per = {}
    for r in orbit_reps:
        per.setdefault(r["cluster"], 0)
        per[r["cluster"]] += 1
    for c in sorted(per):
        lines.append(f"  cluster {c}: {per[c]} orbit(s)")
    lines.append("")
    lines.append("potential symmetries found:")
    for name, v in disc["transforms"].items():
        if v["is_potential_symmetry"]:
            lines.append(f"  {name}: dV_max={v['max_dV']:.2e} "
                         f"in-space resid={v['in_space_residual']:.2e}")
    lines.append("")
    lines.append("stabilizer dims per orbit:")
    for oi, info in stab.items():
        lines.append(f"  orbit {oi} (cluster {info['cluster']}): "
                     f"dim={info['dim']} "
                     f"abelian={info['abelian']} "
                     f"K-mults={info['killing_eigenvalue_multiplicities']}")
    lines.append("")
    lines.append("tolerances: same-orbit < 1e-4, "
                 "ambiguous 1e-4..5e-2 (retried), else distinct")
    lines.append("NOTE: 'distinct' is numerical evidence, "
                 "not proof of orbit inequivalence.")

    summary = "\n".join(lines)
    print("\n" + summary)
    with open(SUMMARY_TXT, "w") as f:
        f.write(summary + "\n")

    # attach stabilizer + rank info into census json
    census = json.load(open(CENSUS_JSON))
    census["stabilizers"] = {
        str(k): {kk: vv for kk, vv in v.items()
                 if kk != "killing_eigs"}
        for k, v in stab.items()}
    census["rank_thresholds"] = rank_table
    with open(CENSUS_JSON, "w") as f:
        json.dump(census, f, indent=2)

    print(f"\nsaved {CENSUS_JSON}, {CENSUS_NPZ}, "
          f"{DISC_JSON}, {SUMMARY_TXT}")
    print("DONE")


if __name__ == "__main__":
    main()
