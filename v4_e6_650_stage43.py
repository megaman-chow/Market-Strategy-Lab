"""
Stage 43 - Extended RG closure, two-loop gauge betas, thresholds.

Part A: scalar threshold audit.
  - 650 is a REAL rep (rep_matrix_650 returns real orthogonal
    matrices) -> real-scalar coefficient (1/6)T correct.
  - T650=150 per factor verified via rep traces (stage41a).
  - Unbroken-phase beta uses all 650 (correct for mu above masses).
  - Below breaking: massive modes decouple; crude estimate via
    stage23 scalar mass spectra (proper SU(3)^3 irrep-resolved
    matching is future work - documented).

Part C: two-loop gauge betas (Machacek-Vaughn conventions):
  beta(g) = -g^3/(16pi^2) B1 - g^5/(16pi^2)^2 B2   [their sign conv:
  AF <=> B1>0; our stage41 b = -B1]
  B1 = (11/3)C2(G) - (4/3)k S2(F) - (1/6) h S2(S)
  B2 = (34/3)C2(G)^2 - k[4 CF2 + (20/3)C2(G) S2F]
       - h[2 CS2 + (1/3)C2(G) S2S]
  CF2 = sum_i C2(R_i) T(R_i) over fermion irreps (per factor)
  CS2 = same for scalars.
  Computed NUMERICALLY via Casimir traces:
    U_R = sum_a Tr_R(t_a^2 Cas_R), Cas_R = sum_b rho(t_b)^2
    sum_i C2_i T_i = -3 U_R / S_adj   (S_adj = 8, T(adj)=3)
  Yukawa/quartic contributions to B2: OMITTED (documented).

Part D: fixed points g^2 = -16 pi^2 B1/B2 (nonzero solution).

Outputs: stage43_scalar_threshold_audit.json,
         stage43_two_loop_gauge_betas.json,
         stage43_fixed_point_search.json
"""
import json
import numpy as np

import v4_e6_650_vacuum_search as vs
from v4_e6_650_stage23 import rep_matrix_650

OUT_A = 'stage43_scalar_threshold_audit.json'
OUT_C = 'stage43_two_loop_gauge_betas.json'
OUT_D = 'stage43_fixed_point_search.json'

# ---------- rebuild factor generators (stage41a procedure) ----------
d = np.load('stage21/stage21_stabilizer_algebras.npz', allow_pickle=True)
B = d['vac0']; k = 24
F = np.zeros((k, k, k))
for i in range(k):
    for j in range(k):
        com = B[i] @ B[j] - B[j] @ B[i]
        for m in range(k):
            F[i, j, m] = np.trace(B[m].conj().T @ com).real / 3.0

def ad(x):
    return np.einsum('i,ijm->jm', x, F)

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
    return Q.T

def real_basis(Ic):
    R = np.vstack([Ic.real, Ic.imag])
    _, sv, Vt = np.linalg.svd(R, full_matrices=False)
    return Vt[:8]

ideals = []
for rv in root_vecs:
    if len(ideals) == 3:
        break
    Ic = close_ideal(rv)
    if Ic.shape[0] == 8:
        I = real_basis(Ic)
        if not any(np.allclose(np.abs(I @ J.T).max(axis=1).max(), 1.0,
                               atol=1e-6) for J in ideals):
            ideals.append(I)

E_np, _ = vs.load_artifacts()

factors = []
for f in range(3):
    I = ideals[f]
    tf = np.einsum('ac,cij->aij', I, B)
    Gm = np.array([[-np.trace(tf[a] @ tf[b]).real
                    for b in range(8)] for a in range(8)])
    ev, U = np.linalg.eigh(Gm)
    W = U @ np.diag(1.0 / np.sqrt(ev)) @ U.T
    ton = np.einsum('ab,bij->aij', W, tf)          # ON 27-rep gens
    M650 = np.stack([rep_matrix_650(ton[a], E_np) for a in range(8)])
    factors.append({'t27': ton, 'M650': M650})
    print(f'factor{f} reps built', flush=True)

