"""
Stage 36 - Fermion one-loop vacuum stability.

Matter benchmark: n_g = 3 generations of Dirac fermions in the E6 27
(complex rep; each generation = one Dirac 27, i.e. 27 + 27bar internal
indices contracted by the Yukawa invariant).  PROVISIONAL assumption.

Fermion mass matrix at a vacuum vev <H> = X_vac (27x27 Hermitian,
reconstructed from the 650 coordinates via the orthonormal basis):

    M_{(i,a),(j,b)} = y * lambda_ij * (X_vac)_{ab}
    => M = y * (lambda (x) X_vac)   [Kronecker product]
    singular values = y * sv(lambda) * |eig(X_vac)|   -> 81 masses

Fermion CW contribution (Dirac, 4 real dof per singular value):

    DV_f = -(4/64 pi^2) sum m^4 [ln(m^2/mu^2) - 3/2]

Yukawa textures (3x3, Frobenius-normalized; y = overall scale):
  T1 diagonal baseline      diag(1, 0.1, 0.01)
  T2 hierarchical           small off-diagonals ~ Cabibbo-like
  T3 texture zeros          block-diagonal with one zero row/col pattern
  T4 non-diagonal mixing    rotation mixing of T1
  T5 perturbed hierarchical T2 + 10% fixed-seed noise

Combined: E_eff = E_cl + DV_scalar + DV_gauge + DV_fermion
 scanned over mu^2 for each (texture, y in {0.5,1,2}).

Deliverables per Stage-36 directive.
"""
import json
import numpy as np
import torch

import v4_e6_650_projector as proj
import v4_e6_650_hessian as H
import v4_e6_650_invariants as inv_mod

torch.set_default_dtype(torch.float64)
NG = 3
Y_SCANS = [0.5, 1.0, 2.0]
MU_N = 25

def textures():
    T = {}
    d = np.diag([1.0, 0.1, 0.01]); T['T1_diagonal'] = d / np.linalg.norm(d)
    h = np.array([[1, .22, .05], [.22, .1, .02], [.05, .02, .01]])
    T['T2_hierarchical'] = h / np.linalg.norm(h)
    z = np.array([[1, .2, 0], [.2, .1, 0], [0, 0, .01]])
    T['T3_texture_zeros'] = z / np.linalg.norm(z)
    th = 0.3
    R = np.array([[np.cos(th), -np.sin(th), 0],
                  [np.sin(th),  np.cos(th), 0], [0, 0, 1]])
    T['T4_mixing'] = R @ d @ R.T / np.linalg.norm(R @ d @ R.T)
    rng = np.random.default_rng(36)
    noise = h * (1 + 0.1 * rng.standard_normal(h.shape))
    noise = (noise + noise.T) / 2
    T['T5_perturbed_hier'] = noise / np.linalg.norm(noise)
    return T

# ---------- load data ----------
print('[1/5] loading vacua, basis, spectra ...')
d184 = np.load('stage184_refined_vacua.npz')
vacs = [d184[f'phi_cluster{k}'].astype(np.float64) for k in range(9)]
vacs.append(np.load('stage20_vacuum9.npz')['phi_cluster9'].astype(np.float64))

C, L, R, gens = proj.build_e6_generators()
gens_np = [inv_mod.to_np(T) for T in gens]
basis_mats, _, _ = H.build_650_basis(gens_np)

spec = np.load('stage23/stage23_scalar_spectra.npz')
POS = {k: spec[f'eig{k}'][np.isfinite(spec[f'eig{k}']) &
               (spec[f'eig{k}'] > 1e-10)] for k in range(10)}
gaug = json.load(open('stage22_gauge_boson_masses.json'))
GM2 = {k: np.array([x for x in gaug[str(k)]['mass_eigs_raw'] if x > 1e-10])
       for k in range(10)}
j184 = json.load(open('stage184_refined_vacua.json'))
E_cl = {e['cluster']: e['energy_refined'] for e in j184}
E_cl[9] = -4.9603127679

# ---------- reconstruct X_vac and fermion mass spectra ----------
print('[2/5] reconstructing X_vac, building mass spectra ...')
TEX = textures()
sv_lam = {name: np.linalg.svd(M, compute_uv=False)
          for name, M in TEX.items()}
X_eig = []          # |eig(X_vac)| per vacuum -> (10,27)
for k, phi in enumerate(vacs):
    X = np.einsum('a,aij->ij', phi, basis_mats)
    assert np.abs(X - X.conj().T).max() < 1e-10
    X_eig.append(np.abs(np.linalg.eigvalsh(X)))
X_eig = np.array(X_eig)

# fermion masses[m] = y * s_j * mu_i  -> store unit-y spectra
# shape (10 vac, 5 tex, 81)
FM = np.zeros((10, len(TEX), NG * 27))
tex_names = list(TEX)
for k in range(10):
    for ti, name in enumerate(tex_names):
        sv = sv_lam[name][:, None] * X_eig[k][None, :]   # (3,27)
        FM[k, ti] = sv.ravel()
np.savez('stage36_fermion_mass_matrices.npz',
         mass_spectra_unit_y=FM, vacuum_indices=np.arange(10),
         texture_names=np.array(tex_names))

