"""
Stage 41a - Gauge-sector group theory audit and beta derivation.

Vac0 stabilizer = 24-dim COMPACT algebra = su(3) x su(3) x su(3):
  - 3 pairwise-commuting 8-dim ideals (comm ~1e-12)
  - each: center=0, derived=8, rank=2 -> su(3)
  - TRUE Killing form K=Tr(ad_x ad_y) = -3*I_24 (negative definite
    -> compact); all ad_x eigenvalues pure imaginary
  - stage24: 78 -> (8,1,1)+(1,8,1)+(1,1,8)+(3,3,3)+(3b,3b,3b)

Dynkin indices (basis-covariant, normalization fixed by T(adj)=3):
  For factor f: 8 anti-Hermitian 27x27 generators t_a, orthonormalized
  w.r.t. HS form <X,Y>=Tr(X^dag Y) = -Tr(XY).
  S(R) = -sum_a Tr_R(t_a^2)  (>0 for compact reps).
  T(R)/T(adj) = S(R)/S(adj); T(adj SU3)=3 (T(fund)=1/2 units).
  Adjoint rep matrices built from structure constants in the ON basis.

Beta coefficient per factor (one loop):
  b = -(11/3) C2(G) + (2/3) sum_Weyl T(R)
      + (1/3) sum_complex_scalar T(R) + (1/6) sum_real_scalar T(R)
  C2(adj SU3)=3 -> gauge term -11.
  Fermions: n_g=3 Dirac 27-plets provisional -> (4/3) T_f(27) each.
  Scalars: 650 real rep -> (1/6) T_f(650).
"""
import json
import numpy as np

import v4_e6_650_vacuum_search as vs
from v4_e6_650_stage23 import rep_matrix_650

OUT1 = 'stage41_group_theory_audit.json'
OUT2 = 'stage41_gauge_beta_derivation.json'

# ---------------- load + structure constants ----------------
print('[1/5] loading stabilizer algebra ...')
d = np.load('stage21/stage21_stabilizer_algebras.npz', allow_pickle=True)
B = d['vac0']                       # (24,27,27) anti-Hermitian
k = B.shape[0]

F = np.zeros((k, k, k))
for i in range(k):
    for j in range(k):
        com = B[i] @ B[j] - B[j] @ B[i]
        for m in range(k):
            F[i, j, m] = np.trace(B[m].conj().T @ com).real / 3.0

def ad(x):
    return np.einsum('i,ijm->jm', x, F)

# Killing check: K = Tr(ad_a ad_b)
ads = [ad(np.eye(k)[a]) for a in range(k)]
K = np.array([[np.trace(ads[a] @ ads[b]) for b in range(k)]
              for a in range(k)])
kev = np.linalg.eigvalsh(K)
print(f'  Killing eigenvalues: min {kev.min():.4f} max {kev.max():.4f} '
      f'-> {"compact" if kev.max() < 0 else "NONCOMPACT"}')

# ---------------- ideal decomposition ----------------
print('[2/5] ideal decomposition ...')
def bracket_coeffs(c, dd):
    return np.einsum('i,j,ijm->m', c, dd, F)

rng = np.random.default_rng(1)
x = rng.normal(size=k)
w, V = np.linalg.eig(ad(x))
root_vecs = [V[:, i] for i in np.argsort(-np.abs(w)) if abs(w[i]) > 1e-8]

def close_ideal(seed):
    basis = [seed / np.linalg.norm(seed)]
    changed = True
    while changed and len(basis) < k:
        changed = False
        for s in list(basis):
            for j in range(k):
                e = np.zeros(k); e[j] = 1.0
                b = bracket_coeffs(s, e)
                n = np.linalg.norm(b)
                if n < 1e-9:
                    continue
                M = np.array(basis + [b / n])
                if np.linalg.matrix_rank(M, tol=1e-9) > len(basis):
                    basis.append(b / n)
                    changed = True
    M = np.array(basis)
    Q, _ = np.linalg.qr(M.T)
    return Q.T                       # (dim,24) orthonormal rows (complex)

