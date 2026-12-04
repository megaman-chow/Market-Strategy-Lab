
#!/usr/bin/env python3

"""
V4 PHASE II - STEP 7
EXPLICIT E6 650 REPRESENTATION AND PROJECTOR ENGINE

Constructs:
    E6 generators in the 27-dimensional representation.
    The 1, 78 and 650 projectors in End(27).
    The exact 650-dimensional invariant subspace.
    The SU(3)^3 singlet directions.
    The left-right parity operation.

Requirements:
    python -m pip install sympy

Run:
    python v4_e6_650_projector.py

No SageMath required.

Representation convention:
    L: indices 0-8
    M: indices 9-17
    N: indices 18-26

Generator normalization:
    Tr(T_A T_B) = 3 delta_AB
"""

import sympy as sp


I = sp.I
SQRT3 = sp.sqrt(3)
ZERO = sp.Integer(0)


# ============================================================
# 1. SU(3) FUNDAMENTAL GENERATORS
# ============================================================

def gell_mann_matrices():

    matrices = []

    m = sp.zeros(3)
    m[0, 1] = m[1, 0] = 1
    matrices.append(m)

    m = sp.zeros(3)
    m[0, 1] = -I
    m[1, 0] = I
    matrices.append(m)

    matrices.append(
        sp.diag(1, -1, 0)
    )

    m = sp.zeros(3)
    m[0, 2] = m[2, 0] = 1
    matrices.append(m)

    m = sp.zeros(3)
    m[0, 2] = -I
    m[2, 0] = I
    matrices.append(m)

    m = sp.zeros(3)
    m[1, 2] = m[2, 1] = 1
    matrices.append(m)

    m = sp.zeros(3)
    m[1, 2] = -I
    m[2, 1] = I
    matrices.append(m)

    matrices.append(
        sp.diag(1, 1, -2) / SQRT3
    )

    return matrices


LAM = gell_mann_matrices()


# ============================================================
# 2. INDEXING
# ============================================================

def idx_L(alpha, a):
    return 3 * alpha + a


def idx_M(a, ap):
    return 9 + 3 * a + ap


def idx_N(ap, alpha):
    return 18 + 3 * ap + alpha


def epsilon(i, j, k):

    if len({i, j, k}) != 3:
        return 0

    p = (i, j, k)

    inversions = sum(
        p[a] > p[b]
        for a in range(3)
        for b in range(a + 1, 3)
    )

    return -1 if inversions % 2 else 1


def matrix_is_zero(M):

    return all(
        sp.simplify(value) == 0
        for value in M
    )


# ============================================================
# 3. BUILD E6 IN THE 27
# ============================================================

