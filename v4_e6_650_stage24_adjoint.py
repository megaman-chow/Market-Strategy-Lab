#!/usr/bin/env python3
"""
V4 STAGE 24a — E6 ADJOINT BRANCHING UNDER VACUUM-0 SU(3)^3

Verify  78 -> (8,1,1)+(1,8,1)+(1,1,8)+(3,3,3)+(3bar,3bar,3bar)
by computing the joint weight spectrum of the stabilizer Cartan
on the 78-dimensional adjoint representation (the E6 generators
themselves).

Expected: 72 nonzero weights (mult 1) + zero weight (mult 6).
"""
import json
import numpy as np

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_stabilizer_classify as sc
from v4_e6_650_stage21 import structure_constants, load_vacua
from v4_e6_650_stage21_weights import centralizer_chain


def adjoint_weights(Cart, gens_np):
    """Cart: list of anti-Hermitian 27x27 stabilizer-Cartan mats.
    Returns list of 78x78 real adjoint matrices M_j where
    [Cart_j, T_b] = sum_a M_j[a,b] T_a  (Tr(T_a T_b)=3 d_ab)."""
    Ms = []
    for C in Cart:
        M = np.zeros((78, 78))
        for b, T in enumerate(gens_np):
            comm = C @ T - T @ C        # Hermitian
            M[:, b] = np.einsum(
                "aij,ji->a", gens_np, comm).real / 3.0
        Ms.append(M)
    return Ms


def joint_weights(Ms, n, tol=1e-5):
    """Joint eigen-decomposition of commuting real matrices
    (eigenvalues pure imaginary -> weights = imag parts)."""
    iMs = [1j * M for M in Ms]
    rng = np.random.default_rng(0)
    coeffs = rng.normal(size=len(iMs))
    H = np.einsum("j,jab->ab", coeffs, np.array(iMs))
    w, V = np.linalg.eigh(H)
    weights = {}

    def rec(Q):
        d = Q.shape[1]
        if d == 1:
            v = Q[:, 0]
            wt = tuple(round(float(np.vdot(v, Mv @ v).real), 4)
                       for Mv in iMs)
            weights[wt] = weights.get(wt, 0) + 1
            return
        best, bestspread = None, -1.0
        for Mv in iMs:
            P = Q.conj().T @ Mv @ Q
            ev = np.linalg.eigvalsh(P)
            sp = float(ev[-1] - ev[0])
            if sp > bestspread:
                best, bestspread = P, sp
        if bestspread < 1e-5:
            wt = tuple(round(float(np.vdot(Q[:, 0], Mv @ Q[:, 0])
                                   .real), 4) for Mv in iMs)
            weights[wt] = weights.get(wt, 0) + d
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

    i = 0
    while i < n:
        j = i + 1
        while j < n and abs(w[j] - w[i]) < 1e-5:
            j += 1
        rec(V[:, i:j])
        i = j
    return weights


def main():
    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    phis, energies, grads = load_vacua()

    phi = phis[0]
    B, rankJ = sc.stabilizer_algebra(phi, E_np, gens_np)
    kdim = B.shape[0]
    f = structure_constants(B)
    crank, cbasis = centralizer_chain(f, kdim, seed=0)
    Cart = np.einsum("aj,akl->jkl", cbasis, B)
    print(f"vac0 stabilizer dim={kdim} Cartan rank={crank}")

    Ms = adjoint_weights(list(Cart), gens_np)
    # commutativity check
    maxcom = 0.0
    for i in range(len(Ms)):
        for j in range(i + 1, len(Ms)):
            maxcom = max(maxcom, float(np.abs(
                Ms[i] @ Ms[j] - Ms[j] @ Ms[i]).max()))
    print(f"max |[M_i,M_j]| = {maxcom:.2e}")

    wts = joint_weights(Ms, 78)
    zero_w = tuple([0.0] * crank)
    n_zero = wts.get(zero_w, 0)
    nz = {k: v for k, v in wts.items() if any(abs(x) > 1e-4
                                              for x in k)}
    mults = sorted(set(nz.values()))
    print(f"distinct weight spaces: {len(wts)}")
    print(f"zero-weight multiplicity: {n_zero} (expect 6)")
    print(f"nonzero weights: {len(nz)} (expect 72), "
          f"multiplicities present: {mults} (expect [1])")

    # zero-weight subspace should carry the 6 Cartan directions;
    # also verify total = 78
    tot = sum(wts.values())
    print(f"total dims: {tot}")

    out = {
        "vacuum": 0,
        "stabilizer": "SU(3)^3",
        "adjoint_dim": 78,
        "cartan_rank_E6": 6,
        "zero_weight_mult": n_zero,
        "nonzero_weight_count": len(nz),
        "nonzero_multiplicities": mults,
        "total_dim": tot,
        "expected_branching": ("(8,1,1)+(1,8,1)+(1,1,8)"
                               "+(3,3,3)+(3bar,3bar,3bar)"),
        "result": ("VERIFIED" if n_zero == 6 and len(nz) == 72
                   and mults == [1] and tot == 78
                   else "MISMATCH"),
    }
    with open("stage24_adjoint_branching.json", "w") as fo:
        json.dump(out, fo, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
