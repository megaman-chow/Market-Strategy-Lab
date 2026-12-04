#!/usr/bin/env python3
"""Stage 21 audit: explicit simple-ideal decomposition of the
semisimple stabilizer algebras (vacua 0,1,2).

Method: complexify the stabilizer algebra (coeff space C^k).
For a regular Cartan element h, ad_h is diagonalizable with
imaginary eigenvalues i*w_alpha.  Joint eigenvectors = root
vectors.  Bracket-connected clusters of nonzero roots = simple
factors; each factor's Cartan subalgebra is extracted and the
ideal dimension verified.
"""
import json
import numpy as np

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_stabilizer_classify as sc
from v4_e6_650_stage21 import structure_constants, bracket
from v4_e6_650_stage21_weights import centralizer_chain, load_vacua


def ad_u(u, f):
    """Complexified adjoint: (ad_u)_{m,b} = sum_i u_i f[i,b,m]."""
    return np.einsum("i,ibm->mb", u, f).astype(np.complex128)


def root_decomposition(f, k, cbasis, crank, seed=0):
    """Return (roots, zero_basis):
    roots = list of dicts {vec (complex k), weight (crank,)}
    zero_basis = orthonormal basis (k x crank) of Cartan.
    """
    rng = np.random.default_rng(seed)
    # regular Cartan element
    x = rng.normal(size=crank)
    h = cbasis @ x
    H = ad_u(h, f)
    w, V = np.linalg.eig(H)          # w = i*weight (imag)
    # weights = imag parts
    wt = w.imag
    # group eigenvalues by weight (tol)
    order = np.argsort(wt)
    groups = []
    i = 0
    ws = wt[order]
    while i < k:
        j = i + 1
        while j < k and abs(ws[j] - ws[i]) < 1e-5:
            j += 1
        groups.append((order[i:j], ws[i]))
        i = j

    # refine degenerate groups with remaining Cartan elements
    roots = []
    zero_vecs = []

    def refine(idx, Q, depth):
        """Q: k x d matrix whose columns span a joint
        eigenspace candidate; idx = Cartan element index to
        split with next."""
        d = Q.shape[1]
        if d == 1 or depth >= crank:
            v = Q[:, 0] if d == 1 else None
            if d == 1:
                # weight from all Cartan ads
                wtv = np.array([
                    np.vdot(Q[:, 0],
                            ad_u(cbasis[:, j], f) @ Q[:, 0])
                    .imag for j in range(crank)])
                roots.append({"vec": Q[:, 0], "weight": wtv})
            else:
                zero_vecs.extend([Q[:, a] for a in range(d)])
            return
        # split with Cartan element `depth` projected to subspace
        C = ad_u(cbasis[:, depth], f)
        M = Q.conj().T @ C @ Q         # d x d, eigenvalues i*w
        w2, U = np.linalg.eig(M)
        # group by imag eigenvalue
        w2i = w2.imag
        ord2 = np.argsort(w2i)
        i = 0
        while i < d:
            j = i + 1
            while j < d and abs(w2i[ord2[j]] - w2i[ord2[i]]) < 1e-5:
                j += 1
            cols = ord2[i:j]
            Qg = Q @ U[:, cols]
            qg, _ = np.linalg.qr(Qg)
            refine(None, qg, depth + 1)
            i = j

    for idxs, w0 in groups:
        Q = V[:, idxs]
        # is this the zero-weight space? check weight magnitude
        if abs(w0) < 1e-5:
            # Cartan subalgebra: dim should equal crank
            for a in range(Q.shape[1]):
                zero_vecs.append(Q[:, a])
        else:
            refine(idxs, Q, 0)

    # weights for refined roots: recompute properly
    for r in roots:
        v = r["vec"]
        r["weight"] = np.array([
            np.vdot(v, ad_u(cbasis[:, j], f) @ v).imag
            for j in range(crank)])
    return roots, zero_vecs


def bracket_vec(u, v, f):
    return np.einsum("i,j,ijm->m", u, v, f)


def decompose(f, k, cbasis, crank, seed=0):
    roots, zeros = root_decomposition(f, k, cbasis, crank, seed)
    nr = len(roots)
    # nonzero roots only
    nz = [r for r in roots
          if np.linalg.norm(r["weight"]) > 1e-4]
    # graph: alpha ~ beta iff bracket != 0
    parent = list(range(len(nz)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    W = np.array([r["weight"] for r in nz])
    for a in range(len(nz)):
        for b in range(a + 1, len(nz)):
            br = bracket_vec(nz[a]["vec"], nz[b]["vec"], f)
            if np.linalg.norm(br) > 1e-6:
                union(a, b)

    clusters = {}
    for a in range(len(nz)):
        clusters.setdefault(find(a), []).append(a)

    ideals = []
    for comp in clusters.values():
        # factor Cartan dim = rank of this cluster's weight
        # matrix (weights of roots in one simple factor span
        # exactly the factor's Cartan dual, dim = factor rank)
        Wc = W[comp]
        if len(comp):
            sv = np.linalg.svd(Wc, compute_uv=False)
            tol = max(sv[0] * 1e-8, 1e-10)
            cart_dim = int((sv > tol).sum())
        else:
            cart_dim = 0
        ideal_dim = len(comp) + cart_dim
        ideals.append({
            "n_roots": len(comp),
            "cartan_dim": int(cart_dim),
            "ideal_dim": int(ideal_dim),
            "root_weights": W[comp].tolist(),
        })
    # center = Cartan elements acting trivially on all roots
    if len(nz):
        sv = np.linalg.svd(W, compute_uv=False)
        tol = max(sv[0] * 1e-8, 1e-10)
        w_rank = int((sv > tol).sum())
    else:
        w_rank = 0
    leftover = crank - w_rank
    return {"n_roots": nr, "clusters": ideals,
            "cartan_dim": crank, "center_dim": int(leftover)}


def main():
    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    phis, energies, grads = load_vacua()
    out = {}
    for k in [0, 1, 2]:
        phi = phis[k]
        B, rankJ = sc.stabilizer_algebra(phi, E_np, gens_np)
        kdim = B.shape[0]
        f = structure_constants(B)
        crank, cbasis = centralizer_chain(f, kdim, seed=k)
        print(f"\n=== vacuum {k}: stab dim {kdim}, "
              f"Cartan rank {crank} ===", flush=True)
        res = decompose(f, kdim, cbasis, crank, seed=k)
        out[str(k)] = res
        print(f"  nonzero roots: {res['n_roots']}")
        for i, cl in enumerate(res["clusters"]):
            print(f"  ideal {i}: roots={cl['n_roots']} "
                  f"cartan={cl['cartan_dim']} "
                  f"dim={cl['ideal_dim']}")
        print(f"  leftover (center) dim: {res['center_dim']}")
    with open("stage21/stage21_ideal_decomposition.json",
              "w") as fo:
        json.dump(out, fo, indent=2)
    print("\nsaved stage21/stage21_ideal_decomposition.json")


if __name__ == "__main__":
    main()
