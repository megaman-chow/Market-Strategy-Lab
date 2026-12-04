
from __future__ import annotations

import sympy as sp

from v4_matrix_algebra import compact_su_generators

I = sp.I


def matrix_unit(n, i, j):
    m = sp.zeros(n, n)
    m[i, j] = 1
    return m


def inner(a, b):
    return sp.simplify(-2 * sp.trace(a * b))


def is_zero_matrix(m):
    return all(sp.simplify(x) == 0 for x in m)


def embed_block(m, total_dim, offset):
    if m.rows != m.cols:
        raise ValueError("Matrix must be square.")

    if offset < 0 or offset + m.rows > total_dim:
        raise ValueError("Block outside target matrix.")

    result = sp.zeros(total_dim, total_dim)
    result[
        offset:offset + m.rows,
        offset:offset + m.cols
    ] = m

    return result


def build_su_blocks(block_sizes=(3, 3, 3)):
    """
    Construct:
        su(p) + su(q) + su(r) inside su(p+q+r).
    """

    if len(block_sizes) != 3 or any(
        not isinstance(n, int) or isinstance(n, bool) or n < 2
        for n in block_sizes
    ):
        raise ValueError("Three integer block sizes >= 2 required.")

    total = sum(block_sizes)
    offsets = []
    cursor = 0

    for size in block_sizes:
        offsets.append(cursor)
        cursor += size

    generators = []
    labels = []
    sectors = {}

    for sector, size, offset in zip(
        ("F", "G", "W"), block_sizes, offsets
    ):
        local_gens, local_labels = compact_su_generators(size)
        indices = []

        for g, label in zip(local_gens, local_labels):
            indices.append(len(generators))
            generators.append(embed_block(g, total, offset))
            labels.append(f"{sector}_{label}")

        sectors[sector] = [generators[i] for i in indices]

    return generators, labels, sectors, offsets, total


def build_central_u1(block_sizes, total):
    """
    Construct two orthonormal block-scalar,
    traceless U(1) generators.
    """

    p, q, r = block_sizes

    def block_diagonal(values):
        diagonal = []

        for size, value in zip(block_sizes, values):
            diagonal.extend([I * sp.Rational(value)] * size)

        return sp.diag(*diagonal)

    d1 = block_diagonal((
        sp.Rational(1, p),
        -sp.Rational(1, q),
        0
    ))

    d2 = block_diagonal((
        sp.Rational(1, p),
        sp.Rational(1, q),
        -sp.Rational(2, r)
    ))

    d1 = d1 / sp.sqrt(inner(d1, d1))

    # Exact Gram-Schmidt orthogonalization.
    d2 = sp.simplify(d2 - inner(d1, d2) * d1)
    d2 = d2 / sp.sqrt(inner(d2, d2))

    return [d1, d2]


def build_offdiagonal(block_sizes, offsets, total):
    """
    Construct all real anti-Hermitian off-diagonal blocks.

    Each block pair has:
        2 * p * q real generators.
    """

    generators = []
    labels = []
    pair_info = []

    for bi in range(3):
        for bj in range(bi + 1, 3):

            start = len(generators)

            for i in range(
                offsets[bi],
                offsets[bi] + block_sizes[bi]
            ):
                for j in range(
                    offsets[bj],
                    offsets[bj] + block_sizes[bj]
                ):
                    eij = matrix_unit(total, i, j)
                    eji = matrix_unit(total, j, i)

                    generators.append((eij - eji) / 2)
                    labels.append(f"X_{bi}{bj}_R_{i}_{j}")

                    generators.append(
                        I * (eij + eji) / 2
                    )
                    labels.append(f"X_{bi}{bj}_I_{i}_{j}")

            real_dimension = len(generators) - start

            pair_info.append({
                "blocks": (bi, bj),
                "real_dimension": real_dimension,
                "complex_dimension":
                    block_sizes[bi] * block_sizes[bj]
            })

    return generators, labels, pair_info


def check_basis(basis, name):
    for i, a in enumerate(basis):

        if sp.simplify(sp.trace(a)) != 0:
            return False, f"{name}: generator {i} not traceless."

        if not is_zero_matrix(a.conjugate().T + a):
            return False, f"{name}: generator {i} not anti-Hermitian."

    for i, a in enumerate(basis):
        for j, b in enumerate(basis):

            expected = 1 if i == j else 0

            if sp.simplify(inner(a, b) - expected) != 0:
                return False, f"{name}: normalization failure at {i},{j}."

    return True, f"{name}: basis verified."


def project(matrix, basis):
    coefficients = [inner(b, matrix) for b in basis]

    reconstructed = sp.zeros(matrix.rows, matrix.cols)

    for coefficient, generator in zip(coefficients, basis):
        if coefficient != 0:
            reconstructed += coefficient * generator

    return reconstructed