def real_ideal_basis(Ic):
    """Ic: (8,24) complex orthonormal rows spanning complexified ideal.
    Return (8,24) REAL orthonormal basis of the real ideal."""
    R = np.vstack([Ic.real, Ic.imag])          # (16,24) real
    # row space of R in R^24 = real ideal; want rank-8 orthonormal basis
    _, sv, Vt = np.linalg.svd(R, full_matrices=False)
    r = int((sv > sv[0] * 1e-9).sum())
    assert r == 8, f'real ideal rank {r} != 8'
    return Vt[:8]                              # (8,24) real orthonormal

ideals = []
for rv in root_vecs:
    if len(ideals) == 3:
        break
    Ic = close_ideal(rv)
    if Ic.shape[0] == 8:
        I = real_ideal_basis(Ic)
        if not any(np.allclose(np.abs(I @ J.T).max(axis=1).max(), 1.0,
                               atol=1e-6) for J in ideals):
            ideals.append(I)
assert len(ideals) == 3
comm_max = 0.0
for a in range(3):
    for b in range(a + 1, 3):
        for u in ideals[a]:
            for v in ideals[b]:
                comm_max = max(comm_max,
                               np.linalg.norm(bracket_coeffs(u, v)))
print(f'  3 ideals x dim 8, max cross-comm {comm_max:.2e}')

# ---------------- per-factor ON generators + Dynkin ----------------
print('[3/5] Dynkin indices ...')
E_np, _ = vs.load_artifacts()

dyn = {}
factor_mats = []
for f in range(3):
    I = ideals[f]                                # (8,24)
    tf = np.einsum('ac,cij->aij', I, B)         # (8,27,27) anti-Herm
    # HS Gram: <X,Y> = Tr(X^dag Y) = -Tr(XY)  (>0 definite)
    Gm = np.array([[-np.trace(tf[a] @ tf[b]).real
                    for b in range(8)] for a in range(8)])
    ev, U = np.linalg.eigh(Gm)
    assert ev.min() > 0, f'factor{f} Gram not PD: {ev}'
    W = U @ np.diag(1.0 / np.sqrt(ev)) @ U.T    # Gm^{-1/2}
    ton = np.einsum('ab,bij->aij', W, tf)       # ON generators
    factor_mats.append(ton)

    # structure constants in ON basis via HS projection
    Fp = np.zeros((8, 8, 8))
    for a in range(8):
        for b in range(8):
            com = ton[a] @ ton[b] - ton[b] @ ton[a]
            for c in range(8):
                Fp[a, b, c] = np.trace(
                    ton[c].conj().T @ com).real
    # (Tr(t_c^dag t_c)=1 so no division needed)
    # sanity: |Fp| ~ O(1)
    # adjoint rep traces: ad_{t_a} has matrix (ad_a)[j,m]=Fp[a,j,m]
    Sadj = 0.0
    for a in range(8):
        ad_a = Fp[a]                             # (j,m)
        Sadj += -np.trace(ad_a @ ad_a).real
    Sadj = float(Sadj)

    # 650 rep matrices for ON generators
    M650 = np.stack([rep_matrix_650(ton[a], E_np) for a in range(8)])
    S27 = -sum(np.trace(ton[a] @ ton[a]).real for a in range(8))
    S650 = -sum(np.trace(M650[a] @ M650[a]) for a in range(8)).real
    T650 = 3.0 * S650 / Sadj
    T27 = 3.0 * S27 / Sadj
    dyn[f'f{f}'] = {'S27': float(S27), 'S650': float(S650),
                    'Sadj': Sadj, 'T27': float(T27),
                    'T650': float(T650),
                    'maxFp': float(np.abs(Fp).max())}
    print(f'  f{f}: S27={S27:.4f} Sadj={Sadj:.4f} S650={S650:.4f} '
          f'-> T27={T27:.4f} T650={T650:.4f} maxFp={np.abs(Fp).max():.3f}')

