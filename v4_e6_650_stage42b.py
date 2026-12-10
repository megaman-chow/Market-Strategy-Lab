"""
Stage 42b - Fermion contribution to scalar beta functions.

Yukawa structure (unique, stage32):  M^{ij} = lambda_ij * X_H
where X_H = sum_a h_a E_a is the 650-plet vev as a 27x27 Hermitian
matrix (650 subset of End(C^27) = 1+78+650, verified: E_a Hermitian,
traceless, orthogonal to I and the 78 adjoint gens).

For n_g generations with texture Lambda:
  M_full = Lambda (x) X_H          (Kronecker)
  M^dag M = (Lambda^dag Lambda) (x) X_H^2
  Tr[(M^dag M)^2] = Tr[(Lambda^dag Lambda)^2] * Tr[X_H^4]

Fermion one-loop contribution to the potential RG equation:
  beta_V |= - n_eff * Tr[X(phi)^4] / (64 pi^2)
  n_eff = Tr[(Lambda^dag Lambda)^2]  (Dirac; Weyl = half)
         = y^4 * Tr[(lambda^dag lambda)^2] for Lambda = y*lambda.

Also Tr[(M^dag M)] = Tr[Lam^dag Lam] Tr[X^2] -> mass^2 beta only.

Closure test (mirrors stage37): does Tr[X(phi)^4] lie in the span of
the 8 E6 invariants {I2,I3a,I3b,I4a..e} at generic field points?
Tr X^4 is quartic -> only l1..l5 columns can contribute; nonzero
residual => missing quartic invariants.

Outputs: stage42_fermion_scalar_betas.json,
         stage42_yukawa_tensor_audit.json
"""
import json
import numpy as np
import torch

import v4_e6_650_hessian as H
import v4_e6_650_vacuum_search as vs

SEED = 42
N_RAND = 8

torch.set_default_dtype(torch.float64)
E_np, d_np = vs.load_artifacts()
E_t = torch.tensor(E_np, dtype=torch.complex128)
d = H.build_d_tensor()

PARAMS8 = ['M2', 'm1', 'm2', 'l1', 'l2', 'l3', 'l4', 'l5']

def potential_of(params):
    return H.make_torch_potential(d, params)

def unit_params(a):
    p = [0.0, 0.0, 0.0, [0.0] * 5]
    if a < 3:
        p[a] = 1.0
    else:
        p[3][a - 3] = 1.0
    return p

UNIT_POTS = [potential_of(unit_params(a)) for a in range(8)]

def invariants_at(phi):
    c = torch.tensor(phi, dtype=torch.float64)
    return np.array([float(p(c, E_t).item()) for p in UNIT_POTS])

def trXn(phi, n):
    """Tr[X(phi)^n], X = sum_a phi_a E_a (27x27)."""
    X = np.einsum('a,aij->ij', np.asarray(phi, dtype=float), E_np)
    R = np.eye(27, dtype=complex)
    Xp = X
    nn = n
    while nn:
        if nn & 1:
            R = R @ Xp
        Xp = Xp @ Xp
        nn >>= 1
    return float(np.trace(R).real)

# ---------- vacuum rows ----------
print('[1/4] vacuum TrX2, TrX4 ...')
d184 = np.load('stage184_refined_vacua.npz')
vacs = [d184[f'phi_cluster{k}'] for k in range(9)]
vacs.append(np.load('stage20_vacuum9.npz')['phi_cluster9'])
tr2_v, tr4_v, A_v = [], [], []
for k, phi in enumerate(vacs):
    t2 = trXn(phi, 2)
    t4 = trXn(phi, 4)
    tr2_v.append(t2); tr4_v.append(t4)
    A_v.append(invariants_at(phi))
    print(f'  vac{k}: TrX2={t2:.4f} TrX4={t4:.4f} |I2={A_v[-1][0]:.4f}')
A_v = np.array(A_v)

# ---------- generic points ----------
print('[2/4] generic points ...')
rng = np.random.default_rng(SEED)
nrm = np.mean([np.linalg.norm(d184[f'phi_cluster{k}'])
               for k in range(9)])
phis = [rng.standard_normal(650) * (nrm / np.sqrt(650.0))
        for _ in range(N_RAND)]