def check_closure(basis, name):

    for i, a in enumerate(basis):
        for j in range(i + 1, len(basis)):

            comm = a * basis[j] - basis[j] * a
            reconstructed = project(comm, basis)

            if not is_zero_matrix(comm - reconstructed):
                return False, f"{name}: closure failure at {i},{j}."

    count = len(basis) * (len(basis) - 1) // 2

    return True, f"{name}: all {count} commutators close."


def check_cross_commutators(sectors):

    names = list(sectors)

    for i in range(len(names)):
        for j in range(i + 1, len(names)):

            for a in sectors[names[i]]:
                for b in sectors[names[j]]:

                    if not is_zero_matrix(a * b - b * a):
                        return False, (
                            f"{names[i]} and {names[j]} do not commute."
                        )

    return True, "F, G and W commute pairwise."


def check_complement_invariant(subgroup, complement):

    count = 0

    for h in subgroup:
        for x in complement:

            comm = h * x - x * h
            reconstructed = project(comm, complement)

            if not is_zero_matrix(comm - reconstructed):
                return False, "Complement is not invariant."

            count += 1

    return True, f"Complement invariant under {count} brackets."


def run_embedding(block_sizes=(3, 3, 3)):

    sub, sub_labels, sectors, offsets, total = build_su_blocks(
        block_sizes
    )

    central = build_central_u1(block_sizes, total)

    offdiag, offdiag_labels, pair_info = build_offdiagonal(
        block_sizes, offsets, total
    )

    su3_product = sub
    extended_subgroup = sub + central
    full_basis = sub + central + offdiag

    expected_total = total**2 - 1
    expected_sub = sum(n**2 - 1 for n in block_sizes)
    expected_offdiag = 2 * sum(
        block_sizes[i] * block_sizes[j]
        for i in range(3)
        for j in range(i + 1, 3)
    )

    if len(full_basis) != expected_total:
        raise RuntimeError("Parent-group dimension mismatch.")

    if len(su3_product) != expected_sub:
        raise RuntimeError("Subgroup dimension mismatch.")

    tests = []

    tests.append((
        "SU block basis",
        *check_basis(su3_product, "SU blocks")
    ))

    tests.append((
        "Central U(1) basis",
        *check_basis(central, "Central U(1)")
    ))

    tests.append((
        "Off-diagonal basis",
        *check_basis(offdiag, "Off-diagonal")
    ))

    tests.append((
        "Complete parent basis",
        *check_basis(full_basis, "SU total")
    ))

    tests.append((
        "Cross-sector commutation",
        *check_cross_commutators(sectors)
    ))

    tests.append((
        "SU product closure",
        *check_closure(su3_product, "SU product")
    ))

    tests.append((
        "Extended subgroup closure",
        *check_closure(extended_subgroup, "Extended subgroup")
    ))

    tests.append((
        "Complement representation",
        *check_complement_invariant(extended_subgroup, offdiag)
    ))

    tests.append((
        "Complete SU algebra closure",
        *check_closure(full_basis, "SU parent")
    ))

    print("\nV4 ALGEBRA EMBEDDING ENGINE")
    print("=" * 65)

    print(f"Parent group: SU({total})")
    print(f"Parent dimension: {expected_total}")
    print(f"Parent rank: {total - 1}")

    print("\nSubgroup:")
    print("SU(%d) x SU(%d) x SU(%d)" % block_sizes)
    print("Subgroup dimension:", expected_sub)
    print("Subgroup rank:", sum(n - 1 for n in block_sizes))

    print("\nExtended subgroup:")
    print("S(U(%d) x U(%d) x U(%d))" % block_sizes)
    print("Extended dimension:", len(extended_subgroup))

    print("\nComplement:")
    print("Central U(1) directions:", len(central))
    print("Off-diagonal generators:", len(offdiag))
    print("Complement to SU product:", len(central) + len(offdiag))
    print("Complement to extended subgroup:", len(offdiag))

    print("\nOff-diagonal representation blocks:")

    for item in pair_info:
        print(
            "Blocks", item["blocks"],
            ":", item["real_dimension"], "real generators",
            "=", item["complex_dimension"], "complex + conjugate"
        )

    print("\nVALIDATION")

    for name, passed, detail in tests:

        print(("PASS" if passed else "FAIL") + ": " + name)
        print("     ", detail)

    if not all(passed for _, passed, _ in tests):
        raise RuntimeError("Embedding validation failed.")

    print("\nAll embedding checks passed.")

    return {
        "sectors": sectors,
        "subgroup": extended_subgroup,
        "central": central,
        "offdiagonal": offdiag,
        "full_basis": full_basis,
        "pair_info": pair_info
    }


if __name__ == "__main__":
    run_embedding((3, 3, 3))