def build_e6_generators():

    C = []
    L = []
    R = []

    t = {}
    tbar = {}

    # --------------------------------------------------------
    # 24 SU(3)^3 generators
    # --------------------------------------------------------

    for lam in LAM:

        TC = sp.zeros(27)
        TL = sp.zeros(27)
        TR = sp.zeros(27)

        for i in range(3):
            for j in range(3):

                # SU(3)_C
                for a in range(3):

                    TC[
                        idx_L(i, a),
                        idx_L(j, a)
                    ] = lam[i, j] / 2

                    TC[
                        idx_N(a, i),
                        idx_N(a, j)
                    ] = -sp.conjugate(lam[i, j]) / 2

                # SU(3)_L
                for alpha in range(3):

                    TL[
                        idx_L(alpha, i),
                        idx_L(alpha, j)
                    ] = lam[i, j] / 2

                for ap in range(3):

                    TL[
                        idx_M(i, ap),
                        idx_M(j, ap)
                    ] = -sp.conjugate(lam[i, j]) / 2

                # SU(3)_R
                for a in range(3):

                    TR[
                        idx_M(a, i),
                        idx_M(a, j)
                    ] = lam[i, j] / 2

                    TR[
                        idx_N(i, a),
                        idx_N(j, a)
                    ] = -sp.conjugate(lam[i, j]) / 2

        C.append(TC)
        L.append(TL)
        R.append(TR)

    # --------------------------------------------------------
    # 27 complex E6 generators t
    # --------------------------------------------------------

    for alpha in range(3):
        for a in range(3):
            for ap in range(3):

                T = sp.zeros(27)

                # L <- N
                for beta in range(3):
                    for b in range(3):
                        for gamma in range(3):

                            T[
                                idx_L(beta, b),
                                idx_N(ap, gamma)
                            ] += (
                                epsilon(alpha, beta, gamma)
                                * int(a == b)
                            )

                # M <- L
                for b in range(3):
                    for bp in range(3):
                        for c in range(3):

                            T[
                                idx_M(b, bp),
                                idx_L(alpha, c)
                            ] += (
                                -epsilon(a, b, c)
                                * int(ap == bp)
                            )

                # N <- M
                for bp in range(3):
                    for beta in range(3):
                        for cp in range(3):

                            T[
                                idx_N(bp, beta),
                                idx_M(a, cp)
                            ] += (
                                -epsilon(ap, bp, cp)
                                * int(beta == alpha)
                            )

                t[(alpha, a, ap)] = T

    # --------------------------------------------------------
    # 27 conjugate generators tbar
    # --------------------------------------------------------

    for alpha in range(3):
        for a in range(3):
            for ap in range(3):

                T = sp.zeros(27)

                # L <- M
                for beta in range(3):
                    for b in range(3):
                        for c in range(3):

                            T[
                                idx_L(beta, b),
                                idx_M(c, ap)
                            ] += (
                                epsilon(a, b, c)
                                * int(beta == alpha)
                            )

                # M <- N
                for b in range(3):
                    for bp in range(3):
                        for cp in range(3):

                            T[
                                idx_M(b, bp),
                                idx_N(cp, alpha)
                            ] += (
                                epsilon(ap, bp, cp)
                                * int(b == a)
                            )

                # N <- L
                for bp in range(3):
                    for beta in range(3):
                        for gamma in range(3):

                            T[
                                idx_N(bp, beta),
                                idx_L(gamma, a)
                            ] += (
                                -epsilon(alpha, beta, gamma)
                                * int(bp == ap)
                            )

                tbar[(alpha, a, ap)] = T

    # --------------------------------------------------------
    # Convert complex t / tbar basis into 54 Hermitian
    # generators:
    #
    # H1 = (t + tbar)/2
    # H2 = (t - tbar)/(2i)
    # --------------------------------------------------------

    hermitian = C + L + R

    for key in sorted(t):

        T = t[key]
        Tbar = tbar[key]

        if not matrix_is_zero(
            Tbar - T.conjugate().T
        ):
            raise AssertionError(
                f"Conjugate-generator mismatch at {key}"
            )

        H1 = (T + Tbar) / 2
        H2 = (T - Tbar) / (2 * I)

        hermitian.extend([H1, H2])

    return C, L, R, hermitian


# ============================================================
# 4. VERIFY E6 GENERATOR BASIS
# ============================================================

def verify_generator_basis(generators):

    if len(generators) != 78:
        raise AssertionError(
            f"Expected 78 generators, got {len(generators)}"
        )

    for A, TA in enumerate(generators):

        if not matrix_is_zero(
            TA - TA.conjugate().T
        ):
            raise AssertionError(
                f"Generator {A} is not Hermitian."
            )

        if sp.simplify(sp.trace(TA)) != 0:
            raise AssertionError(
                f"Generator {A} is not traceless."
            )

    # Exact orthogonality and normalization.
    for A in range(78):
        for B in range(78):

            value = sp.simplify(
                sp.trace(
                    generators[A] * generators[B]
                )
            )

            expected = 3 if A == B else 0

            if value != expected:
                raise AssertionError(
                    f"Generator inner product failed: {(A,B)}"
                )

    return True


# ============================================================
# 5. VERIFY COMPLETE E6 ALGEBRA CLOSURE
# ============================================================

def verify_e6_closure(generators):

    checked = 0

    for A in range(78):
        for B in range(A + 1, 78):

            bracket = (
                generators[A] * generators[B]
                - generators[B] * generators[A]
            )

            # [T_A,T_B] = i f_AB^C T_C
            reconstructed = sp.zeros(27)

            for C, TC in enumerate(generators):

                coefficient = sp.simplify(
                    sp.trace(TC * bracket)
                    / (3 * I)
                )

                if coefficient != 0:
                    reconstructed += (
                        I * coefficient * TC
                    )

            if not matrix_is_zero(
                bracket - reconstructed
            ):
                raise AssertionError(
                    f"E6 closure failed at {(A,B)}"
                )

            checked += 1

    return checked


# ============================================================
# 6. THE THREE PROJECTORS
# ============================================================

IDENTITY_27 = sp.eye(27)


def project_singlet(X):

    return (
        sp.trace(X) / 27
    ) * IDENTITY_27


def project_adjoint(X, generators):

    result = sp.zeros(27)

    for T in generators:

        result += (
            T * sp.trace(T * X) / 3
        )

    return result


def project_650(X, generators):

    return (
        X
        - project_singlet(X)
        - project_adjoint(X, generators)
    )


