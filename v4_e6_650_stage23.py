#!/usr/bin/env python3
"""
V4 STAGE 23 — 650D SCALAR SPECTRUM ANALYSIS

Inputs: stage23_hessians.npz (full Hessians), stage184 spectra,
stage21 stabilizer algebras + reports.

Outputs:
  stage23_scalar_spectrum.json
  stage23_scalar_spectra.npz
  stage23_stabilizer_decomposition.json
  stage23_goldstone_mass_audit.json
  stage23_cross_vacuum_comparison.json
  stage23_summary.txt
"""
import json
import os
import numpy as np

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_symmetry_audit as sa
from v4_e6_650_stage21_weights import centralizer_chain, load_vacua
from v4_e6_650_stage21 import structure_constants
import v4_e6_650_stabilizer_classify as sc

OUT = "stage23"


def rep_matrix_650(B, E_np):
    """650x650 real matrix of the stabilizer generator B acting
    on field coordinates: delta X = [B, X] (B Hermitian combo
    i*sum cT; verified against orbit_map convention below).
    M[a,b] = 2 Re Tr(E_a [B, E_b])."""
    # comm[b] = B @ E_b - E_b @ B   (650,27,27)
    comm = np.einsum("ij,bjk->bik", B, E_np) \
        - np.einsum("bik,kj->bij", E_np, B)
    M = np.einsum("aji,bij->ab", E_np, comm).real * 2.0
    return M


def joint_weights_650(Ms, tol=1e-6):
    """Ms: list of commuting real (skew) matrices on R^650.
    Returns weight-multiplicity dict via complex joint
    diagonalization (recursive splitting like stage21)."""
    n = Ms[0].shape[0]
    iMs = [1j * M for M in Ms]          # Hermitian
    # random combo for initial split
    rng = np.random.default_rng(0)
    coeffs = rng.normal(size=len(iMs))
    H = np.einsum("j,jab->ab", coeffs, np.array(iMs))
    w, V = np.linalg.eigh(H)

    weights = {}

    def rec(Q):
        d = Q.shape[1]
        if d == 1:
            v = Q[:, 0]
            wt = tuple(float(np.vdot(v, Mv @ v).real)
                       for Mv in iMs)
            key = tuple(round(x, 4) for x in wt)
            weights[key] = weights.get(key, 0) + 1
            return
        # pick matrix with max spread on subspace
        best, bestspread = None, -1.0
        for Mv in iMs:
            P = Q.conj().T @ Mv @ Q
            ev = np.linalg.eigvalsh(P)
            sp = float(ev[-1] - ev[0])
            if sp > bestspread:
                best, bestspread = P, sp
        if bestspread < 1e-5:
            wt = tuple(float(np.vdot(Q[:, 0], Mv @ Q[:, 0]).real)
                       for Mv in iMs)
            key = tuple(round(x, 4) for x in wt)
            weights[key] = weights.get(key, 0) + d
            return
        w2, U = np.linalg.eigh(best)
        i = 0
        while i < d:
            j = i + 1
            while j < d and abs(w2[j] - w2[i]) < 1e-5:
                j += 1
            Qg = Q @ U[:, i:j]
            qg, _ = np.linalg.qr(Qg)
            rec(qg)
            i = j

    # group initial eigenvalues
    i = 0
    while i < n:
        j = i + 1
        while j < n and abs(w[j] - w[i]) < 1e-5:
            j += 1
        rec(V[:, i:j])
        i = j
    return weights


def spectrum_stats(ev):
    ztol = 1e-6
    pos = ev[ev > ztol]
    return {
        "neg": int((ev < -ztol).sum()),
        "zero": int((np.abs(ev) <= ztol).sum()),
        "pos": int(pos.size),
        "min_pos": float(pos.min()) if pos.size else None,
        "max_eig": float(ev[-1]),
        "cond_pos": float(pos.max() / pos.min())
        if pos.size else None,
        "min_eig": float(ev[0]),
    }


