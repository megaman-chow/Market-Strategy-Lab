#!/usr/bin/env python3
"""
V4 STAGE 21B — STABILIZER WEIGHT SPECTRA (embedding fingerprints)

For each vacuum: extract a Cartan (maximal abelian) subalgebra of
the stabilizer via iterated centralizers, build the commuting
anti-Hermitian generators on C^27, jointly diagonalize them, and
record the weight multiplicity spectrum.  This distinguishes
vacua whose stabilizer ALGEBRAS coincide (e.g. vac3 vs vac9,
both u(1)^4) at the level of the isotropy representation.
"""
import json
import os
import numpy as np

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_stabilizer_classify as sc
from v4_e6_650_stage21 import (structure_constants, bracket,
                               load_vacua)


def centralizer_chain(f, k, seed=0, max_iter=80):
    """Return (rank, Q) where Q columns are orthonormal
    coefficient vectors in R^k spanning a Cartan subalgebra."""
    rng = np.random.default_rng(seed)

    def cent(basis, h):
        r = basis.shape[1]
        M = np.zeros((r, r))
        for a in range(r):
            w = bracket(h, basis[:, a], f)
            M[:, a] = np.linalg.lstsq(basis, w, rcond=None)[0]
        _, sv, Vt = np.linalg.svd(M)
        tol = max(sv[0] * 1e-9, 1e-10) if sv.size else 0
        rank = int((sv > tol).sum())
        return basis @ Vt[rank:].T

    basis = np.eye(k)
    for _ in range(max_iter):
        r = basis.shape[1]
        if r <= 1:
            break
        coeffs = basis @ rng.normal(size=r)
        coeffs /= np.linalg.norm(coeffs)
        nb = cent(basis, coeffs)
        if nb.shape[1] >= r:
            break
        basis = nb
    q, _ = np.linalg.qr(basis)
    return basis.shape[1], q


def joint_eig(Q, Bs, depth=0):
    """Q: n x d orthonormal basis of a subspace invariant under
    all Bs (commuting anti-Hermitian).  Returns list of
    (unit_vector, weight_tuple)."""
    d = Q.shape[1]
    if d == 1:
        v = Q[:, 0]
        wt = tuple(float((v.conj() @ B @ v).imag) for B in Bs)
        return [(v, wt)]

    # pick matrix with largest eigenvalue spread on subspace
    best, bestspread = None, -1.0
    for B in Bs:
        M = 1j * (Q.conj().T @ B @ Q)          # Hermitian
        ev = np.linalg.eigvalsh(M)
        spread = float(ev[-1] - ev[0])
        if spread > bestspread:
            best, bestspread = B, spread
    if bestspread < 1e-7:
        # all matrices scalar on this subspace -> d copies
        wt = tuple(float((Q[:, 0].conj() @ B @ Q[:, 0]).imag)
                   for B in Bs)
        return [(Q[:, a] / np.linalg.norm(Q[:, a]), wt)
                for a in range(d)]

    M = 1j * (Q.conj().T @ best @ Q)
    w, U = np.linalg.eigh(M)
    # group degenerate eigenvalues
    out = []
    i = 0
    while i < d:
        j = i + 1
        while j < d and abs(w[j] - w[i]) < 1e-6:
            j += 1
        Qg = Q @ U[:, i:j]
        # re-orthonormalize (numerical safety)
        qg, _ = np.linalg.qr(Qg)
        out.extend(joint_eig(qg, Bs, depth + 1))
        i = j
    return out


def weight_spectrum(Bs):
    n = Bs[0].shape[0]
    res = joint_eig(np.eye(n, dtype=complex), Bs)
    weights = {}
    for v, wt in res:
        key = tuple(round(x, 5) for x in wt)
        weights[key] = weights.get(key, 0) + 1
    return weights


def main():
    os.makedirs("stage21", exist_ok=True)
    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    phis, energies, grads = load_vacua()

    out = {}
    for k, phi in enumerate(phis):
        B, rankJ = sc.stabilizer_algebra(phi, E_np, gens_np)
        kdim = B.shape[0]
        if kdim == 0:
            continue
        f = structure_constants(B)
        crank, cbasis = centralizer_chain(f, kdim, seed=k)
        # Cartan elements as combos of stabilizer basis matrices
        Cart = np.einsum("aj,akl->jkl", cbasis, B)
        Bs = [Cart[j] for j in range(crank)]
        wts = weight_spectrum(Bs)
        spectrum = {",".join(f"{x:g}" for x in key): m
                    for key, m in sorted(wts.items())}
        out[str(k)] = {"stab_dim": int(kdim),
                       "cartan_dim": int(crank),
                       "n_weights": int(sum(wts.values())),
                       "weights": spectrum}
        print(f"vac{k}: stab={kdim} cartan={crank} "
              f"weights={sum(wts.values())} distinct="
              f"{len(wts)}", flush=True)
        for key, m in sorted(wts.items(),
                             key=lambda kv: -kv[1])[:8]:
            print(f"    w={key} x{m}")

    with open("stage21/stage21_weight_spectra.json", "w") as fo:
        json.dump(out, fo, indent=2)
    print("saved stage21/stage21_weight_spectra.json")


if __name__ == "__main__":
    main()