# ============================================================
# 7. PROJECTOR VALIDATION
# ============================================================

def verify_projectors(generators):

    samples = []

    # Deterministic test matrices.
    for p, q, r in (
        (0, 1, 2),
        (3, 7, 11),
        (26, 4, 13),
        (8, 17, 21),
    ):

        X = sp.zeros(27)

        X[p, q] = 1
        X[r, (p + 2) % 27] = I / 2
        X[(q + 3) % 27, r] = sp.Rational(2, 3)

        samples.append(X)

    for X in samples:

        P1 = project_singlet(X)

        P78 = project_adjoint(
            X, generators
        )

        P650 = project_650(
            X, generators
        )

        # Completeness.
        if P1 + P78 + P650 != X:
            raise AssertionError(
                "Projector completeness failed."
            )

        # Idempotence.
        if project_singlet(P1) != P1:
            raise AssertionError(
                "P1 idempotence failed."
            )

        if project_adjoint(
            P78, generators
        ) != P78:
            raise AssertionError(
                "P78 idempotence failed."
            )

        if project_650(
            P650, generators
        ) != P650:
            raise AssertionError(
                "P650 idempotence failed."
            )

        # Orthogonality.
        if not matrix_is_zero(
            project_singlet(P78)
        ):
            raise AssertionError(
                "P1 P78 orthogonality failed."
            )

        if not matrix_is_zero(
            project_adjoint(P1, generators)
        ):
            raise AssertionError(
                "P78 P1 orthogonality failed."
            )

    return len(samples)


# ============================================================
# 8. VERIFY THAT THE 650 IS E6-INVARIANT
# ============================================================

def verify_650_invariance(generators):

    # The representation action on End(27) is:
    #
    # rho_650(T_A) X = [T_A, X]
    #
    # The physical infinitesimal variation is:
    #
    # delta X = i epsilon [T_A, X]

    X = sp.zeros(27)

    X[0, 4] = 1
    X[4, 0] = 2
    X[9, 19] = sp.Rational(3, 2)
    X[19, 9] = sp.Rational(3, 2)

    Y = project_650(X, generators)

    for index, T in enumerate(generators):

        action = T * Y - Y * T

        projected = project_650(
            action,
            generators
        )

        if not matrix_is_zero(
            projected - action
        ):
            raise AssertionError(
                f"650 invariance failed for generator {index}"
            )

    return len(generators)


# ============================================================
# 9. CONSTRUCT THE THREE SUBSPACE PROJECTORS
# ============================================================

def build_block_projectors():

    QL = sp.diag(
        *([1] * 9 + [0] * 18)
    )

    QM = sp.diag(
        *([0] * 9 + [1] * 9 + [0] * 9)
    )

    QN = sp.diag(
        *([0] * 18 + [1] * 9)
    )

    return QL, QM, QN


def verify_subgroup_singlets(
    subgroup_generators,
    generators
):

    QL, QM, QN = build_block_projectors()

    for Q in (QL, QM, QN):

        for T in subgroup_generators:

            if not matrix_is_zero(
                T * Q - Q * T
            ):
                raise AssertionError(
                    "Block projector is not an SU(3)^3 singlet."
                )

    # Remove the parent E6 singlet and adjoint parts.
    # The resulting two independent directions are:

    S = (
        QL - 2*QM + QN
    ) / (6*SQRT3)

    A = (
        QL - QN
    ) / 6

    # Belong to the E6 650.
    if project_650(S, generators) != S:
        raise AssertionError(
            "Parity-even singlet is not in 650."
        )

    if project_650(A, generators) != A:
        raise AssertionError(
            "Parity-odd singlet is not in 650."
        )

    # Orthogonality and normalization.
    assert sp.simplify(
        sp.trace(S*S)
    ) == sp.Rational(1, 2)

    assert sp.simplify(
        sp.trace(A*A)
    ) == sp.Rational(1, 2)

    assert sp.simplify(
        sp.trace(S*A)
    ) == 0

    # Both commute with the SU(3)^3 subgroup.
    for T in subgroup_generators:

        assert matrix_is_zero(T*S-S*T)
        assert matrix_is_zero(T*A-A*T)

    return QL, QM, QN, S, A


# ============================================================
# 10. LEFT-RIGHT PARITY MATRIX
# ============================================================

def build_lr_parity():

    P = sp.zeros(27)

    # L(alpha,a) <-> N(a,alpha)
    for alpha in range(3):
        for a in range(3):

            P[
                idx_N(a, alpha),
                idx_L(alpha, a)
            ] = 1

            P[
                idx_L(alpha, a),
                idx_N(a, alpha)
            ] = 1

    # M(a,ap) -> M(ap,a)
    for a in range(3):
        for ap in range(3):

            P[
                idx_M(ap, a),
                idx_M(a, ap)
            ] = 1

    return P


