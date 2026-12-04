#!/usr/bin/env python3
"""
V4 STAGE 22 — GAUGE-BOSON MASSES

Gauge group = SU(3)^3 = vacuum-0 stabilizer algebra (candidate-1
identification, Stage 24).  For each vacuum k, the vev X_k may
break the gauge group: unbroken directions = gauge algebra
elements acting trivially on X_k.

Mass matrix: M^2_AB ~ kappa * g_X^2 * <[T_A,X_k],[T_B,X_k]>
computed via orbit-tangent matrix J_k (650x78) restricted to
the 24 gauge-generator coefficient vectors C (78x24).

Outputs: stage22_gauge_boson_masses.json/.npz,
         stage22_gauge_spectrum.md, stage22_summary.txt
"""
import json
import os
import numpy as np

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_symmetry_audit as sa
import v4_e6_650_stabilizer_classify as sc
from v4_e6_650_stage21 import load_vacua


def gauge_coeffs(phi0, E_np, gens_np):
    """78x24 coefficient matrix C: stabilizer of vac0 = gauge
    algebra SU(3)^3, columns = E6-generator coefficients."""
    J = sa.orbit_matrix(phi0, E_np, gens_np)
    U, sv, Vt = np.linalg.svd(J, full_matrices=False)
    ratios = sv[:-1] / np.maximum(sv[1:], 1e-300)
    rank = int(np.argmax(ratios)) + 1
    C = Vt[rank:].conj().T          # (78, 24)
    return C, rank


def main():
    os.makedirs("stage22", exist_ok=True)
    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    phis, energies, grads = load_vacua()

    C, rank0 = gauge_coeffs(phis[0], E_np, gens_np)
    print(f"gauge algebra dim = {C.shape[1]} "
          f"(orbit rank {rank0})", flush=True)

    out = {}
    spectra = {}
    for k in range(10):
        Jk = sa.orbit_matrix(phis[k], E_np, gens_np)   # 650x78
        Mk = Jk @ C                                   # 650x24
        # gauge-boson mass^2 matrix ~ Mk^T Mk
        G = Mk.T @ Mk                                 # 24x24
        ev, V = np.linalg.eigh(G)
        # unbroken = ~zero eigenvalues (absolute tol: massive
        # eigenvalues are O(1) in raw units)
        ztol = 1e-8
        n_massless = int((ev <= ztol).sum())
        massive = ev[ev > ztol]
        out[str(k)] = {
            "energy": energies[k],
            "unbroken_gauge_dim": n_massless,
            "n_massive_gauge_bosons": int(massive.size),
            "mass_eigs_raw": np.round(ev, 8).tolist(),
            "massless_eigs": np.round(ev[:n_massless], 10).tolist(),
            "min_massive": float(massive.min())
            if massive.size else None,
            "max_mass": float(np.sqrt(ev[-1])),
        }
        spectra[f"vac{k}_gauge_mass_eigs"] = ev
        print(f"vac{k}: unbroken={n_massless} "
              f"massive={massive.size} "
              f"min_m={np.sqrt(massive.min()) if massive.size else 0:.4f}"
              f" max_m={np.sqrt(ev[-1]):.4f}", flush=True)

    with open("stage22/stage22_gauge_boson_masses.json", "w") as fo:
        json.dump(out, fo, indent=2)
    np.savez("stage22/stage22_gauge_spectra.npz", **spectra)

    # per-factor split for vac0 sanity + interesting vacua:
    # gauge algebra = 3 su(3) ideals; project mass matrix onto
    # factor subspaces using stage21 ideal decomposition order
    # (clusters order may differ; use stabilizer B basis split
    # by which ideal each generator belongs to — approximate via
    # block structure of G eigenvectors; skip detailed split,
    # report eigenvalue degeneracies instead)
    md = ["# Stage 22 — Gauge-Boson Masses (SU(3)^3 gauge)", ""]
    md.append("Mass^2 matrix M^2_AB ~ kappa g_X^2 <[T_A,X_vac],")
    md.append("[T_B,X_vac]> computed from orbit-tangent action.")
    md.append("Units: raw (kappa*g^2 absorbed).")
    md.append("")
    for k in range(10):
        v = out[str(k)]
        md.append(
            f"- vac{k} (V={v['energy']:.4f}): unbroken gauge dim "
            f"{v['unbroken_gauge_dim']}, massive bosons "
            f"{v['n_massive_gauge_bosons']}, "
            f"mass range "
            f"{np.sqrt(max(v['mass_eigs_raw'][v['unbroken_gauge_dim']:]+[0])):.3f}"
            f" - {v['max_mass']:.3f}")
    md.append("")
    md.append("vac0 expectation: all 24 massless (vev preserves")
    md.append("SU(3)^3). Other vacua: generic breaking -> most")
    md.append("or all 24 bosons massive.")
    open("stage22/stage22_gauge_spectrum.md", "w").write(
        "\n".join(md) + "\n")

    lines = ["STAGE 22 — GAUGE-BOSON MASS SUMMARY", "=" * 50]
    for k in range(10):
        v = out[str(k)]
        lines.append(
            f"vac{k}: unbroken={v['unbroken_gauge_dim']} "
            f"massive={v['n_massive_gauge_bosons']} "
            f"min={v['min_massive']} max={v['max_mass']:.4f}")
    open("stage22/stage22_summary.txt", "w").write(
        "\n".join(lines) + "\n")
    print("\n" + "\n".join(lines))
    print("DONE")


if __name__ == "__main__":
    main()