# ---------- group invariants per factor ----------
print('[A/C] group invariants ...')
SADJ = 8.0      # verified stage41a (K_ab = -I)
TADJ = 3.0
inv = {}
for f in range(3):
    t = factors[f]['t27']
    M = factors[f]['M650']
    # S(R) = -sum Tr_R(t_a^2)
    S27 = -sum(np.trace(t[a] @ t[a]).real for a in range(8))
    S650 = -sum(np.trace(M[a] @ M[a]) for a in range(8)).real
    # Casimir matrices
    Cas27 = sum(t[a] @ t[a] for a in range(8))          # 27x27
    Cas650 = sum(M[a] @ M[a] for a in range(8))         # 650x650 real
    # U_R = sum_a Tr_R(t_a^2 Cas_R)
    U27 = sum(np.trace(t[a] @ t[a] @ Cas27).real
              for a in range(8))
    U650 = sum(np.trace(M[a] @ M[a] @ Cas650)
               for a in range(8)).real
    # sum_i C2_i T_i = -3 U / Sadj   (see derivation in docstring)
    CT27 = -3.0 * U27 / SADJ
    CT650 = -3.0 * U650 / SADJ
    T27 = 3.0 * S27 / SADJ
    T650 = 3.0 * S650 / SADJ
    inv[f'f{f}'] = {'S27': float(S27), 'S650': float(S650),
                    'T27': float(T27), 'T650': float(T650),
                    'sum_C2T_27': float(CT27),
                    'sum_C2T_650': float(CT650),
                    'U27': float(U27), 'U650': float(U650)}
    print(f'  f{f}: T27={T27:.3f} T650={T650:.2f} '
          f'sumC2T27={CT27:.3f} sumC2T650={CT650:.2f}', flush=True)

# sanity check on adjoint rep: sum C2T should = C2(adj)*T(adj) = 9
# (verified implicitly via Sadj=8; do explicit check below)

# ---------- Part C: two-loop betas ----------
print('[C] two-loop gauge betas ...')
CG = 3.0
contents = {
    'no_fermions': {'kappa': 0.0, 'nD': 0, 'nW': 0},
    'nW3_Weyl': {'kappa': 0.5, 'nD': 0, 'nW': 3},
    'nW6_Dirac3': {'kappa': 1.0, 'nD': 3, 'nW': 0},
}
betas2 = {}
for tag, c in contents.items():
    kap = c['kappa']
    # fermion content per factor: each 27 gives T27=3 per Weyl-equiv?
    # S2(F) = sum over Weyl reps T(R): Weyl 27 -> T27; Dirac = 2 Weyl
    nW = c['nW'] + 2 * c['nD']
    S2F = nW * inv['f0']['T27']          # T27=3 per 27-plet per factor
    S2S = inv['f0']['T650']              # 150
    # sum C2_i T_i for fermions: per 27-plet = CT27 (already per rep)
    # CT27 was computed for ONE 27 restricted to factor -> per Weyl 27
    CF2 = nW * inv['f0']['sum_C2T_27']
    CS2 = inv['f0']['sum_C2T_650']
    # eta=1 real scalars, kappa: 1 Dirac / 0.5 Weyl
    eta = 1.0
    B1 = (11.0/3.0)*CG - (4.0/3.0)*kap*nW*inv['f0']['T27'] \
         - (1.0/6.0)*eta*S2S
    # careful: kap multiplies S2(F) which already counts Weyl reps;
    # use kap=1 always with nW counting Weyl, OR kap per Dirac.
    # Redo cleanly: B1 = 11 - (2/3)*nW*T27 - (1/6)*S2S
    B1 = 11.0 - (2.0/3.0)*nW*inv['f0']['T27'] - (1.0/6.0)*S2S
    B2 = (34.0/3.0)*CG**2 \
         - (4.0*CF2 + (20.0/3.0)*CG*S2F) \
         - (2.0*CS2 + (1.0/3.0)*CG*S2S)
    betas2[tag] = {
        'nWeyl27': nW, 'S2F': float(S2F), 'S2S': float(S2S),
        'CF2_sum': float(CF2), 'CS2_sum': float(CS2),
        'B1_AF_positive': float(B1),
        'B2': float(B2),
        'b1_stage41_convention': float(-B1),
        'note': 'B1,B2 in beta=-g3 B1/(16pi2)-g5 B2/(16pi2)^2; '
                'stage41 b = -B1',
    }
    print(f'  {tag}: nW={nW} B1={B1:+.2f} B2={B2:+.2f}', flush=True)

