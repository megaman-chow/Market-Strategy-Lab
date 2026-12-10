"""
Stage 41b - Coupled scalar-gauge RG vacuum tracking.

Gauge sector (stage41a): SU(3)^3, b=+26 per factor (n_g=3 provisional).
  g(mu2) = g0/sqrt(1 - (b g0^2/16pi^2) ln(mu2/mu02))   [mu02=1]

Tracked vacuum positions come from stage39/40 continuation (scalar
betas only) - gauge running does NOT move the stationary points at
this approximation level (gauge contributions to scalar beta
functions are NOT derived -> documented omission). What gauge
running changes is the ENERGY via the gauge-boson CW term with
field-dependent masses computed at each tracked point.

Cases:
  A: benchmark scalar-only reference (mu2=1, stage33-level)
  B: scalar-only RG running           (= stage39/40 V values)
  C: scalar RG + gauge CW, g_X running, g0=1
  D: sensitivity g0 in {0.5,1.5}

Gauge masses: M^2 eigenvalues of (J_k @ C)^T (J_k @ C), C = vac0
stabilizer coeffs (78x24), J_k = orbit matrix at tracked phi.
Physical m^2 = raw * g_X(mu2)^2  (raw units = g=1 convention,
consistent with stage35).

CW gauge: V_g = 3/(64 pi^2) sum m^4 (ln(m^2/mu2) - 5/6)
"""
import json
import numpy as np

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
import v4_e6_650_symmetry_audit as sa
from v4_e6_650_stage22 import gauge_coeffs

B_COEF = 26.0          # per-factor one-loop b (all three identical)
NG = 3

E_np, _ = vs.load_artifacts()
gens_np = vc.load_generators()
phi_vac0 = np.load('stage184_refined_vacua.npz')['phi_cluster0']
C24, _ = gauge_coeffs(phi_vac0, E_np, gens_np)
print('gauge coeff matrix', C24.shape)

def g_run(g0, mu2):
    return g0 / np.sqrt(1.0 - (B_COEF * g0 * g0 / (16 * np.pi**2))
                        * np.log(mu2))

def gauge_m2_raw(phi):
    Jk = sa.orbit_matrix(np.asarray(phi, dtype=float), E_np, gens_np)
    Mk = Jk @ C24
    G = Mk.T @ Mk
    ev = np.linalg.eigvalsh(G)
    return ev[ev > 1e-8]

def cw_gauge(m2, mu2):
    m2 = np.asarray(m2)
    if m2.size == 0:
        return 0.0
    return float(3 * np.sum(m2**2 * (np.log(m2 / mu2) - 5.0/6.0))
                 / (64 * np.pi**2))

# ---------------- load tracking data ----------------
tr39 = json.load(open('stage39_vacuum_tracking.json'))
tr40 = json.load(open('stage40_vacuum_tracking.json'))
beta = tr39['beta']
scales = sorted(set(tr39['mu_grid'] + tr40['mu_grid']),
                key=float)
print('scales:', scales)

# ---------------- case evaluations ----------------
results = {'A_benchmark': {}, 'B_scalar_RG': {},
           'C_gauge_running_g1': {}, 'D_gauge_g05': {},
           'D_gauge_g15': {}}

def get_entry(mu2):
    src = tr39 if f'{mu2}' in tr39['tracking'] else tr40
    return src['tracking'][f'{mu2}']

cache_m2 = {}
for mu2 in scales:
    entries = get_entry(mu2)
    mu2f = float(mu2)
    for g0, case in [(1.0, 'C_gauge_running_g1'),
                     (0.5, 'D_gauge_g05'),
                     (1.5, 'D_gauge_g15')]:
        gx = g_run(g0, mu2f)
        E = {}
        for e in entries:
            k = e['vac']
            if not e.get('converged', False):
                E[k] = np.nan
                continue
            phi = np.array(e['phi'])
            key = (mu2, k)
            if key not in cache_m2:
                cache_m2[key] = gauge_m2_raw(phi)
            dg = cw_gauge(cache_m2[key] * gx * gx, mu2f)
            E[k] = e['V'] + dg
        results[case][mu2] = {
            'g_X': float(gx),
            'energies': {str(k): (None if np.isnan(v) else v)
                         for k, v in E.items()},
            'vac0_rank': (sorted([k for k in E if not np.isnan(E[k])],
                                 key=lambda k: E[k]).index(0) + 1
                          if 0 in E and not np.isnan(E.get(0))
                          else None),
            'min_vac': min((k for k in E if not np.isnan(E[k])),
                           key=lambda k: E[k], default=None),
            'nneg': {str(e['vac']): e.get('n_negative')
                     for e in entries},
        }
    # case B = raw tracking V
    EB = {e['vac']: e['V'] for e in entries if e.get('converged')}
    results['B_scalar_RG'][mu2] = {
        'energies': {str(k): v for k, v in EB.items()},
        'vac0_rank': (sorted(EB, key=EB.get).index(0) + 1
                      if 0 in EB else None),
        'min_vac': min(EB, key=EB.get) if EB else None,
        'nneg': {str(e['vac']): e.get('n_negative')
                 for e in entries},
    }

