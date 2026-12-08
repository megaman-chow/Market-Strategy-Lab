"""
Stage 37 - Derived one-loop beta functions / RG closure test.

Potential-RG equation (scalar sector, one loop, CW scheme):

    sum_a beta_a * I_a(phi) = Tr[ H(phi)^2 ] / (64 pi^2)

where H(phi) = d2V/dphi2 (650x650), I_a the 8 invariant coefficients,
beta_a = dg_a/d ln(mu^2).  This is NOT a fitted running - it is the
derived one-loop RG equation for the effective potential.

Two tests:
  A) VACUA: solve A b = rhs using the 10 known vacua
     (A from stage34 invariants, rhs_k = sum lambda_k^2 /(64pi^2)
      = Tr H_k^2 /(64pi^2)).  Residuals measure whether the beta
     function stays inside the invariant basis at the vacua.
  B) GENERIC POINTS: sample random phi, compute I_a(phi) and
     Tr H(phi)^2 directly, append to the system, re-solve.
     Small residuals => the E6-invariant quartic truncation is
     RG-closed at one loop (a real consistency result).

Outputs: stage37_beta_functions.json, stage37_summary.txt
"""
import json
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_hessian as H
from v4_e6_650_refine import hessian_np

torch.set_default_dtype(torch.float64)
N_RAND = 8
SEED = 37
OUT_JSON = 'stage37_beta_functions.json'
OUT_TXT = 'stage37_summary.txt'

# ---------- artifacts ----------
print('[1/6] loading cached basis/d-tensor ...')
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

# ---------- vacuum rows (reuse stage34 A + stage33 Ck) ----------
print('[2/6] vacuum rows ...')
d34 = json.load(open('stage34_rg_consistency.json'))
A_vac = np.array(d34['A_matrix'])                    # (10,8)
rhs_vac = np.array(d34['rhs'])                       # C_k/(64 pi^2)

# ---------- random generic points ----------
print('[3/6] sampling random field points ...')
rng = np.random.default_rng(SEED)
# scale: match typical vacuum coordinate norm
d184 = np.load('stage184_refined_vacua.npz')
nrm = np.mean([np.linalg.norm(d184[f'phi_cluster{k}']) for k in range(9)])
v9 = np.load('stage20_vacuum9.npz')['phi_cluster9']
nrm = 0.5 * (nrm + np.linalg.norm(v9))
phis = [nrm * rng.standard_normal(650) / np.sqrt(650) * np.sqrt(650)
        for _ in range(N_RAND)]
# simpler: gaussian with per-component scale ~ nrm/sqrt(650)
phis = [rng.standard_normal(650) * (nrm / np.sqrt(650.0))
        for _ in range(N_RAND)]

A_rand = np.zeros((N_RAND, 8))
# Hessian of the FULL benchmark potential (Tr H^2 = physical mass^4 sum)
bench = potential_of([-1.0, 0.5, 1.0, [0.15, 0.2, 0.2, 0.2, 0.15]])

trH_rand = np.zeros(N_RAND)
for i, phi in enumerate(phis):
    print(f'  point {i}: invariants + Hessian ...', flush=True)
    A_rand[i] = invariants_at(phi)
    Hm = hessian_np(lambda x: bench(x, E_t), phi, torch.device('cpu'))
    trH_rand[i] = float(np.sum(Hm**2))          # Tr H^2 = sum lambda^2
    print(f'    TrH^2 = {trH_rand[i]:.6e}', flush=True)

rhs_rand = trH_rand / (64 * np.pi**2)

# ---------- combined solve ----------
print('[4/6] solving systems ...')
A_all = np.vstack([A_vac, A_rand])
rhs_all = np.concatenate([rhs_vac, rhs_rand])

def solve_report(A, rhs, tag):
    b, res, rank, s = np.linalg.lstsq(A, rhs, rcond=None)
    pred = A @ b
    rel = np.abs(rhs - pred) / np.maximum(np.abs(rhs), 1e-30)
    # truncated rank-6 variant
    U, sv, Vt = np.linalg.svd(A, full_matrices=False)
    keep = sv > 1e-4 * sv[0]
    bt = Vt[keep].T @ ((U[:, keep].T @ rhs) / sv[keep])
    relt = np.abs(rhs - A @ bt) / np.maximum(np.abs(rhs), 1e-30)
    return {'tag': tag, 'n_eq': A.shape[0],
            'beta_full': dict(zip(PARAMS8, b.tolist())),
            'max_rel_resid_full': float(np.max(rel)),
            'rel_resids_full': rel.tolist(),
            'effective_rank': int(keep.sum()),
            'beta_trunc': dict(zip(PARAMS8, bt.tolist())),
            'max_rel_resid_trunc': float(np.max(relt)),
            'singular_values': sv.tolist()}

rep_vac = solve_report(A_vac, rhs_vac, 'vacua_only')
rep_all = solve_report(A_all, rhs_all, 'vacua_plus_random')

# ---------- interpretation ----------
out = {
 'derived_system': 'sum_a beta_a I_a(phi) = Tr H(phi)^2/(64 pi^2), '
                   'beta_a = dg_a/d ln(mu^2), CW scheme',
 'coefficient_note': 'Tr H^2 = sum lambda^2 over ALL 650 modes; at vacua '
                     'zero modes contribute 0 (consistent with massless CW)',
 'vacua': rep_vac,
 'vacua_plus_random': rep_all,
 'random_points': {'n': N_RAND, 'scale': float(nrm / np.sqrt(650)),
                   'TrH2': trH_rand.tolist(),
                   'A_rows': A_rand.tolist(),
                   'rhs': rhs_rand.tolist()},
 'caveats': [
   'potential-RG/CW scheme beta functions; MS-bar scheme may differ',
   'scalar sector only - gauge/fermion contributions to beta_V omitted',
   'invariant basis completeness assumed (I2,I3a,I3b,I4a-e)',
   'TrH^2 evaluated with benchmark parameters'],
}
json.dump(out, open(OUT_JSON, 'w'), indent=2)

with open(OUT_TXT, 'w') as f:
    f.write('STAGE 37 - DERIVED ONE-LOOP BETA FUNCTIONS\n' + '=' * 55 + '\n')
    f.write('System: A beta = TrH^2/(64pi^2)  [potential RG, CW scheme]\n\n')
    for rep in (rep_vac, rep_all):
        f.write(f"{rep['tag']}: n_eq={rep['n_eq']} rank={rep['effective_rank']}\n")
        f.write(f"  max rel resid (trunc) = {rep['max_rel_resid_trunc']:.3e}\n")
        f.write('  beta (trunc): ' +
                ' '.join(f'{p}={rep["beta_trunc"][p]:+.4f}'
                         for p in PARAMS8) + '\n\n')
    f.write('See stage37_beta_functions.json\n')
print(json.dumps({'vac': rep_vac['max_rel_resid_trunc'],
                  'all': rep_all['max_rel_resid_trunc']}, indent=2))
