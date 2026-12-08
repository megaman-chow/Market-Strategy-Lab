"""
Stage 34 - RG consistency of the one-loop vacuum-energy shifts.

Stage 33 showed the vacuum ordering is mu-sensitive with frozen
couplings.  At one loop this is only consistent if the potential
parameters run.  For V_eff = V_tree(g) + V_1loop to be mu-independent:

    sum_a b_a * I_a(vev_k) = C_k / (64 pi^2)     for every vacuum k

where
    b_a   = dg_a / d ln(mu^2)   (one-loop running of the 8 params)
    I_a   = invariant coefficient of param a evaluated at vev_k
    C_k   = sum over positive scalar modes of lambda^2
            (lambda = mass^2 eigenvalues, stage23 spectra)

Derivation: dV_1loop/dln(mu^2) = -(1/64pi^2) * sum lambda^2 = -C_k/(64pi^2).
The tree-level piece contributes sum_a (dg_a/dlnmu^2) * I_a.
Setting the total derivative to zero gives the linear system above.

A has shape (10 vacua, 8 params); solve by least squares and inspect
residuals.  Small residuals => a running of couplings exists that
restores mu-independence (truncation consistent).  Large residuals
=> the scalar-sector-only CW truncation is incomplete (expected:
gauge and fermion loops also contribute to C_k).

Outputs: stage34_rg_consistency.json, stage34_summary.txt
"""
import json
import numpy as np
import torch

import v4_e6_650_projector as proj
import v4_e6_650_hessian as H
import v4_e6_650_invariants as inv_mod

OUT_JSON = 'stage34_rg_consistency.json'
OUT_TXT = 'stage34_summary.txt'

torch.set_default_dtype(torch.float64)

# ---- load vacua ----------------------------------------------------
vacs = []
d184 = np.load('stage184_refined_vacua.npz')
for k in range(9):
    vacs.append(d184[f'phi_cluster{k}'].astype(np.float64))
v9 = np.load('stage20_vacuum9.npz')['phi_cluster9'].astype(np.float64)
vacs.append(v9)
assert all(v.shape == (650,) for v in vacs)

# ---- generators + orthonormal 650 basis ---------------------------
print('[1/4] generators + basis ...')
C, L, R, generators = proj.build_e6_generators()
gens_np = [inv_mod.to_np(T) for T in generators]
basis_mats, basis_vecs, sv = H.build_650_basis(gens_np)
print(f'      basis rank 650, sv_min={sv[649]:.2e}')

# ---- d tensor + torch potential ------------------------------------
print('[2/4] d tensor + potential ...')
d = H.build_d_tensor()
E_t = torch.tensor(basis_mats, dtype=torch.complex128)

PARAMS = ['M2', 'm1', 'm2', 'l1', 'l2', 'l3', 'l4', 'l5']

def unit_eval(phi):
    """Return I_a(phi) for each of the 8 params via linearity."""
    c = torch.tensor(phi, dtype=torch.float64)
    vals = []
    for a in range(8):
        p = [0.0, 0.0, 0.0, [0.0] * 5]
        if a < 3:
            p[a] = 1.0
        else:
            p[3][a - 3] = 1.0
        pot = H.make_torch_potential(d, p)
        vals.append(float(pot(c, E_t).item()))
    return vals

print('[3/4] evaluating invariants at 10 vacua ...')
A = np.zeros((10, 8))
for k, phi in enumerate(vacs):
    A[k] = unit_eval(phi)
    print(f'      vac{k}: ' + ' '.join(f'{x:+.4f}' for x in A[k]))

# ---- CW coefficients ----------------------------------------------
print('[4/4] CW coefficients + least squares ...')
spec = np.load('stage23/stage23_scalar_spectra.npz')
Ck = np.zeros(10)
for k in range(10):
    e = spec[f'eig{k}']
    e = e[np.isfinite(e) & (e > 1e-10)]
    Ck[k] = float(np.sum(e**2))          # sum lambda^2 = sum m^4

rhs = Ck / (64 * np.pi**2)               # target for A @ b

# least squares: A b = rhs
b, res, rank, s = np.linalg.lstsq(A, rhs, rcond=None)
pred = A @ b
resid = rhs - pred
rel_resid = np.abs(resid) / np.maximum(np.abs(rhs), 1e-30)

out = {
    'system': 'A @ b = rhs ; A[k,a]=I_a(vev_k), rhs_k=C_k/(64 pi^2)',
    'params': PARAMS,
    'A_matrix': A.tolist(),
    'rhs': rhs.tolist(),
    'Ck_sum_lambda2': Ck.tolist(),
    'solution_b_dg_dlnmu2': dict(zip(PARAMS, b.tolist())),
    'beta_dg_dlnmu': dict(zip(PARAMS, (2 * b).tolist())),
    'residuals': resid.tolist(),
    'rel_residuals': rel_resid.tolist(),
    'max_rel_residual': float(np.max(rel_resid)),
    'rank_A': int(rank),
    'interpretation': (
        'b_a = dg_a/d ln(mu^2); beta_a = dg_a/d ln(mu) = 2 b_a. '
        'Nonzero residuals mean scalar-sector-only CW cannot be made '
        'mu-independent by potential-parameter running alone; '
        'gauge/fermion loop contributions to C_k are omitted.'),
}
json.dump(out, open(OUT_JSON, 'w'), indent=2)

with open(OUT_TXT, 'w') as f:
    f.write('STAGE 34 - RG CONSISTENCY OF ONE-LOOP SHIFTS\n' + '=' * 55 + '\n')
    f.write('Solve A b = C/(64pi^2) for coupling running b = dg/dln(mu^2).\n\n')
    f.write('params: ' + ', '.join(PARAMS) + '\n\n')
    f.write('solution b (dg/dlnmu^2):\n')
    for p, bv in zip(PARAMS, b):
        f.write(f'  {p:4s} {bv:+.6e}\n')
    f.write(f'\nmax |relative residual| = {np.max(rel_resid):.4f}\n')
    f.write('residuals per vacuum:\n')
    for k in range(10):
        f.write(f'  vac{k}: rhs={rhs[k]:+.4e} pred={pred[k]:+.4e} '
                f'rel={rel_resid[k]:.3f}\n')
print(json.dumps({'max_rel_resid': float(np.max(rel_resid)),
                  'b': dict(zip(PARAMS, b.tolist()))}, indent=2))
