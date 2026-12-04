#!/usr/bin/env python3
"""Identify the U(1) stabilizer direction of X_min."""

import numpy as np

import v4_e6_650_projector as proj
import v4_e6_650_invariants as inv_mod
import v4_e6_650_hessian as hess
from v4_e6_650_minimum_classify import load_basis, DIM


def main():
    C, L, R, generators = proj.build_e6_generators()
    gens_np = [inv_mod.to_np(T) for T in generators]
    basis_mats = load_basis(gens_np)
    cstar = np.load("x_min_direction.npy")

    X = np.einsum("a,aij->ij", cstar, basis_mats)

    # M[a,A] = 2Tr(E_a * i[T_A, X])
    M = np.zeros((DIM, 78))
    for A, T in enumerate(gens_np):
        comm = 1j * (T @ X - X @ T)
        M[:, A] = np.einsum(
            "aij,ji->a", basis_mats, comm).real * 2.0

    U, sv, Vt = np.linalg.svd(M)
    print("smallest 6 singular values:")
    for v in sv[-6:]:
        print(f"   {v:.3e}")

    kvec = Vt[-1]          # candidate stabilizer generator
    T_stab = sum(kvec[A] * gens_np[A] for A in range(78))
    resid = np.abs(1j * (T_stab @ X - X @ T_stab)).max()
    print(f"\nkernel vector residual |i[T,X]|_max = {resid:.3e}")

    # sector decomposition of kvec
    sectors = {
        "SU(3)_C (0-7)":   kvec[0:8],
        "SU(3)_L (8-15)":  kvec[8:16],
        "SU(3)_R (16-23)": kvec[16:24],
        "t/tbar (24-77)":  kvec[24:],
    }
    print("\nkernel generator sector weights:")
    for name, w in sectors.items():
        print(f"   {name}: {np.sum(w**2):.4f}")

    # which individual generators dominate
    order = np.argsort(-np.abs(kvec))[:10]
    print("\ntop generator components:")
    labels = ([f"C{i}" for i in range(8)]
              + [f"L{i}" for i in range(8)]
              + [f"R{i}" for i in range(8)]
              + [f"t{i}" for i in range(54)])
    for i in order:
        print(f"   {labels[i]}: {kvec[i]:+.4f}")

    # is it inside SU(3)^3? check commutators with C,L,R
    # block structure: does T_stab preserve L/M/N blocks?
    QL = np.diag([1.0]*9 + [0.0]*18)
    QM = np.diag([0.0]*9 + [1.0]*9 + [0.0]*9)
    QN = np.diag([0.0]*18 + [1.0]*9)
    for name, Q in (("L", QL), ("M", QM), ("N", QN)):
        comm = T_stab @ Q - Q @ T_stab
        print(f"   [T_stab, Q_{name}] max = "
              f"{np.abs(comm).max():.3e}")

    # eigenvalues of T_stab (U(1) should have quantized spectrum)
    ev = np.linalg.eigvalsh(T_stab)
    print("\nT_stab eigenvalues:")
    print("   " + " ".join(f"{v:+.4f}" for v in ev))


if __name__ == "__main__":
    main()
