
#!/usr/bin/env python3

"""
V4 STAGE 16G — EXPLICIT E6 CUBIC INVARIANT

Constructs the 78 generators of e6 in the 27-dimensional
trinification basis, verifies their commutator relations,
and tests the symmetric cubic invariant.

Dependency:
    sympy

Run:
    python v4_e6_cubic_invariant.py

Representation:
    27 = (3,3,1) + (1,3bar,3) + (3bar,1,3bar)

Coordinates:
    L^alpha_a
    M^a_a'
    N^a'_alpha
"""

from itertools import permutations
import sympy as sp

I = sp.I
SQRT3 = sp.sqrt(3)


# ============================================================
# 1. SU(3) GENERATORS
# ============================================================

def gell_mann_matrices():

    out = []

    m = sp.zeros(3)
    m[0, 1] = m[1, 0] = 1
    out.append(m)

    m = sp.zeros(3)
    m[0, 1] = -I
    m[1, 0] = I
    out.append(m)

    out.append(sp.diag(1, -1, 0))

    m = sp.zeros(3)
    m[0, 2] = m[2, 0] = 1
    out.append(m)

    m = sp.zeros(3)
    m[0, 2] = -I
    m[2, 0] = I
    out.append(m)

    m = sp.zeros(3)
    m[1, 2] = m[2, 1] = 1
    out.append(m)

    m = sp.zeros(3)
    m[1, 2] = -I
    m[2, 1] = I
    out.append(m)

    out.append(sp.diag(1, 1, -2) / SQRT3)

    return out


LAM = gell_mann_matrices()


def eps(i, j, k):

    if len({i, j, k}) != 3:
        return 0

    p = (i, j, k)

    inversions = sum(
        p[a] > p[b]
        for a in range(3)
        for b in range(a + 1, 3)
    )

    return -1 if inversions % 2 else 1


# ============================================================
# 2. 27-DIMENSIONAL BASIS INDEXING
# ============================================================

def idx_L(alpha, a):
    return 3 * alpha + a


def idx_M(a, ap):
    return 9 + 3 * a + ap


def idx_N(ap, alpha):
    return 18 + 3 * ap + alpha


def comm(A, B):
    return A * B - B * A


def is_zero_matrix(M):
    return all(
        sp.simplify(value) == 0
        for value in M
    )


# ============================================================
# 3. CONSTRUCT THE 78 E6 GENERATORS
# ============================================================

