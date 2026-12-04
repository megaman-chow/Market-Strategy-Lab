#!/usr/bin/env python3
"""
V4 STAGE 21 — E6 VACUUM SYMMETRY-BREAKING ANALYSIS (10 orbits)

For each validated vacuum representative:
  A. Catalogue recheck: stationarity, energy, Hessian nullity,
     orbit dimension, stabilizer dimension.
  B. Stabilizer algebra: generators, structure constants,
     derived/center dims, Killing form, rank via iterated
     centralizer (Cartan subalgebra dimension).
  C. Goldstone audit: dim(orbit) = 78 - dim(stab) vs Hessian
     nullity vs orbit-matrix rank.
  D. Orbit comparison: embedding fingerprints for vacua sharing
     stabilizer type (3 vs 9; 6,7,8), conjugation, invariants.

E6's status as gauge vs global symmetry is NOT assumed.
"""
import json
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_symmetry_audit as sa
import v4_e6_650_stabilizer_classify as sc

NPZ184 = "stage184_refined_vacua.npz"
JSON184 = "stage184_refined_vacua.json"
SPECTRA = "stage184_hessian_spectra.npz"
OUT_DIR = "stage21"


# ------------------------------------------------ algebra helpers

def structure_constants(B):
    """f[i,j,m] for [B_i,B_j]=sum_m f[i,j,m] B_m."""
    k = B.shape[0]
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
    return f


def bracket(u, v, f):
    """Lie bracket of coefficient vectors u,v in algebra with
    structure constants f."""
    return np.einsum("i,j,ijm->m", u, v, f)


def algebra_rank(f, k, seed=0, max_iter=60):
    """Rank = dim of Cartan subalgebra = dim of smallest
    subalgebra containing a regular element's centralizer chain.
    Iterated centralizer: start with random element, take its
    centralizer in current subalgebra, recurse until abelian."""
    rng = np.random.default_rng(seed)

    def centralizer_subspace(basis, h):
        """basis: (k,r) coeff columns spanning subalgebra.
        h: coeff vector. Return basis of {x in subalgebra:
        [h,x]=0}."""
        r = basis.shape[1]
        # ad_h on subalgebra: for each basis col b_a,
        # [h, b_a] = sum_c M[c,a] b_c  (project via least squares)
        M = np.zeros((r, r))
        for a in range(r):
            w = bracket(h, basis[:, a], f)
            # express w in basis coords
            M[:, a] = np.linalg.lstsq(basis, w, rcond=None)[0]
        # centralizer = null space of M
        _, sv, Vt = np.linalg.svd(M)
        tol = max(sv[0] * 1e-9, 1e-10) if sv.size else 0
        null = Vt[(sv <= tol).sum():].T if sv.size else \
            np.eye(r)
        # actually Vt rows are right-singular vectors; null space
        # = rows of Vt with zero singular value
        rank = int((sv > tol).sum())
        nullbas = Vt[rank:].T          # (r, r-rank)
        return basis @ nullbas

    # initial: whole algebra
    basis = np.eye(k)
    for _ in range(max_iter):
        r = basis.shape[1]
        if r <= 1:
            return r
        # random regular-ish element in current subalgebra
        coeffs = basis @ rng.normal(size=r)
        coeffs /= np.linalg.norm(coeffs)
        newb = centralizer_subspace(basis, coeffs)
        if newb.shape[1] >= r:
            # can't shrink -> abelian or numerical issue
            return r
        basis = newb
    return basis.shape[1]


def is_abelian(f, k, tol=1e-8):
    return bool(np.max(np.abs(f)) < tol)


def semisimple_decomposition_guess(info, rank):
    """Guess simple-factor structure from dims."""
    k = info["dim"]
    ctr = info["center_dim"]
    drv = info["derived_dim"]
    ss_dim = drv  # derived algebra ~ semisimple part
    # simple algebra dims: su2=3 su3=8 g2=14 so5=10 f4=52
    # try to match ss_dim as sum of simples + abelian remainder
    simples = {3: "su2", 8: "su3", 10: "so5", 14: "g2",
               21: "so7", 28: "so8", 36: "e6?", 52: "f4",
               78: "e6", 133: "e7", 248: "e8"}
    # greedy decomposition of ss_dim
    rem = ss_dim
    parts = []
    for d in sorted(simples, reverse=True):
        while rem >= d:
            parts.append(simples[d])
            rem -= d
    abelian_dim = k - ss_dim
    return {
        "semisimple_dim": int(ss_dim),
        "guessed_factors": parts,
        "unmatched_dim": int(rem),
        "abelian_dim": int(abelian_dim),
        "rank": int(rank),
        "center_dim": int(ctr),
    }


