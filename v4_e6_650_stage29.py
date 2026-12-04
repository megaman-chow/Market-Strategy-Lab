#!/usr/bin/env python3
"""
V4 STAGE 29 — HIGGS SECTOR / GAUGE-SINGLET SCALAR SPECTRUM

For each vacuum: build the stabilizer representation on the
650-dim fluctuation space (rep_matrix_650 for every stabilizer
generator), find the COMMON KERNEL = directions transforming
as singlets under the unbroken gauge algebra.  These are the
scalars neutral under the unbroken gauge group — the
Higgs-relevant modes.

Then project Hessian eigenvectors onto the singlet subspace
to extract the gauge-singlet scalar spectrum.

Outputs: stage29_singlet_spectrum.json/.npz,
         stage29_higgs_sector.md, stage29_summary.txt
"""
import json
import os
import numpy as np

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
from v4_e6_650_stage23 import rep_matrix_650
from v4_e6_650_stage21 import load_vacua


def singlet_space(B, E_np):
    """Common kernel of all stabilizer rep matrices.
    Returns orthonormal basis (650 x s)."""
    kdim = B.shape[0]
    blocks = []
    for a in range(kdim):
        M = rep_matrix_650(B[a], E_np)
        blocks.append(M)
    S = np.vstack(blocks)              # (kdim*650, 650)
    # economy SVD; null space = right singular vectors with
    # ~zero singular values
    _, sv, Vt = np.linalg.svd(S, full_matrices=False)
    tol = max(sv[0] * 1e-8, 1e-10)
    null = Vt[int((sv > tol).sum()):].T   # 650 x s
    return null, sv


def main():
    os.makedirs("stage29", exist_ok=True)
    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    phis, energies, grads = load_vacua()
    stab = np.load("stage21/stage21_stabilizer_algebras.npz")
    Hs = np.load("stage23_hessians.npz")

    out = {}
    spectra_out = {}
    for k in range(10):
        B = stab[f"vac{k}"]
        kdim = B.shape[0]
        print(f"vac{k}: stab dim {kdim}, building rep matrices...",
              flush=True)
        S, sv = singlet_space(B, E_np)
        sdim = S.shape[1]
        print(f"  singlet dim = {sdim}", flush=True)

        H = Hs[f"H{k}"]
        ev, V = np.linalg.eigh(H)
        # project each eigenvector onto singlet space
        proj = S.T @ V                      # s x 650
        pn = np.linalg.norm(proj, axis=0)   # per eigenvector
        is_singlet = pn > 0.999
        sing_eigs = ev[is_singlet]
        singlet_idx = np.where(is_singlet)[0]

        # also: are Goldstone (zero-eig) directions singlets?
        ztol = 1e-6
        gold_idx = np.where(np.abs(ev) <= ztol)[0]
        gold_singlet = int((pn[gold_idx] > 0.999).sum())

        out[str(k)] = {
            "stab_dim": int(kdim),
            "singlet_dim": int(sdim),
            "n_singlet_eigs": int(is_singlet.sum()),
            "singlet_eigs": np.round(sing_eigs, 6).tolist(),
            "goldstone_total": int(gold_idx.size),
            "goldstones_that_are_singlets": gold_singlet,
            "min_sv": float(sv[-1]) if sv.size else None,
            "max_sv": float(sv[0]),
        }
        spectra_out[f"vac{k}_singlet_eigs"] = sing_eigs
        print(f"  singlet eigs: n={is_singlet.sum()} "
              f"range [{sing_eigs.min() if sing_eigs.size else 0:.4f},"
              f"{sing_eigs.max() if sing_eigs.size else 0:.4f}] "
              f"gold_singlet={gold_singlet}/{gold_idx.size}",
              flush=True)

    with open("stage29/stage29_singlet_spectrum.json", "w") as fo:
        json.dump(out, fo, indent=2)
    np.savez("stage29/stage29_singlet_spectra.npz", **spectra_out)

    # ---- Higgs-sector writeup ----
    md = ["# Stage 29 — Higgs Sector / Gauge-Singlet Scalars", ""]
    md.append("The common kernel of the stabilizer representation")
    md.append("on the 650 fluctuation space gives directions neutral")
    md.append("under the unbroken gauge algebra — the only scalar")
    md.append("modes that can remain light without gauge protection.")
    md.append("")
    for k in range(10):
        v = out[str(k)]
        md.append(
            f"- **vac{k}**: stab dim {v['stab_dim']}, "
            f"singlets {v['singlet_dim']}, "
            f"singlet eigs {v['n_singlet_eigs']} "
            f"[{min(v['singlet_eigs']) if v['singlet_eigs'] else 0:.4f}"
            f",{max(v['singlet_eigs']) if v['singlet_eigs'] else 0:.4f}], "
            f"Goldstones-in-singlet-space "
            f"{v['goldstones_that_are_singlets']}")
    md.append("")
    md.append("V(H) identification: the canonical V4 V(H) term is")
    md.append("replaced by the E6-invariant 650 potential computed")
    md.append("in Stages 16-23 (quartic boundedness, Classification")
    md.append("C). Its 10 vacuum orbits are the candidate Higgs")
    md.append("vacua; the singlet spectrum above gives the would-be")
    md.append("physical scalar masses (raw Hessian units, pending")
    md.append("kinetic normalization).")
    md.append("")
    md.append("CAVEAT: singlet = neutral under the STABILIZER")
    md.append("(unbroken gauge). E6 is global under candidate-1, so")
    md.append("E6-breaking Goldstones are not gauge eaten unless")
    md.append("E6 is gauged — an open question for Stage 30.")
    open("stage29/stage29_higgs_sector.md", "w").write(
        "\n".join(md) + "\n")

    lines = ["STAGE 29 — GAUGE-SINGLET SCALAR SUMMARY", "=" * 55]
    for k in range(10):
        v = out[str(k)]
        lines.append(
            f"vac{k}: stab={v['stab_dim']} singlet_dim={v['singlet_dim']} "
            f"singlet_eigs={v['n_singlet_eigs']} "
            f"gold_singlet={v['goldstones_that_are_singlets']}/"
            f"{v['goldstone_total']}")
    open("stage29/stage29_summary.txt", "w").write(
        "\n".join(lines) + "\n")
    print("\n" + "\n".join(lines))
    print("DONE")


if __name__ == "__main__":
    main()