def build_e6_generators():

    C = {}
    L = {}
    R = {}

    t = {}
    tbar = {}

    # --------------------------------------------------------
    # 24 SU(3)^3 generators
    # --------------------------------------------------------

    for A, lam in enumerate(LAM):

        TC = sp.zeros(27)
        TL = sp.zeros(27)
        TR = sp.zeros(27)

        for i in range(3):
            for j in range(3):

                # SU(3)_C
                for a in range(3):

                    TC[idx_L(i, a), idx_L(j, a)] = (
                        lam[i, j] / 2
                    )

                    TC[idx_N(a, i), idx_N(a, j)] = (
                        -sp.conjugate(lam[i, j]) / 2
                    )

                # SU(3)_L
                for alpha in range(3):

                    TL[idx_L(alpha, i), idx_L(alpha, j)] = (
                        lam[i, j] / 2
                    )

                for ap in range(3):

                    TL[idx_M(i, ap), idx_M(j, ap)] = (
                        -sp.conjugate(lam[i, j]) / 2
                    )

                # SU(3)_R
                for a in range(3):

                    TR[idx_M(a, i), idx_M(a, j)] = (
                        lam[i, j] / 2
                    )

                    TR[idx_N(i, a), idx_N(j, a)] = (
                        -sp.conjugate(lam[i, j]) / 2
                    )

        C[A] = TC
        L[A] = TL
        R[A] = TR

    # --------------------------------------------------------
    # 27 t generators
    # --------------------------------------------------------

    for alpha in range(3):
        for a in range(3):
            for ap in range(3):

                T = sp.zeros(27)

                # delta L^beta_b =
                # epsilon(alpha,beta,gamma) N^(a',gamma)

                for beta in range(3):
                    for b in range(3):
                        for gamma in range(3):

                            T[
                                idx_L(beta, b),
                                idx_N(ap, gamma)
                            ] += (
                                eps(alpha, beta, gamma)
                                * int(a == b)
                            )

                # delta M^b_b' =
                # -epsilon(a,b,c) L^(alpha,c)

                for b in range(3):
                    for bp in range(3):
                        for c in range(3):

                            T[
                                idx_M(b, bp),
                                idx_L(alpha, c)
                            ] += (
                                -eps(a, b, c)
                                * int(ap == bp)
                            )

                # delta N^(b',beta) =
                # -epsilon(a',b',c') M^(a,c')

                for bp in range(3):
                    for beta in range(3):
                        for cp in range(3):

                            T[
                                idx_N(bp, beta),
                                idx_M(a, cp)
                            ] += (
                                -eps(ap, bp, cp)
                                * int(beta == alpha)
                            )

                t[(alpha, a, ap)] = T

    # --------------------------------------------------------
    # 27 conjugate t generators
    # --------------------------------------------------------

    for alpha in range(3):
        for a in range(3):
            for ap in range(3):

                T = sp.zeros(27)

                # delta L^beta_b =
                # epsilon(a,b,c) M^(c,a')

                for beta in range(3):
                    for b in range(3):
                        for c in range(3):

                            T[
                                idx_L(beta, b),
                                idx_M(c, ap)
                            ] += (
                                eps(a, b, c)
                                * int(beta == alpha)
                            )

                # delta M^b_b' =
                # epsilon(a',b',c') N^(c',alpha)

                for b in range(3):
                    for bp in range(3):
                        for cp in range(3):

                            T[
                                idx_M(b, bp),
                                idx_N(cp, alpha)
                            ] += (
                                eps(ap, bp, cp)
                                * int(b == a)
                            )

                # delta N^(b',beta) =
                # -epsilon(alpha,beta,gamma) L^(gamma,a)

                for bp in range(3):
                    for beta in range(3):
                        for gamma in range(3):

                            T[
                                idx_N(bp, beta),
                                idx_L(gamma, a)
                            ] += (
                                -eps(alpha, beta, gamma)
                                * int(bp == ap)
                            )

                tbar[(alpha, a, ap)] = T

    return C, L, R, t, tbar


# ============================================================
# 4. SU(3) STRUCTURE CONSTANTS
# ============================================================

def su3_structure_constants():

    fundamental = [
        lam / 2
        for lam in LAM
    ]

    f = {}

    for A in range(8):
        for B in range(8):

            bracket = comm(
                fundamental[A],
                fundamental[B]
            )

            for C in range(8):

                f[(A, B, C)] = sp.simplify(
                    -2 * I
                    * sp.trace(
                        bracket * fundamental[C]
                    )
                )

    return f


# ============================================================
# 5. VERIFY E6 COMMUTATOR RELATIONS
# ============================================================