# case A: benchmark energies (tree, mu2=1)
ent1 = get_entry('1.0')
results['A_benchmark']['1.0'] = {
    'energies': {str(e['vac']): e['V'] for e in ent1},
    'vac0_rank': 1,
    'note': 'tree-level at benchmark couplings (stage39 mu2=1)',
}

# ---------------- summary table ----------------
print('\n=== vacuum-0 rank by case/scale ===')
hdr = 'mu2      ' + ''.join(f'{c[:14]:>16}' for c in results)
print(hdr)
for mu2 in scales:
    row = f'{mu2:<9}'
    for c in results:
        r = results[c].get(mu2, {}).get('vac0_rank', '-')
        row += f'{str(r):>16}'
    print(row)

# lowest-energy branch per case
print('\n=== lowest-energy branch ===')
for c in results:
    line = f'{c:22}'
    for mu2 in scales:
        mv = results[c].get(mu2, {}).get('min_vac', '-')
        line += f' {mv!s:>4}'
    print(line)

# ---------------- outputs ----------------
out_track = {
 'method': 'tracked phi from stage39/40 (scalar RG); gauge CW added '
           'with running g_X(mu2); masses recomputed at each tracked '
           'phi via orbit_matrix @ C24',
 'gauge_beta': B_COEF, 'n_g': NG,
 'g_running': 'g(mu2)=g0/sqrt(1-(b g0^2/16pi^2) ln mu2), mu02=1',
 'cases': results,
 'caveats': [
   'gauge contributions to scalar beta functions NOT derived - '
   'tracked positions are scalar-only (documented omission)',
   'scalar CW term omitted in this comparison (common to B and C; '
   'studied at fixed vacua in stages 33-36)',
   'gauge CW evaluated at scalar-tracked points; true simultaneous '
   'stationarity of V_tree+V_g not solved',
   'raw mass units = g=1 convention (stage22/35 consistent)',
   'b=+26 assumes n_g=3 Dirac 27s; sensitivity to n_g not scanned',
 ],
}
json.dump(out_track, open('stage41_branch_tracking.json', 'w'),
          indent=2)

# running couplings npz
mus = np.array([float(s) for s in scales])
coup = {'mu2': mus}
for g0 in [0.5, 1.0, 1.5]:
    coup[f'gauge_g0_{g0}'] = np.array([g_run(g0, m) for m in mus])
# scalar couplings at each scale (linear running, stage37 betas)
d37 = json.load(open('stage37_beta_functions.json'))
beta_arr = np.array([d37['vacua_plus_random']['beta_trunc'][p]
                     for p in ['M2', 'm1', 'm2', 'l1', 'l2', 'l3',
                               'l4', 'l5']])
g0_arr = np.array([-1.0, 0.5, 1.0, 0.15, 0.2, 0.2, 0.2, 0.15])
lnmu = np.log(mus)
for i, name in enumerate(['M2', 'm1', 'm2', 'l1', 'l2', 'l3',
                          'l4', 'l5']):
    coup[f'scalar_{name}'] = g0_arr[i] + beta_arr[i] * lnmu
coup['scalar_beta'] = beta_arr
np.savez('stage41_running_couplings.npz', **coup)

# running vacua npz: tracked phi per scale/case-B (positions scalar-only)
vac = {}
for mu2 in scales:
    for e in get_entry(mu2):
        vac[f'mu2_{mu2}_vac{e["vac"]}'] = np.array(e['phi'])
        vac[f'mu2_{mu2}_vac{e["vac"]}_nneg'] = np.array(
            [e.get('n_negative', -1)])
np.savez('stage41_running_vacua.npz', **vac)

# hessian stability summary (from tracking diagnostics)
hess = {}
for mu2 in scales:
    hess[mu2] = {str(e['vac']): {
        'n_negative': e.get('n_negative'),
        'min_pos_eig': e.get('min_pos_eig'),
        'converged': e.get('converged'),
        'grad': e.get('grad')} for e in get_entry(mu2)}
json.dump({'note': 'scalar-sector Hessian diagnostics inherited from '
                   'stage39/40 tracking; gauge-CW Hessian not computed',
           'data': hess},
          open('stage41_hessian_stability.json', 'w'), indent=2)

print('\nDONE')