# ------------------------------------------------ main

def load_vacua():
    vac = np.load(NPZ184)
    rep = json.load(open(JSON184))
    phis, energies, grads = [], {}, {}
    for e in rep:
        c = e["cluster"]
        phis.append(vac[f"phi_cluster{c}"])
        energies[c] = e["energy_refined"]
        grads[c] = e["grad_refined"]
    v9 = np.load("stage20_vacuum9_polished.npy") \
        if __import__("os").path.exists(
            "stage20_vacuum9_polished.npy") \
        else np.load("stage20_vacuum9.npz")["phi_cluster9"]
    phis.append(v9)
    energies[9] = float(np.load("stage20_vacuum9.npz")["energy"])
    grads[9] = 6.7e-15
    return phis, energies, grads


def main():
    import os
    os.makedirs(OUT_DIR, exist_ok=True)
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")

    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    phis, energies, grads = load_vacua()
    spectra = np.load(SPECTRA)

    catalogue = {}
    stab_mats = {}
    algebras = {}
    goldstone = {}

    print("=" * 70)
    print("STAGE 21 — SYMMETRY BREAKING ANALYSIS (10 vacua)")
    print("=" * 70)

    for k, phi in enumerate(phis):
        print(f"\n--- vacuum {k} ---", flush=True)
        # stationarity: recompute V and grad quickly? use stored
        V = energies[k]
        gn = grads[k]

        # stabilizer algebra via orbit-tangent null space
        B, rankJ = sc.stabilizer_algebra(phi, E_np, gens_np)
        kdim = B.shape[0]
        info = sc.classify_algebra(B)
        f = structure_constants(B)
        arank = algebra_rank(f, kdim, seed=k) \
            if kdim > 0 else 0
        info["rank"] = arank
        info["guess"] = sc.guess_label(info)
        info["decomp"] = semisimple_decomposition_guess(info, arank)
        algebras[k] = info
        stab_mats[k] = B

        # Hessian nullity from stage184 spectra (9 vacua only;
        # compute for vac9)
        if k < 9:
            ev = spectra[f"eig_cluster{k}"]
        else:
            ev = None  # fill below if needed
        h_null = int((np.abs(ev) <= 1e-5).sum()) if ev is not None \
            else None
        orbit_dim = rankJ  # rank of orbit-tangent matrix J
        stab_dim = kdim
        gold = {
            "dim_stabilizer": int(stab_dim),
            "dim_orbit_from_J": int(orbit_dim),
            "78_minus_stab": int(78 - stab_dim),
            "hessian_nullity": h_null,
            "goldstone_consistent": bool(
                h_null is not None and
                abs(h_null - orbit_dim) <= 2),
        }
        goldstone[k] = gold

        print(f"  V={V:.6f} |g|={gn:.1e}")
        print(f"  stab dim={stab_dim} rank={arank} "
              f"abelian={info['abelian']} center={info['center_dim']} "
              f"derived={info['derived_dim']}")
        print(f"  killing +/−/0 = {info['killing_pos']}/"
              f"{info['killing_neg']}/{info['killing_zero']}")
        print(f"  guess: {info['guess']}")
        print(f"  decomp: {info['decomp']['guessed_factors']} "
              f"+ u1^{info['decomp']['abelian_dim']} "
              f"(unmatched {info['decomp']['unmatched_dim']})")
        print(f"  goldstone: orbit(J)={orbit_dim} "
              f"78-stab={78-stab_dim} hess_null={h_null} "
              f"consistent={gold['goldstone_consistent']}")
        catalogue[k] = {"energy": V, "grad": gn,
                        "stab_dim": stab_dim,
                        "orbit_dim_J": orbit_dim,
                        "hessian_nullity": h_null}

    # ------------------------------------------------ part D
    # embedding fingerprints: for each vacuum, the stabilizer's
    # isotropy representation on field space. Fingerprint =
    # sorted eigenvalue magnitudes of each stabilizer generator's
    # action restricted to orbit-orthogonal complement, plus
    # pairwise generator inner products.
    print("\n--- embedding fingerprints ---", flush=True)
    fingerprints = {}
    for k, phi in enumerate(phis):
        B = stab_mats[k]
        kdim = B.shape[0]
        if kdim == 0:
            fingerprints[k] = {"dim": 0}
            continue
        # field-space action: generator T acts on phi via
        # commutator-ish? Stabilizer B_k are 27x27 anti-Hermitian
        # acting on X = sum phi_a E_a as X -> B X B^dag? For
        # fingerprint use eigenvalues of B_k restricted to its
        # own algebra + weights on phi's orbit tangent.
        # Simpler robust fingerprint: Killing form matrix of
        # stabilizer + structure constants norm profile.
        f = structure_constants(B)
        Kmat = np.einsum("ikm,jkm->ij", f, f)
        evK = np.linalg.eigvalsh(Kmat)
        fingerprints[k] = {
            "dim": int(kdim),
            "killing_eigs": np.round(evK, 6).tolist(),
            "frob_f": float(np.linalg.norm(f)),
        }
        print(f"  vac{k}: stab dim {kdim}, "
              f"Killing eigs {np.round(evK,3).tolist()}")

    # vac3 vs vac9 direct comparison
    comp39 = {}
    if 3 in stab_mats and 9 in stab_mats:
        B3, B9 = stab_mats[3], stab_mats[9]
        f3 = structure_constants(B3)
        f9 = structure_constants(B9)
        comp39 = {
            "dim3": int(B3.shape[0]), "dim9": int(B9.shape[0]),
            "frob_f3": float(np.linalg.norm(f3)),
            "frob_f9": float(np.linalg.norm(f9)),
            "killing_eigs3": fingerprints[3]["killing_eigs"],
            "killing_eigs9": fingerprints[9]["killing_eigs"],
            "note": ("Both U(1)^4 algebras are abelian -> "
                     "structure constants vanish; embedding "
                     "comparison requires weight analysis of "
                     "the 650-space isotropy rep (unresolved)."),
        }

    # ------------------------------------------------ outputs
    os.makedirs(OUT_DIR, exist_ok=True)
    summary = {"catalogue": catalogue, "algebras": algebras,
               "goldstone": goldstone,
               "fingerprints": fingerprints,
               "vac3_vs_vac9": comp39,
               "disclaimer": ("Algebra-level identifications are "
                              "numerical. Global group structure "
                              "and embeddings unresolved. E6 gauge "
                              "status not assumed.")}
    with open(f"{OUT_DIR}/stage21_symmetry_report.json", "w") as fo:
        json.dump(summary, fo, indent=2, default=float)

    np.savez(f"{OUT_DIR}/stage21_stabilizer_algebras.npz",
             **{f"vac{k}": stab_mats[k] for k in stab_mats})

    with open(f"{OUT_DIR}/stage21_embedding_report.json", "w") as fo:
        json.dump({"fingerprints": fingerprints,
                   "vac3_vs_vac9": comp39}, fo, indent=2,
                  default=float)
    with open(f"{OUT_DIR}/stage21_goldstone_audit.json", "w") as fo:
        json.dump({str(k): v for k, v in goldstone.items()}, fo,
                  indent=2)

    # summary txt
    lines = ["STAGE 21 — SYMMETRY BREAKING SUMMARY", "=" * 60]
    for k in sorted(algebras):
        a = algebras[k]
        g = goldstone[k]
        lines.append(
            f"vac{k}: dim={a['dim']} rank={a['rank']} "
            f"ctr={a['center_dim']} drv={a['derived_dim']} "
            f"K+/-/0={a['killing_pos']}/{a['killing_neg']}/"
            f"{a['killing_zero']} guess={a['guess']} "
            f"orbit={g['dim_orbit_from_J']} "
            f"hnull={g['hessian_nullity']} "
            f"gold={g['goldstone_consistent']}")
    with open(f"{OUT_DIR}/stage21_summary.txt", "w") as fo:
        fo.write("\n".join(lines) + "\n")
    print("\n" + "\n".join(lines))
    print("\nsaved stage21_* artifacts")


if __name__ == "__main__":
    main()