def verify_e6_brackets(C, L, R, t, tbar):

    f = su3_structure_constants()

    assert all(
        sp.simplify(sp.im(value)) == 0
        for value in f.values()
    )

    # --------------------------------------------------------
    # SU(3) closure
    # --------------------------------------------------------

    for name, sector in (
        ("C", C),
        ("L", L),
        ("R", R)
    ):

        for A in range(8):
            for B in range(8):

                rhs = sp.zeros(27)

                for D in range(8):

                    rhs += (
                        I * f[(A, B, D)] * sector[D]
                    )

                assert is_zero_matrix(
                    comm(sector[A], sector[B]) - rhs
                ), ("SU(3) closure", name, A, B)

    # --------------------------------------------------------
    # Pairwise commutation of SU(3) sectors
    # --------------------------------------------------------

    for X, Y in (
        (C, L),
        (C, R),
        (L, R)
    ):

        for A in range(8):
            for B in range(8):

                assert is_zero_matrix(
                    comm(X[A], Y[B])
                )

    # --------------------------------------------------------
    # SU(3)^3 action on t and tbar
    # --------------------------------------------------------

    for A in range(8):
        for alpha in range(3):
            for a in range(3):
                for ap in range(3):

                    key = (alpha, a, ap)

                    # C acting on t

                    rhs = sp.zeros(27)

                    for beta in range(3):

                        rhs += (
                            -LAM[A][alpha, beta] / 2
                            * t[(beta, a, ap)]
                        )

                    assert is_zero_matrix(
                        comm(C[A], t[key]) - rhs
                    )

                    # L acting on t

                    rhs = sp.zeros(27)

                    for b in range(3):

                        rhs += (
                            LAM[A][b, a] / 2
                            * t[(alpha, b, ap)]
                        )

                    assert is_zero_matrix(
                        comm(L[A], t[key]) - rhs
                    )

                    # R acting on t

                    rhs = sp.zeros(27)

                    for bp in range(3):

                        rhs += (
                            LAM[A][bp, ap] / 2
                            * t[(alpha, a, bp)]
                        )

                    assert is_zero_matrix(
                        comm(R[A], t[key]) - rhs
                    )

                    # C acting on tbar

                    rhs = sp.zeros(27)

                    for beta in range(3):

                        rhs += (
                            LAM[A][beta, alpha] / 2
                            * tbar[(beta, a, ap)]
                        )

                    assert is_zero_matrix(
                        comm(C[A], tbar[key]) - rhs
                    )

                    # L acting on tbar

                    rhs = sp.zeros(27)

                    for b in range(3):

                        rhs += (
                            -LAM[A][a, b] / 2
                            * tbar[(alpha, b, ap)]
                        )

                    assert is_zero_matrix(
                        comm(L[A], tbar[key]) - rhs
                    )

                    # R acting on tbar

                    rhs = sp.zeros(27)

                    for bp in range(3):

                        rhs += (
                            -LAM[A][ap, bp] / 2
                            * tbar[(alpha, a, bp)]
                        )

                    assert is_zero_matrix(
                        comm(R[A], tbar[key]) - rhs
                    )

    # --------------------------------------------------------
    # [t,t], [tbar,tbar], [tbar,t]
    # --------------------------------------------------------

    for (alpha, a, ap), X in t.items():

        for (beta, b, bp), Y in t.items():

            # [t,t] = -epsilon epsilon epsilon tbar

            rhs = sp.zeros(27)

            for gamma in range(3):
                for c in range(3):
                    for cp in range(3):

                        rhs += (
                            -eps(alpha, beta, gamma)
                            * eps(a, b, c)
                            * eps(ap, bp, cp)
                            * tbar[(gamma, c, cp)]
                        )

            assert is_zero_matrix(
                comm(X, Y) - rhs
            )

            # [tbar,tbar] = +epsilon epsilon epsilon t

            Xbar = tbar[(alpha, a, ap)]
            Ybar = tbar[(beta, b, bp)]

            rhs = sp.zeros(27)

            for gamma in range(3):
                for c in range(3):
                    for cp in range(3):

                        rhs += (
                            eps(alpha, beta, gamma)
                            * eps(a, b, c)
                            * eps(ap, bp, cp)
                            * t[(gamma, c, cp)]
                        )

            assert is_zero_matrix(
                comm(Xbar, Ybar) - rhs
            )

            # Mixed bracket:
            # [tbar(alpha,a,ap), t(beta,b,bp)]

            rhs = sp.zeros(27)

            for A in range(8):

                rhs += (
                    LAM[A][beta, alpha]
                    * int(a == b)
                    * int(ap == bp)
                    * C[A]
                )

                rhs += (
                    -int(alpha == beta)
                    * LAM[A][a, b]
                    * int(ap == bp)
                    * L[A]
                )

                rhs += (
                    -int(alpha == beta)
                    * int(a == b)
                    * LAM[A][ap, bp]
                    * R[A]
                )

            assert is_zero_matrix(
                comm(
                    tbar[(alpha, a, ap)],
                    t[(beta, b, bp)]
                ) - rhs
            )

    # --------------------------------------------------------
    # Confirm 78 independent matrices
    # --------------------------------------------------------

    all_generators = (
        list(C.values())
        + list(L.values())
        + list(R.values())
        + list(t.values())
        + list(tbar.values())
    )

    assert len(all_generators) == 78

    flattened = sp.Matrix([
        [
            generator[i, j]
            for i in range(27)
            for j in range(27)
        ]
        for generator in all_generators
    ])

    assert flattened.rank() == 78

    return all_generators