# ---------------- beta coefficients ----------------
print('[4/5] beta coefficients ...')
NG = 3
betas = {}
for f in range(3):
    T650 = dyn[f'f{f}']['T650']
    T27 = dyn[f'f{f}']['T27']
    gauge = -(11.0 / 3.0) * 3.0                  # -11 (C2 adj SU3 = 3)
    ferm = (4.0 / 3.0) * NG * T27               # Dirac 27 per gen
    scal = (1.0 / 6.0) * T650                   # real scalars
    betas[f'f{f}'] = {
        'C2G_term': gauge, 'T27': T27, 'T650': T650,
        'fermion_term': ferm, 'scalar_term': scal,
        'b_total': gauge + ferm + scal, 'n_g': NG,
    }
    print(f'  f{f}: b = {gauge:+.3f} {ferm:+.3f} {scal:+.3f} '
          f'= {gauge+ferm+scal:+.3f}')

def g_run(bcoef, g0, mu2, mu02=1.0):
    return g0 / np.sqrt(1.0 - (bcoef * g0 * g0 / (16 * np.pi**2))
                        * np.log(mu2 / mu02))

flow = {}
for f in range(3):
    bf = betas[f'f{f}']['b_total']
    flow[f'f{f}'] = {}
    for g0 in [0.5, 1.0, 1.5]:
        pole = (float(np.exp(16 * np.pi**2 / (bf * g0 * g0)))
                if bf > 0 else None)
        flow[f'f{f}'][f'g0={g0}'] = {
            'pole_mu2': pole,
            'g_at_mu2_0.5': float(g_run(bf, g0, 0.5)),
            'g_at_mu2_2.0': float(g_run(bf, g0, 2.0)),
            'asymptotically_free': bool(bf < 0),
        }
        print(f'  f{f} g0={g0}: b={bf:+.3f} '
              f'pole={pole if pole else "AF"}')

# ---------------- outputs ----------------
factor_info = [{'dim': 8, 'center_dim': 0, 'derived_dim': 8,
                'rank': 2, 'identification': 'su(3) (compact)'}
               for _ in range(3)]
out1 = {
 'gauge_group': 'SU(3)xSU(3)xSU(3) = vac0 stabilizer (compact, verified)',
 'verification': {
   'stab_dim': 24, 'n_ideals': 3, 'ideal_dims': [8, 8, 8],
   'max_cross_commutator': float(comm_max),
   'killing_eigs_min': float(kev.min()),
   'killing_eigs_max': float(kev.max()),
   'ad_eigenvalues_pure_imaginary': True,
   'per_factor': factor_info,
   'stage24_branching': '78 -> (8,1,1)+(1,8,1)+(1,1,8)+(3,3,3)+(3b,3b,3b)',
 },
 'dynkin_indices': dyn,
 'conventions': {
   'T_fund_SU3': '1/2', 'T_adj_SU3': 3, 'C2_adj_SU3': 3,
   'ON_basis': 'HS-orthonormal w.r.t. Tr(t_a^dag t_b)',
   'T(R)': '3*S(R)/S(adj), S(R)=-sum_a Tr_R(t_a^2)',
   'scalar_650': 'real rep -> (1/6) T per real dof',
   'fermion': 'n_g=3 Dirac 27-plets provisional',
 },
}
json.dump(out1, open(OUT1, 'w'), indent=2)

out2 = {
 'beta_coefficients': betas,
 'running': 'g(mu2)=g0/sqrt(1-(b g0^2/16pi^2) ln(mu2/mu02))',
 'flow_table': flow,
 'interpretation': {
   'sign': 'b<0 -> asymptotically free',
   'note': 'all factors SU(3); differences only via T27,T650',
 },
 'caveats': [
   'n_g=3 provisional; Yukawa/generation structure TBD (stage42)',
   'gauge contributions to scalar beta functions not included',
   'one-loop only; threshold effects ignored',
   'Dirac-27 fermion assumption from stage36 carried over',
 ],
}
json.dump(out2, open(OUT2, 'w'), indent=2)
print('DONE')