def threshold_sensitivity(ev):
    out = {}
    for tol in [1e-8, 1e-6, 1e-4, 1e-3]:
        out[f"zero_{tol:g}"] = int((np.abs(ev) < tol).sum())
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()

    Hs = np.load("stage23_hessians.npz")
    phis, energies, grads = load_vacua()
    spectra184 = np.load("stage184_hessian_spectra.npz")
    stab = np.load("stage21/stage21_stabilizer_algebras.npz")

    spectra = {}
    stab_mats = {}
    stab_decomp = {}
    goldstone = {}
    comparison = {"pairs": {}}

    # orbit tangent matrices for Goldstone check
    print("building orbit matrices...", flush=True)
    Js = [sa.orbit_matrix(phi, E_np, gens_np) for phi in phis]

    for k in range(10):
        H = Hs[f"H{k}"]
        asym = float(np.abs(H - H.T).max())
        ev, V = np.linalg.eigh(H)
        stats = spectrum_stats(ev)
        stats["hessian_asym"] = asym
        stats["thresholds"] = threshold_sensitivity(ev)
        spectra[str(k)] = {**stats,
                           "eigvals": np.round(ev, 8).tolist()}

        # stabilizer rep matrices on 650 coords
        B = stab[f"vac{k}"]                     # (kdim,27,27)
        kdim = B.shape[0]
        stab_mats[k] = B
        if kdim == 0:
            continue
        # Cartan basis for weight decomposition
        f = structure_constants(B)
        crank, cbasis = centralizer_chain(f, kdim, seed=k)
        Cart = np.einsum("aj,akl->jkl", cbasis, B)
        Ms = [rep_matrix_650(Cart[j], E_np)
              for j in range(crank)]

        # commutator residuals [H, M_j]
        comm_res = []
        for j, M in enumerate(Ms):
            C = H @ M - M @ H
            comm_res.append(float(np.linalg.norm(C) /
                                  (np.linalg.norm(H) *
                                   np.linalg.norm(M) + 1e-30)))
        # also full stabilizer basis check (sample up to 8)
        full_res = []
        for a in range(min(kdim, 8)):
            M = rep_matrix_650(B[a], E_np)
            C = H @ M - M @ H
            full_res.append(float(np.linalg.norm(C) /
                                  (np.linalg.norm(H) *
                                   np.linalg.norm(M) + 1e-30)))

        # weight decomposition of fluctuation space under Cartan
        wts = joint_weights_650(Ms) if crank else {}
        spectrum_w = {",".join(f"{x:g}" for x in key): m
                      for key, m in sorted(wts.items())}
        stab_decomp[str(k)] = {
            "stab_dim": int(kdim), "cartan_dim": int(crank),
            "comm_res_cartan": comm_res,
            "comm_res_basis_sample": full_res,
            "max_comm_res": float(max(comm_res + full_res)),
            "n_weight_spaces": len(wts),
            "weight_multiplicities": spectrum_w,
        }

        # Goldstone audit: Hessian null space vs orbit tangent
        null_idx = np.where(np.abs(ev) <= 1e-6)[0]
        Nnull = V[:, null_idx]                  # 650 x nnull
        J = Js[k]
        # project null basis onto orbit tangent column space
        Qj, _ = np.linalg.qr(J)
        overlap = np.linalg.norm(Qj.conj().T @ Nnull)
        gold_dim_expected = 78 - kdim
        goldstone[str(k)] = {
            "hessian_nullity": int(null_idx.size),
            "expected_goldstone": int(gold_dim_expected),
            "null_orbit_overlap_fro": float(overlap),
            "consistent": bool(
                abs(null_idx.size - gold_dim_expected) <= 2),
        }
        print(f"vac{k}: neg={stats['neg']} zero={stats['zero']} "
              f"pos={stats['pos']} min+={stats['min_pos']:.4f} "
              f"comm_res={max(comm_res+full_res):.2e} "
              f"gold={goldstone[str(k)]['consistent']}",
              flush=True)

    # ---------------- cross-vacuum comparison ------------------
    # eigenvalue degeneracy fingerprints: cluster positive eigs
    def clusters(ev, tol=1e-4):
        pos = ev[ev > 1e-6]
        cls = []
        for x in pos:
            if cls and abs(x - cls[-1][0]) < tol:
                cls[-1][1] += 1
                cls[-1][0] = (cls[-1][0] * (cls[-1][1] - 1)
                              + x) / cls[-1][1]
            else:
                cls.append([x, 1])
        return sorted([(round(v, 4), m) for v, m in cls],
                      key=lambda t: -t[1])

    for k in range(10):
        ev = np.array(spectra[str(k)]["eigvals"])
        spectra[str(k)]["pos_clusters_1e-4"] = clusters(ev)

    # pairwise spectral distance (sorted positive eigs)
    def posvec(k):
        return np.array([e for e in spectra[str(k)]["eigvals"]
                         if e > 1e-6])
    for a in range(10):
        for b in range(a + 1, 10):
            va, vb = posvec(a), posvec(b)
            n = min(len(va), len(vb))
            d = float(np.abs(va[:n] - vb[:n]).mean()) \
                if n else None
            comparison["pairs"][f"{a}-{b}"] = {
                "mean_abs_eig_diff": d,
                "n_pos_a": len(va), "n_pos_b": len(vb)}

    # targeted comparisons
    comparison["vac3_vs_vac9"] = {
        "pos_clusters_3": spectra["3"]["pos_clusters_1e-4"],
        "pos_clusters_9": spectra["9"]["pos_clusters_1e-4"],
        "note": "different stabilizer embeddings -> spectra "
                "expected to differ"}
    comparison["vac6_vs_vac7"] = {
        "clusters_6": spectra["6"]["pos_clusters_1e-4"],
        "clusters_7": spectra["7"]["pos_clusters_1e-4"],
        "note": "charge-conjugate stabilizers; spectra may be "
                "identical or sign-related"}
    comparison["vac8"] = {
        "clusters_8": spectra["8"]["pos_clusters_1e-4"]}
    comparison["vac0_su3cubed"] = {
        "clusters_0": spectra["0"]["pos_clusters_1e-4"],
        "expected": "su(3)^3 multiplet structure: dims 1,8,10,..."}

    # ---------------- write outputs ---------------------------
    slim = {k: {kk: vv for kk, vv in v.items()
                if kk != "eigvals"} for k, v in spectra.items()}
    with open(f"{OUT}/stage23_scalar_spectrum.json", "w") as fo:
        json.dump(slim, fo, indent=2)
    np.savez(f"{OUT}/stage23_scalar_spectra.npz",
             **{f"eig{k}": np.array(spectra[str(k)]["eigvals"])
                for k in range(10)})
    with open(f"{OUT}/stage23_stabilizer_decomposition.json",
              "w") as fo:
        json.dump(stab_decomp, fo, indent=2)
    with open(f"{OUT}/stage23_goldstone_mass_audit.json",
              "w") as fo:
        json.dump(goldstone, fo, indent=2)
    with open(f"{OUT}/stage23_cross_vacuum_comparison.json",
              "w") as fo:
        json.dump(comparison, fo, indent=2)

    # summary
    lines = ["STAGE 23 — SCALAR SPECTRUM SUMMARY", "=" * 60]
    for k in range(10):
        s = spectra[str(k)]
        g = goldstone[str(k)]
        sd = stab_decomp.get(str(k), {})
        lines.append(
            f"vac{k}: V={energies.get(k, float('nan')):.6f} "
            f"neg={s['neg']} zero={s['zero']} pos={s['pos']} "
            f"min+={s['min_pos']:.4f} max={s['max_eig']:.3f} "
            f"cond={s['cond_pos']:.1f} "
            f"null={g['hessian_nullity']} "
            f"gold_exp={g['expected_goldstone']} "
            f"comm={sd.get('max_comm_res', float('nan')):.1e}")
    lines += ["", "CAVEATS:",
              "- Hessian eigenvalues are raw coordinate-convention",
              "  values; physical masses require kinetic metric",
              "  (not yet defined).",
              "- Zero-mode counts include ~70 E6 orbit directions;",
              "  physical masslessness also depends on whether",
              "  E6 is gauged (undecided).",
              "- Weight decompositions are Cartan-level",
              "  fingerprints, not full irrep labels."]
    with open(f"{OUT}/stage23_summary.txt", "w") as fo:
        fo.write("\n".join(lines) + "\n")
    print("\n" + "\n".join(lines))
    print("DONE")


if __name__ == "__main__":
    main()