# ============================================================
# 6. CONSTRUCT THE CUBIC INVARIANT
# ============================================================

def build_and_verify_cubic(all_generators):

    x = sp.symbols("x0:27")
    vector = sp.Matrix(x)

    Lmat = sp.Matrix(
        3, 3,
        lambda i, j: x[idx_L(i, j)]
    )

    Mmat = sp.Matrix(
        3, 3,
        lambda i, j: x[idx_M(i, j)]
    )

    Nmat = sp.Matrix(
        3, 3,
        lambda i, j: x[idx_N(i, j)]
    )

    # E6 invariant cubic.

    Q = sp.expand(
        -Lmat.det()
        + Mmat.det()
        - Nmat.det()
        - sp.trace(Lmat * Mmat * Nmat)
    )

    poly = sp.Poly(
        Q,
        *x,
        domain=sp.QQ_I
    )

    # --------------------------------------------------------
    # Infinitesimal invariance under all 78 generators
    # --------------------------------------------------------

    for index, generator in enumerate(all_generators):

        delta_x = generator * vector

        variation = sp.expand(
            sum(
                sp.diff(Q, x[i]) * delta_x[i]
                for i in range(27)
            )
        )

        assert variation == 0, (
            "Cubic invariance failure",
            index
        )

    # --------------------------------------------------------
    # Recover symmetric tensor d_ijk
    # --------------------------------------------------------

    # Q = (1/3!) d_ijk x_i x_j x_k

    d = {}

    for exponents, coefficient in poly.terms():

        indices = []

        for i, power in enumerate(exponents):
            indices.extend([i] * power)

        assert len(indices) == 3
        assert len(set(indices)) == 3

        for permutation in set(
            permutations(indices)
        ):

            d[permutation] = coefficient

    # --------------------------------------------------------
    # Tensor normalization
    # d_ikl d_jkl = 10 delta_ij
    # --------------------------------------------------------

    for i in range(27):
        for j in range(27):

            value = sum(
                d.get((i, k, ell), 0)
                * d.get((j, k, ell), 0)

                for k in range(27)
                for ell in range(27)
            )

            expected = 10 if i == j else 0

            assert sp.simplify(
                value - expected
            ) == 0, (i, j, value)

    return Q, d, poly


# ============================================================
# 7. MAIN
# ============================================================

def main():

    print()
    print("V4 E6 CUBIC INVARIANT ENGINE")
    print("=" * 68)

    C, L, R, t, tbar = build_e6_generators()

    print("Constructed generators:")
    print("  SU(3)_C:", len(C))
    print("  SU(3)_L:", len(L))
    print("  SU(3)_R:", len(R))
    print("  t sector:", len(t))
    print("  conjugate t sector:", len(tbar))

    all_generators = verify_e6_brackets(
        C, L, R, t, tbar
    )

    print("PASS: All E6 commutator families.")
    print("PASS: 78 independent generator matrices.")

    Q, d, poly = build_and_verify_cubic(
        all_generators
    )

    print("PASS: Cubic invariant under all 78 generators.")
    print("PASS: Cubic monomials:", len(poly.terms()))
    print("PASS: Nonzero ordered d tensor entries:", len(d))
    print("PASS: d_ikl d_jkl = 10 delta_ij.")

    print()
    print("CUBIC INVARIANT")
    print("-" * 68)
    print("-det(L) + det(M) - det(N) - Tr(L M N)")

    print()
    print("DIMENSION CHECK")
    print("78 = 24 + 27 + 27")
    print("27 = 9 + 9 + 9")

    print()
    print("ALL STAGE 16G CHECKS PASSED.")


if __name__ == "__main__":
    main()
