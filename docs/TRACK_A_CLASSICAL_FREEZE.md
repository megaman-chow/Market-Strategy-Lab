# TRACK A — CLASSICAL BASELINE FREEZE

**Frozen at commit:** `d0267dba34b6b27e4cf10f4b87fb0ab38236ef9b` (`main`)
**Date:** classical-model completion checkpoint
**Scope:** E6 650-dimensional scalar sector + E6-to-V4 gauge bridge (Stages 16–31)

---

## 1. Canonical equation (immutable)

```
Z = ∫ D(Fields) exp[i ∫ d⁴x √−g  L_V4]

L_V4 = R − F_μνF^μν − G_μνG^μν − W_μνW^μν
       + Σ_i ψ̄_i D ψ_i
       + D_μH† D^μH
       − V(H)
       − λ_ij ψ̄_i H ψ_j
```

Coefficients, signs, field content and terms are unchanged. All E6 extension
material lives in separate stage artifacts; nothing above was modified.

## 2. Established classical results

### Scalar sector (650-dimensional E6-invariant potential)
- 10 numerically identified stationary orbits (vacua 0–9), all local minima
  (index 0, 0 negative eigenvalues each).
- Full 650×650 Hessians computed for all 10 (`stage23_hessians.npz`).
- Stabilizer algebras classified and ideal-decomposed (Stages 21/23):
  vac0 = SU(3)³, vac1 = SU(2)×SU(3), vac2 = SU(2)×U(1)³,
  vac3/vac9 = inequivalent U(1)⁴ embeddings, vac4 = U(1)⁵,
  vac5 = U(1)², vac6/7/8 = U(1).
- Goldstone counting exact: orbit dim = 78 − dim(stabilizer) = Hessian nullity.
- Vacuum 0 reproduces the BBS trinification spectrum exactly
  (benchmark masses/multiplicities matched, Stage 23).

### E6-to-V4 bridge (Stages 24–30)
- F/G/W have no prior definitions; three independent SU(3) adjoint sectors is
  the consistent reading (candidate-1, conditional on user confirmation).
- E6 adjoint branching verified: 78 → (8,1,1)+(1,8,1)+(1,1,8)+(3,3,3)+(3̄,3̄,3̄).
- 27-plet branching verified: 27 → (3,3,1)+(3̄,1,3)+(1,3̄,3̄).
- SU(3)³ anomaly cancellation verified numerically (Stage 25).
- Yukawa singlet verified: 650 ∈ 27⊗27̄.
- Three su(3) ideals commute: true direct product (max bracket 1.1e-14).
- Kinetic normalization: basis satisfies 2Tr(E_aE_b)=δ_ab to ~2e-15.

### Gauge-boson masses (Stage 22)
- vac0: all 24 SU(3)³ bosons massless (unique gauge-preserving vacuum).
- vac1–9: all 24 massive; ratios physical, absolute scale needs κ, g_X.

### Vacuum selection (Stage 31)
- Ranking table in `stage31_vacuum_selection.json`.

## 3. Preferred classical vacuum — exact wording

**Vacuum 0 is the preferred classical vacuum among the ten numerically
identified candidates.**

It is NOT claimed to be a mathematically proven global minimum. Qualifications:

1. **Global boundedness:** Stage 19 established strong numerical evidence for
   quartic positivity — not a rigorous positivity certificate.
2. **Landscape completeness:** ten orbits found numerically; no proof that no
   additional stationary or lower-energy orbits exist.
3. **Cosmological selection:** lowest energy ≠ dynamically selected vacuum;
   the transition-saddle problem (Stage 20) remains unresolved.
4. The four-way convergence criteria are not fully independent — several
   derive from the same potential and representation structure.

## 4. Parameter benchmark & units

- Potential coefficients as in Stage 16 benchmark (E6-invariant quartic+cubic
  form, normalized per `v4_e6_cubic_invariant.py`).
- Hessian eigenvalues are mass² in natural units up to overall κ normalization
  (Stage 28). Absolute masses require κ, g_F/g_G/g_W, vev — all free.
- vac0 energy: −5.035844; vac9: −4.9603128 (second deepest).

## 5. Unresolved limitations (carried forward)

- Stage 20: 0 verified stationary saddles after 7 methods; band-barrier
  estimates provisional (user-accepted caveat). Gentlest-ascent trajectory is
  evidence of flat corridors, not proof.
- Stage 18.4 cluster-6 refinement floor: vac6 |grad| ~ 3.4e-8,
  commutator residual 1.4e-10.
- Eigenvalues raw units pending explicit κ.
- E6 treated as global/flavor symmetry; not gauged (candidate-1).
- No quantum corrections computed yet.
- Fermion content not yet specified beyond 27-plet embedding tests.

## 6. Next sequence (agreed)

1. **Fermion content and representations** — chirality, anomaly cancellation,
   Yukawa invariants. ← STARTING NOW
2. **Quantum corrections** — one-loop effective potential, running couplings,
   vacuum stability.
3. **Cosmological dynamics** — transition paths, vacuum population, thermal
   corrections.
4. **Track B V3 validation** — independent track, walk-forward testing.

## 7. Reproduction

All artifacts regenerable from stage scripts `v4_e6_650_stage*.py`.
Heavy `.npz`/`.npy` data files are gitignored; JSON/TXT/MD deliverables are
committed. See README for the stage table.