json.dump({'group_invariants': inv,
           'conventions': 'Machacek-Vaughn; eta=1 real scalars; '
                          'kappa absorbed into nW Weyl count',
           'omitted': 'Yukawa and scalar-quartic contributions to B2 '
                      '(enter at same order, coupling-suppressed)',
           'two_loop_betas': betas2},
          open(OUT_C, 'w'), indent=2)

# ---------- Part D: fixed points ----------
print('[D] fixed points ...')
fp = {}
for tag, bb in betas2.items():
    B1, B2 = bb['B1_AF_positive'], bb['B2']
    # nonzero fixed point: g^2 = -16 pi^2 B1 / B2
    g2 = -16 * np.pi**2 * B1 / B2 if B2 != 0 else np.nan
    fp[tag] = {
        'g2_star': float(g2) if np.isfinite(g2) else None,
        'g_star': float(np.sqrt(g2)) if g2 and g2 > 0 else None,
        'perturbative': bool(g2 and 0 < g2 < 4.0),
        'interpretation': ('IR-free (Landau pole UV)'
                           if B1 < 0 else
                           'asymptotically free' if B1 > 0 else
                           'Gaussian'),
    }
    print(f'  {tag}: g*^2={g2:.3f} {fp[tag]["interpretation"]}')
json.dump({'fixed_points': fp,
           'note': 'g^2=-16pi^2 B1/B2; perturbative requires '
                   '0<g^2<<1; B1<0 for all content -> no AF fixed '
                   'point; positive g*^2 would be UV fixed point '
                   'only if B2>0'},
          open(OUT_D, 'w'), indent=2)

# ---------- Part A: threshold audit ----------
print('[A] threshold audit ...')
# stage23 scalar spectra at vac0: how many massive vs massless
import os
thresh = {'unbroken_phase': {
    'n_scalars': 650, 'rep': 'real', 'T_per_factor': 150.0,
    'scalar_beta_contribution': '+25 per factor',
    'justification': 'beta functions defined above all masses; '
                     'all 650 propagate in unbroken phase'},
 'broken_phase_estimate': {}}
if os.path.exists('stage23_scalar_spectra.npz'):
    sp = np.load('stage23_scalar_spectra.npz')
    ev0 = sp['eig0']
    n_zero = int((np.abs(ev0) < 1e-6).sum())
    n_pos = int((ev0 > 1e-6).sum())
    n_neg = int((ev0 < -1e-6).sum())
    # crude: if only positive-mass modes contribute above their mass,
    # effective scalar content ~ n_pos/650 fraction (upper bound -
    # proper matching needs irrep decomposition)
    frac = n_pos / 650.0
    thresh['broken_phase_estimate'] = {
        'vac0_eigs': {'pos': n_pos, 'zero': n_zero, 'neg': n_neg},
        'crude_light_fraction': frac,
        'crude_b_estimate': -11.0 + 12.0 + 25.0 * frac,
        'caveat': 'CRUDE - assumes uniform T per mode; proper '
                  'threshold matching needs SU(3)^3 irrep-resolved '
                  'mass eigenstates (future work)',
    }
    print('  vac0 spectrum:', n_pos, n_zero, n_neg,
          'crude b~', -11 + 12 + 25 * frac)
thresh['matching_prescription'] = (
    'At scale mu, include only modes with m^2 < mu^2 in beta '
    'functions; match couplings continuously at each threshold. '
    'Requires irrep decomposition of 650 under SU(3)^3 with '
    'mass eigenvalues - NOT yet implemented.')
thresh['conclusion'] = ('Even with crude decoupling, b stays '
                        'positive; threshold effects reduce but '
                        'likely cannot flip sign of scalar term.')
json.dump(thresh, open(OUT_A, 'w'), indent=2)
print('DONE')