tr2_r, tr4_r, A_r = [], [], []
for i, phi in enumerate(phis):
    tr2_r.append(trXn(phi, 2))
    tr4_r.append(trXn(phi, 4))
    A_r.append(invariants_at(phi))
    print(f'  pt{i}: TrX2={tr2_r[-1]:.4f} TrX4={tr4_r[-1]:.4f}')

A_all = np.vstack([A_v, np.array(A_r)])
tr2_all = np.array(tr2_v + tr2_r)
tr4_all = np.array(tr4_v + tr4_r)

def closure_report(y, tag):
    """Solve A_all beta = y; report residual + effective rank."""
    # scale columns for conditioning
    As = A_all / np.maximum(np.abs(A_all).max(axis=0), 1e-30)
    beta, res, rank, sv = np.linalg.lstsq(As, y, rcond=None)
    pred = As @ beta
    relres = np.linalg.norm(y - pred) / max(np.linalg.norm(y), 1e-30)
    print(f'  {tag}: relres={relres:.3e} rank={rank} '
          f'beta={np.round(beta,4)}')
    return {'relres': float(relres), 'rank': int(rank),
            'beta_scaled': beta.tolist()}

print('[3/4] closure tests ...')
# Tr X^2 should equal I2 exactly (I2 = Tr X^2 up to normalization)
rep2 = closure_report(tr2_all / (64 * np.pi**2), 'TrX2 -> rhs')
rep4 = closure_report(tr4_all / (64 * np.pi**2), 'TrX4 -> rhs')

# restricted test: quartic only (columns 3..7)
Aq = A_all[:, 3:]
Asq = Aq / np.maximum(np.abs(Aq).max(axis=0), 1e-30)
betaq, _, rankq, _ = np.linalg.lstsq(Asq, tr4_all, rcond=None)
relresq = np.linalg.norm(tr4_all - Asq @ betaq) / np.linalg.norm(tr4_all)
print(f'  TrX4 quartic-only: relres={relresq:.3e} rank={rankq}')

# compare TrX2 vs I2 column directly
ratio = tr2_all / np.where(np.abs(A_all[:, 0]) > 1e-12,
                          A_all[:, 0], np.nan)
print(f'  TrX2/I2 ratio: mean={np.nanmean(ratio):.6f} '
      f'std={np.nanstd(ratio):.3e}')

out = {
 'yukawa_structure': {
   'unique_singlet': 'psi_bar_i H psi_j, H in 650 (stage32)',
   'mass_matrix': 'M^{ij} = lambda_ij * X_H, X_H = sum_a h_a E_a '
                  '(27x27 Hermitian)',
   'E_a_verification': 'Hermitian, traceless, orthogonal to I and '
                       '78 adjoint gens -> span 650 subset of End(27)',
   'factorization': 'Tr[(M^dag M)^2] = Tr[(Lam^dag Lam)^2] Tr[X^4] - '
                    'the stage36 factorized form IS the correct '
                    'structure, not an ansatz',
 },
 'closure_tests': {
   'TrX2_vs_I2': {'ratio_mean': float(np.nanmean(ratio)),
                  'ratio_std': float(np.nanstd(ratio))},
   'TrX2_full8': rep2,
   'TrX4_full8': rep4,
   'TrX4_quartic_only': {'relres': float(relresq),
                         'rank': int(rankq),
                         'beta_quartic': betaq.tolist()},
 },
 'interpretation': {
   'fermion_mass_beta': 'Tr[(M^dag M)] ~ Tr[X^2] -> contributes to '
                        'mass^2 (I2) beta only',
   'fermion_quartic_beta': 'Tr[(M^dag M)^2] ~ Tr[X^4] -> quartic '
                           'betas; closes iff TrX4 in invariant span',
   'no_cubic_from_fermions': 'M^dag M is quadratic in X -> only '
                             'even invariants I2, I4-type',
 },
 'caveats': [
   'overall n_eff = Tr[(Lambda^dag Lambda)^2] depends on n_g and '
   'texture - not fixed by V4',
   'CW-scheme beta coefficients; MS-bar may differ by finite terms',
   'Dirac vs Weyl changes n_eff by factor 2',
 ],
}
json.dump(out, open('stage42_yukawa_tensor_audit.json', 'w'), indent=2)
json.dump(out['closure_tests'],
          open('stage42_fermion_scalar_betas.json', 'w'), indent=2)
print('DONE')
