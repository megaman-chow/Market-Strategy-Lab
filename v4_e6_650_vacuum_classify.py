#!/usr/bin/env python3
"""
V4 STAGE 18 — CLASSIFY THE STAGE-17 VACUUM CANDIDATES

For one representative per energy cluster from
stage17_vacuum_search.npz:

  18A  Full 650x650 Hessian -> negative / zero / positive counts
  18B  Stabilizer dimension via ker(T -> i[T, X])  -> orbit dim
       Singlet-plane (S,A) overlap of each candidate

Generators are built once via v4_e6_650_projector and cached to
e6_generators_78.npy so the ordering/normalization is fixed.

Run:
    python v4_e6_650_vacuum_classify.py
"""

import os
import numpy as np
import torch

import v4_e6_650_projector as proj
import v4_e6_650_invariants as inv_mod
import v4_e6_650_hessian as hess
import v4_e6_650_vacuum_search as vs


DIM = 650
GEN_FILE = "e6_generators_78.npy"
NPZ = "stage17_vacuum_search.npz"


def load_generators():
    if os.path.exists(GEN_FILE):
        return np.load(GEN_FILE)
    _, _, _, gens = proj.build_e6_generators()
    gens_np = np.stack([inv_mod.to_np(T) for T in gens])
    np.save(GEN_FILE, gens_np)
    return gens_np


def field_of(phi, E):
    return np.einsum("a,aij->ij", phi, E)


def stabilizer_dim(X, basis_mats, gens_np):
    M = np.zeros((DIM, 78))
    for A, T in enumerate(gens_np):
        comm = 1j * (T @ X - X @ T)
        M[:, A] = np.einsum(
            "aij,ji->a", basis_mats, comm).real * 2.0
    sv = np.linalg.svd(M, compute_uv=False)
    tol = sv.max() * 1e-7
    rank = int((sv > tol).sum())
    gap = sv[-1] / sv[-2] if len(sv) > 1 else np.inf
    return 78 - rank, rank, sv[-6:], gap


def singlet_overlap(phi, basis_mats, gens_np):
    S, A = hess.singlet_mats(gens_np)
    cS = np.einsum("aij,ji->a", basis_mats, S).real * 2.0
    cA = np.einsum("aij,ji->a", basis_mats, A).real * 2.0
    cS /= np.linalg.norm(cS)
    cA /= np.linalg.norm(cA)
    return float(np.dot(phi, cS)), float(np.dot(phi, cA))


def hessian_spectrum(potential, phi, device):
    c = torch.tensor(phi, dtype=torch.float64,
                     device=device, requires_grad=True)
    H = torch.autograd.functional.hessian(
        lambda x: potential(x), c.detach()
    )
    H = 0.5 * (H + H.T)
    return np.linalg.eigvalsh(H.detach().cpu().numpy())


def main():
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")

    print("=" * 74)
    print("V4 STAGE 18 — VACUUM CANDIDATE CLASSIFICATION")
    print("=" * 74)

    E_np, d_np = vs.load_artifacts()
    E, d, potential = vs.make_potential(E_np, d_np, device)
    gens_np = load_generators()
    print(f"generators: {gens_np.shape}  (cached: {GEN_FILE})")

    data = np.load(NPZ)
    coords = data["coordinates"]
    energies = data["energies"]
    grads = data["gradient_norms"]
    cids = data["cluster_ids"]
    phi_bench = data["benchmark_coordinates"]

    reps = []
    for cid in sorted(set(cids.tolist())):
        idx = np.where(cids == cid)[0]
        best = idx[np.argmin(grads[idx])]
        reps.append((int(cid), best))

    print(f"\nclusters: {len(reps)} representatives")

    rows = []
    for cid, idx in reps:
        phi = coords[idx]
        print(f"\n--- cluster {cid} | candidate {idx} | "
              f"V={energies[idx]:.10f} |grad|={grads[idx]:.2e}")

        # Hessian
        ev = hessian_spectrum(potential, phi, device)
        n_neg = int((ev < -1e-6).sum())
        n_zero = int((np.abs(ev) < 1e-6).sum())
        n_pos = int((ev > 1e-6).sum())
        print(f"  Hessian: neg={n_neg} zero={n_zero} pos={n_pos}")
        print(f"    min={ev[0]:.4f} max={ev[-1]:.4f}")

        # stabilizer / orbit
        X = field_of(phi, E_np)
        stab, orbit, sv_tail, gap = stabilizer_dim(
            X, E_np, gens_np)
        print(f"  stabilizer dim = {stab}   orbit dim = {orbit}")
        print(f"  smallest sv: {sv_tail}  gap={gap:.2e}")

        # singlet overlap
        oS, oA = singlet_overlap(phi, E_np, gens_np)
        print(f"  singlet overlap: S={oS:+.4f} A={oA:+.4f} "
              f"(norm frac S={oS**2/ (phi@phi):.3f})")

        rows.append({
            "cluster": cid, "index": int(idx),
            "energy": float(energies[idx]),
            "grad": float(grads[idx]),
            "neg": n_neg, "zero": n_zero, "pos": n_pos,
            "eig_min": float(ev[0]), "eig_max": float(ev[-1]),
            "stab": stab, "orbit": orbit,
            "overlap_S": oS, "overlap_A": oA,
        })

    print("\n" + "=" * 74)
    print("SUMMARY TABLE")
    print("=" * 74)
    print(f"{'cl':>3} {'V':>14} {'neg':>4} {'zero':>5} {'pos':>4} "
          f"{'stab':>5} {'orbit':>6} {'S_ovlp':>8} {'A_ovlp':>8}")
    for r in rows:
        print(f"{r['cluster']:>3} {r['energy']:>14.6f} "
              f"{r['neg']:>4} {r['zero']:>5} {r['pos']:>4} "
              f"{r['stab']:>5} {r['orbit']:>6} "
              f"{r['overlap_S']:>8.3f} {r['overlap_A']:>8.3f}")

    # benchmark sanity: cluster containing phi_bench energy
    for r in rows:
        if abs(r["energy"] - float(data["benchmark_energy"])) < 1e-9:
            ref = np.load("hessian_eigvals.npy")
            same = np.allclose(
                np.sort(np.abs([r['eig_min'], r['eig_max']])),
                np.sort(np.abs([ref[0], ref[-1]])),
                atol=1e-4)
            print(f"\ncluster {r['cluster']} matches benchmark "
                  f"energy; spectrum endpoints consistent: {same}")

    print("\nDONE")


if __name__ == "__main__":
    main()