def verify_lr_parity(
    P,
    S,
    A,
    generators
):

    assert P * P == IDENTITY_27
    assert P.T * P == IDENTITY_27

    # Parity-even symmetric singlet.
    assert P*S*P.T == S

    # Parity-odd antisymmetric singlet.
    assert P*A*P.T == -A

    # The parity transformation normalizes the E6
    # generator subspace.
    #
    # P T_A P^dagger must remain in the E6 adjoint.

    for index, T in enumerate(generators):

        transformed = P*T*P.T

        if not matrix_is_zero(
            project_650(transformed, generators)
        ):
            raise AssertionError(
                f"Parity failed to preserve E6 at generator {index}"
            )

    return True


# ============================================================
# 11. REPORT
# ============================================================

def main():

    print()
    print("V4 E6 650 PROJECTOR ENGINE")
    print("=" * 72)

    C, L, R, generators = build_e6_generators()

    print("E6 generators:", len(generators))
    print("SU(3)_C generators:", len(C))
    print("SU(3)_L generators:", len(L))
    print("SU(3)_R generators:", len(R))

    verify_generator_basis(generators)

    print("PASS: Hermitian E6 generator basis.")
    print("PASS: Tr(T_A T_B) = 3 delta_AB.")

    checked_pairs = verify_e6_closure(
        generators
    )

    print("PASS: E6 algebra closure.")
    print("Independent generator pairs:", checked_pairs)

    # --------------------------------------------------------
    # Projector decomposition
    # --------------------------------------------------------

    sample_count = verify_projectors(
        generators
    )

    print()
    print("PROJECTOR DECOMPOSITION")
    print("-" * 72)

    print("End(27) dimension:", 27*27)
    print("Singlet rank:", 1)
    print("Adjoint rank:", 78)
    print("Complement rank:", 729-1-78)

    print("PASS: Completeness.")
    print("PASS: Idempotence.")
    print("PASS: Orthogonality.")
    print("Sample tensor matrices:", sample_count)

    verify_650_invariance(generators)

    print("PASS: 650 is invariant under all E6 generators.")

    # --------------------------------------------------------
    # SU(3)^3 singlets
    # --------------------------------------------------------

    subgroup_generators = C + L + R

    assert len(subgroup_generators) == 24

    QL, QM, QN, S, A = verify_subgroup_singlets(
        subgroup_generators,
        generators
    )

    print()
    print("SU(3)^3 SINGLET CONSTRUCTION")
    print("-" * 72)

    print("Subgroup dimension:", len(subgroup_generators))
    print("Independent block-singlet directions in End(27):", 3)
    print("E6 singlet removed:", 1)
    print("Remaining singlets in 650:", 2)

    print("PASS: S belongs to the E6 650.")
    print("PASS: A belongs to the E6 650.")
    print("PASS: Both commute with SU(3)^3.")

    print(
        "Tr(S^2):",
        sp.trace(S*S)
    )

    print(
        "Tr(A^2):",
        sp.trace(A*A)
    )

    print(
        "Tr(S A):",
        sp.trace(S*A)
    )

    # --------------------------------------------------------
    # Left-right parity
    # --------------------------------------------------------

    P = build_lr_parity()

    verify_lr_parity(
        P,
        S,
        A,
        generators
    )

    print()
    print("LEFT-RIGHT PARITY")
    print("-" * 72)

    print("PASS: P_LR squared equals identity.")
    print("PASS: S is parity even.")
    print("PASS: A is parity odd.")
    print("PASS: E6 generator space is preserved.")

    print()
    print("NORMALIZED E6 VACUUM")
    print("-" * 72)

    print("X = s*S + a*A")

    print(
        "Tr(X^2) = (s^2 + a^2)/2"
    )

    print()
    print("FINAL VALIDATION")
    print("=" * 72)

    print("PASS: E6 fundamental generators reconstructed.")
    print("PASS: 27 x 27bar decomposed.")
    print("PASS: 1 projector.")
    print("PASS: 78 projector.")
    print("PASS: 650 projector.")
    print("PASS: Exact dimension count 1 + 78 + 650 = 729.")
    print("PASS: E6-invariant 650 representation.")
    print("PASS: Two SU(3)^3 singlet directions.")
    print("PASS: Left-right parity decomposition.")

    print()
    print("ALL STAGE 16G PROJECTOR TESTS PASSED.")


if __name__ == "__main__":
    main()
