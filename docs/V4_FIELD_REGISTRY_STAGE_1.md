# V4 Unified Field Theory — Field & Symmetry Registry (Stage 1)

**Version:** 0.3  
**Status:** Research specification; not a completed or validated physical theory.

## Governing rule

The original expression supplied by the author is canonical and remains unchanged:

\[
Z=\int\mathcal D(\mathrm{Fields})\,\exp\!\left(i\int d^4x\sqrt{-g}\,\mathcal L_{V4}\right)
\]

\[
\begin{aligned}
\mathcal L_{V4}={}&R-F_{\mu\nu}F^{\mu\nu}-G_{\mu\nu}G^{\mu\nu}-W_{\mu\nu}W^{\mu\nu}\\
&+\sum_i\bar\psi_iD\psi_i+D_\mu H^\dagger D^\mu H-V(H)-\lambda_{ij}\bar\psi_iH\psi_j.
\end{aligned}
\]

No physical identity is assigned to F, G or W. All assignments below are labeled as assumptions or open decisions.

## 1. Four-dimensional engineering dimensions

Use \(c=\hbar=1\), coordinates with \([x^\mu]=-1\), and a dimensionless metric. Since \([S]=0\) and \([d^4x]=-4\), require \([\mathcal L]=4\). Canonical kinetic normalizations give \([H]=1\), \([\psi]=3/2\), \([D_\mu]=1\), and a canonically normalized gauge curvature has dimension 2.

| Symbol/operator | Working dimension | Qualification |
|---|---:|---|
| \(g_{\mu\nu}\), \(\sqrt{-g}\) | 0 | Dimensionless metric convention |
| \(R\) | 2 | Requires a dimension-2 coefficient in a 4D density |
| \(F^2,G^2,W^2\) | 4 | Only if these are canonically normalized gauge curvatures |
| \(\psi_i,\bar\psi_i\) | 3/2 | Canonical Dirac/Weyl kinetic normalization |
| \(H\) | 1 | Canonical scalar kinetic normalization |
| \(D_\mu\) | 1 | Includes derivatives and connections |
| \(\lambda_{ij}\) | 0 | If the Yukawa operator is dimension four |

A conventional comparison normalization for the curvature term is \(M_g^2R/2\). This does not set \(M_g\) to a measured value or alter the canonical original expression; it identifies a missing coefficient under the stated units and normalization.

## 2. Field registry

| Symbol | Structural reading | Unresolved definition |
|---|---|---|
| \(g_{\mu\nu}\) | Lorentzian metric | Signature, curvature convention, dynamical status, connection choice |
| \(R\) | Ricci scalar | Metric vs metric-affine formulation; coefficient; possible additional gravitational operators |
| \(F_{\mu\nu}\) | Field-strength candidate | Abelian/non-Abelian/other; group, representation, normalization, internal indices |
| \(G_{\mu\nu}\) | Field-strength candidate | Same questions, independently unresolved |
| \(W_{\mu\nu}\) | Field-strength candidate | Same questions, independently unresolved |
| \(\psi_i\) | Fermion spinor(s) | Dirac/Weyl/Majorana; meaning of i; chirality and representations |
| \(H\) | Scalar field/multiplet | Real/complex; components; representations; potential |
| \(\lambda_{ij}\) | Yukawa-like matrix | Flavour indices, chirality, singlet contractions, Hermitian completion |
| \(D_\mu\) | Covariant derivative | Spin connection, gauge connections, couplings, sign conventions |

The assignment of mass dimension 2 to F/G/W is conditional, not a declaration about their nature. If they are not gauge curvatures with canonical kinetic terms, their dimensions must be derived from their actual kinetic operators.

## 3. Generic gauge-sector templates — conditional only

If a sector X is eventually specified as a gauge theory with connection \(A^a_{X\mu}\), then a conventional curvature can be written

\[
X^a_{\mu\nu}=\partial_\mu A^a_{X\nu}-\partial_\nu A^a_{X\mu}
+g_X f_X^{abc}A^b_{X\mu}A^c_{X\nu}.
\]

For an Abelian sector the structure-constant term vanishes. This is a template only; it does not identify any of the original F/G/W symbols.

A matter covariant derivative would schematically be

\[
D_\mu=\nabla^{\rm spin}_\mu+i\sum_X g_X A^a_{X\mu}T^a_{X,\,\mathrm{field}},
\]

with representation matrices determined separately for each field. The sign is convention-dependent and must be fixed consistently.

A Yukawa interaction is gauge invariant only when the tensor product of the relevant conjugate-left-fermion, scalar and right-fermion representations contains a singlet. This gives a test once the representations are selected; it does not select them.

## 4. Term-by-term consistency findings

1. **Curvature:** \([R]=2\). A dimension-two scale multiplying R is required for a conventional 4D action density. A standard reference normalization is \(M_g^2R/2\).
2. **Gauge kinetic candidates:** each quadratic term can have dimension four under the canonical gauge-curvature assumption. Internal contractions, traces, signs and coupling normalization are not yet stated.
3. **Fermion kinetic term:** the written \(\bar\psi_iD\psi_i\) is incomplete notation unless D already means the Dirac operator. A conventional form is \(i\bar\psi_i\gamma^\mu D_\mu\psi_i\), with conventions to be declared.
4. **Scalar kinetic term:** clarify as \((D_\mu H)^\dagger D^\mu H\).
5. **Potential:** \(V(H)\) must be real and invariant under all symmetries. Its operator content and parameters remain undefined.
6. **Yukawa:** canonical dimensions allow dimensionless \(\lambda_{ij}\), but chirality and gauge contractions must be shown. A Hermitian conjugate may be needed for a real action, depending on the fields and conventions.

