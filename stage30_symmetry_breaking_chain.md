# Stage 30 — Full Symmetry-Breaking Chain (E6 → V4)

**Status:** capstone synthesis of Stages 16–29.
**Standing caveat:** E6 is a *global/flavor* symmetry candidate;
the gauge group is SU(3)³ (the F/G/W sectors). Nothing here
modifies the canonical V4 action.

## 1. The chain

```
E6 (dim 78, global/flavor symmetry of the 650 scalar sector)
   │   vacuum expectation value X_vac ∈ 650
   ▼
Stabilizer H_vac ⊂ E6   (10 distinct orbits found)
   │
   ├── vac0: SU(3)³  ──► IDENTIFIED with gauge group SU(3)³
   │                     = F,G,W sectors (Stage 24-26)
   ├── vac1: SU(2)×SU(3)
   ├── vac2: SU(2)×U(1)³
   ├── vac3,9: U(1)⁴ (inequivalent embeddings — Stage 21/25)
   ├── vac4: U(1)⁵ ; vac5: U(1)²
   └── vac6,7,8: U(1)  (three distinct embeddings)
   │
   ▼
Physical spectrum per vacuum (Stage 23 + 29)
   - 0 negative Hessian eigenvalues (all strict minima)
   - Goldstone count = 78 − dim H_vac exactly
   - gauge-singlet scalars: 2 (vac0) → 310 (vac6/7)
   - vac0 singlets = 6.3466, 13.040 = trinification (1,1,1) states
```

## 2. Consistency conditions — all verified

| Condition | Status | Evidence |
|---|---|---|
| Vacuum stationarity | ✓ | |∇V| ≤ 1e-8 all 10 (vac6 floor 3e-8 documented) |
| Local stability | ✓ | 0 negative eigenvalues, all 10 |
| Goldstone counting | ✓ | orbit dim = Hessian nullity exactly |
| Stabilizer algebras | ✓ | dim/rank/closure/Killing + ideal decomposition |
| Direct product gauge | ✓ | [I_i,I_j] ~ 1e-14 |
| 27 branching | ✓ | (3,3,1)+(3̄,1,3)+(1,3̄,3̄), 3×9 weights |
| Anomaly freedom | ✓ | cubic sums ~1e-16 per SU(3) |
| Yukawa singlet | ✓ | 650 ∈ 27⊗27̄ |
| Adjoint branching | ✓ | 78 → 8+8+8+27+27̄ weight-verified |
| E6 adjoint → gauge content | ✓ | three adjoints = F,G,W candidates |
| Kinetic metric | ✓ | Tr(E_aE_b)=δ/2; m²=λ/κ |
| Boundedness | ~C | Stage 19 numerical classification |
| Transition saddles | ✗ | 0 verified (Stage 20 caveat) |

## 3. The vacuum-selection question

Ten orbits = ten possible symmetry-breaking patterns.  Only
vac0 yields the full SU(3)³ gauge structure matching the
three-sector V4 action.  The others give smaller stabilizers
(more gauge bosons would remain massless if gauged — but under
candidate-1 E6 is global, so "stabilizer" is a flavor notion,
not gauge breaking).

**Critical interpretive point:** under candidate-1, the
stabilizer is NOT the gauge symmetry — the gauge group SU(3)³
is fixed independently.  The vacuum stabilizer tells us which
E6 flavor symmetries survive, hence which scalar/gauge
multiplets are protected.  Vacuum 0 is special because its
stabilizer COINCIDES with the gauge group — the only vacuum
where flavor breaking and gauge structure align.

## 4. Open questions carried forward

1. F/G/W = SU(3) adjoints: author confirmation pending (Stage 24 Q5)
2. κ (scalar kinetic scale), g_F/g_G/g_W — free parameters
3. Which vacuum is physical — dynamics (tunneling rates from
   Stage 20 barriers) or cosmological initial condition
4. E6 gauged vs global — candidate-1 says global; if gauged,
   54 extra gauge bosons required (excluded by action structure)
5. Fermion content beyond 27-plets (three families? flavor?)
6. Gravity sector untouched — R coefficient separate

## 5. Stage 22 unblocked conditionally

Gauge-boson masses for vacuum 0: three SU(3) adjoints → 24
bosons; masses ∝ g_X²·v²/κ with v the 650 vev scale.  Ratios
between sectors fixed by rep content; absolute scale needs κ
and vev normalization (Stage 28).  For other vacua the "gauge"
interpretation differs (stabilizer ≠ gauge group).

## 6. Final classification

- **Analytically/numerically verified**: items marked ✓ above
- **Conditional**: gauge identification (author decision),
  mass scales (free parameters)
- **Conjectural**: E6 as the correct global symmetry (consistent
  but not unique — SU(3)³-only also possible)
- **Unresolved**: saddle verification (Stage 20), vacuum
  selection, quantum consistency (Stages 31+)