# ---------- CW helpers ----------
def cw_scalar(lam2, mu2):
    lam2 = np.asarray(lam2)
    return float(np.sum(lam2**2 * (np.log(lam2 / mu2) - 1.5))
                 / (64 * np.pi**2))

def cw_gauge(m2, mu2):
    m2 = np.asarray(m2)
    return float(3 * np.sum(m2**2 * (np.log(m2 / mu2) - 5.0/6.0))
                 / (64 * np.pi**2))

def cw_fermion(masses, mu2):
    """masses = physical masses (not squared). Dirac dof=4."""
    m2 = masses**2
    m2 = m2[m2 > 1e-14]
    if len(m2) == 0:
        return 0.0
    return float(-4 * np.sum(m2**2 * (np.log(m2 / mu2) - 1.5))
                 / (64 * np.pi**2))

# ---------- mu scan ----------
allm = np.concatenate([POS[k] for k in range(10)] +
                      [GM2[k] for k in range(10) if len(GM2[k])] +
                      [FM.reshape(-1)])
lo, hi = np.percentile(allm, [1, 99])
mus = np.geomspace(lo * 0.5, hi * 2.0, MU_N)

# ---------- combined ranking per (texture, y) ----------
print('[3/5] combined rankings ...')
ranking = {}
for ti, name in enumerate(tex_names):
    for y in Y_SCANS:
        key = f'{name}_y{y}'
        tab = []
        for mu2 in mus:
            E = {}
            for k in range(10):
                E[k] = (E_cl[k]
                        + cw_scalar(POS[k], mu2)
                        + cw_gauge(GM2[k], mu2)
                        + cw_fermion(FM[k, ti] * y, mu2))
            order = sorted(E, key=E.get)
            tab.append({'mu2': float(mu2),
                        'vac0_rank': order.index(0) + 1,
                        'min_vac': order[0],
                        'gap': min(E[k] - E[0] for k in range(1, 10))})
        ranks = [t['vac0_rank'] for t in tab]
        ranking[key] = {'vac0_rank1_count': ranks.count(1),
                        'vac0_ranks': ranks,
                        'worst_gap': min(t['gap'] for t in tab),
                        'table': tab}
        print(f'  {key}: rank1 {ranks.count(1)}/{MU_N}')

# ---------- deliverables ----------
print('[4/5] writing reports ...')

tex_report = {
 'n_g': NG, 'assumption': 'provisional benchmark, not derived',
 'rep': 'Dirac fermion in E6 27 per generation',
 'mass_matrix': 'M = y * lambda (x) X_vac; sv = y*sv(lambda)*|eig(X_vac)|',
 'textures': {n: {'matrix': TEX[n].tolist(),
                  'sv': sv_lam[n].tolist()} for n in tex_names},
 'y_scans': Y_SCANS,
 'conventions': 'Frobenius-normalized textures; y overall Yukawa scale; '
                'Dirac dof=4 per singular value; zero modes excluded',
}
json.dump(tex_report, open('stage36_yukawa_texture_report.json', 'w'),
          indent=2)

ferm_report = {
 'formula': 'DV_f = -(4/64pi^2) Tr[(Mf^dag Mf)^2 (ln(Mf^dag Mf/mu^2)-3/2)]',
 'implementation': 'singular values of M = y*lambda (x) X_vac; '
                   'equivalent to eigenvalues of Mf^dag Mf',
 'dof_convention': '4 real dof per Dirac singular value; Weyl variant '
                   'would use factor 2',
 'zero_mode_handling': 'm^2 < 1e-14 excluded (massless modes give no CW)',
 'mass_spectra_file': 'stage36_fermion_mass_matrices.npz',
}
json.dump(ferm_report, open('stage36_fermion_cw_report.json', 'w'),
          indent=2)

json.dump({'rankings': ranking},
          open('stage36_vacuum_ranking.json', 'w'), indent=2)

rg = {
 'stage34_warning_preserved': 'fitted betas NOT reused; only structure noted',
 'fermion_rg_contributions_needed': [
   'Yukawa beta functions for lambda_ij (n_g^2 couplings)',
   'fermion contribution to scalar anomalous dimensions / vacuum energy',
   'Tr(Mf^dag Mf) terms enter dV/dlnmu^2 with coefficient per vacuum',
 ],
 'per_vacuum_Cf': {},
 'note': 'C_f coefficient = sum m_f^4 per vacuum per texture - computable '
         'from stage36_fermion_mass_matrices.npz if needed',
}
json.dump(rg, open('stage36_rg_contributions.json', 'w'), indent=2)

survivors = {k: v['vac0_rank1_count'] for k, v in ranking.items()}
with open('stage36_summary.txt', 'w') as f:
    f.write('STAGE 36 - FERMION ONE-LOOP VACUUM STABILITY\n' + '=' * 55 + '\n')
    f.write(f'n_g=3 Dirac 27-plets (provisional). 5 Yukawa textures x '
            f'y in {Y_SCANS}.\n\n')
    f.write('vac0 rank-1 count per combo (of 25 mu points):\n')
    for k, v in survivors.items():
        f.write(f'  {k:28s} {v}\n')
    f.write('\nCLASSIFICATION\n')
    f.write('- numerically verified: mass spectra, CW shifts, rankings\n')
    f.write('- conditional on n_g=3 and texture family (not derived)\n')
    f.write('- unresolved: true Yukawa structure, RG-improved potential\n')
print('[5/5] done')