## 5. Symmetry obligations

- **Diffeomorphism invariance:** the matter and gauge terms must combine into spacetime scalars, with \(\sqrt{-g}\) providing the invariant volume density.
- **Local Lorentz invariance:** spinors in curved spacetime require a tetrad/vierbein and spin connection, or an equivalent formalism.
- **Internal gauge invariance:** every kinetic and interaction term must be invariant under the declared gauge groups; covariant derivatives must use the corresponding representations.
- **Reality/Hermiticity:** declare field reality conventions and ensure the Lorentzian action is real.
- **Quantum measure:** once gauge redundancies are known, define gauge fixing and the associated determinant/ghost structure, plus regulator and boundary conditions.

## 6. Open decisions (no assumptions inserted)

1. What did F, G and W originally denote?
2. Are these independent sectors or components of one larger unified connection?
3. What are their gauge groups, Lie algebras, couplings and representations, if any?
4. What kind of spinors are \(\psi_i\), and what does i index?
5. What is the precise nature and representation of H?
6. What is the full scalar potential V(H)?
7. What chirality and Hermitian-conjugation convention is intended for the Yukawa term?
8. What exactly is D, including its spin/gauge connections?
9. What signature, curvature convention and gravity formulation are intended?
10. Which fields are integrated over in the path integral, and what regulator, gauge fixing and boundary conditions define it?

## 7. Immediate next research operation

Do not derive three unrelated gauge equations and assume they are V4. First define the symmetry data. Then derive the covariant derivatives and curvature tensors for the selected representations, check that every term is invariant, and only then vary the full action with respect to the metric, each connection, each spinor and H.

## References for standard mathematical conventions

- David Tong, *General Relativity*, section on the Einstein–Hilbert action and dimensional normalization: https://www.damtp.cam.ac.uk/user/tong/gr/grhtml/S4.html
- QFT.org, *Fields, Configurations, Dimensions, and Local Dynamics*: https://qft.org/foundations/classical-local-fields-actions/fields-configurations-dimensions-local-dynamics/
- QFT.org, *The Faddeev–Popov Construction*: https://qft.org/symmetry-gauge/gauge-fixing-brst-bv/faddeev-popov-construction/

These references support standard conventions only; they do not validate V4 itself.

## 8. Symmetry constraints that can be derived before naming F/G/W

These statements are conditional on a candidate sector X being a gauge theory. They define what a valid choice must satisfy; they do not identify any original field.

Choose, for illustration, the convention

\[
D_\mu=\partial_\mu-i g_X A^X_\mu,
\qquad A^X_\mu=A^{X,a}_\mu T^a_X.
\]

For a local transformation \(U_X(x)\), matter transforms as \(\Phi' = U_X\Phi\), while

\[
A_\mu' = U_X A_\mu U_X^{-1}
-\frac{i}{g_X}(\partial_\mu U_X)U_X^{-1}.
\]

The curvature is

\[
X_{\mu\nu}=\partial_\mu A_\nu-\partial_\nu A_\mu-i g_X[A_\mu,A_\nu],
\]

and transforms homogeneously, \(X'_{\mu\nu}=U_X X_{\mu\nu}U_X^{-1}\). Therefore a quadratic gauge kinetic term can be invariant when its internal indices are contracted with an invariant bilinear form (often written as a trace). For an Abelian group, the commutator term vanishes.

For a matter field in representation \(R_X\), its derivative must transform covariantly:

\[
(D_\mu\Phi)'=R_X(U_X)D_\mu\Phi.
\]

If the full internal group is a direct product, this condition must hold for every factor under which the field is charged. In curved spacetime, the fermion derivative also needs the spin connection (or an equivalent tetrad-based construction).

The scalar potential must satisfy \(V(R(U)H)=V(H)\). A Yukawa term is permitted only when the tensor product of its fermion and scalar representations contains an invariant singlet for every gauge-group factor.

### Important structural observation

The displayed action contains three quadratic field-strength terms but no explicitly written mixed kinetic terms such as \(F_{\mu\nu}G^{\mu\nu}\). That is not automatically a flaw: such terms may be forbidden by symmetry, removable by field redefinitions in some cases, or absent because the symbols are components of a larger connection whose interactions are encoded inside the non-Abelian curvatures. But the written equation alone does not tell us which situation applies.

Likewise, sectors can interact indirectly through the shared metric and through matter charged under more than one sector. We must distinguish:

- **direct-product possibility:** three gauge groups with matter representations under one or more factors;
- **larger-group possibility:** F/G/W are components of one connection, with a larger Lie algebra and structure constants;
- **non-gauge possibility:** one or more tensors are not gauge curvatures and require a different transformation law.

These are alternatives to investigate, not conclusions.

## 9. Noether consistency targets

After a concrete invariant action is selected, we should check its corresponding Noether identities. In particular, diffeomorphism invariance implies a covariant conservation identity for the total stress-energy tensor, with the precise off-shell/on-shell form coupled to the gauge and matter equations. Gauge invariance similarly yields identities among the gauge-field and matter Euler–Lagrange equations. These identities are strong checks that the derived equations are mutually consistent; they do not by themselves prove that the theory matches nature.

## 10. Updated next step

The next calculation is not to pick a familiar gauge group by guesswork. It is to construct three candidate symmetry realizations and compare them against the original equation:

1. independent gauge sectors (direct product);
2. sectors embedded in a larger group;
3. general tensor sectors with no assumed gauge interpretation.

For each candidate, record field content, transformation laws, allowed invariant terms, degrees of freedom and implications for the fermion/scalar couplings. Only then can we identify which construction is closest to the intended V4 theory and derive its full coupled equations.
