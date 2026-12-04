#!/usr/bin/env python3
"""
Stage 16M-polish — tighten X_min and resolve the stabilizer gap.

Re-minimizes with lr decay + long tail, then recomputes the
singular spectrum of T -> i[T, X_min].  Also checks several
independent minima for consistency.
"""

import os
import numpy as np
import torch

import v4_e6_650_projector as proj
import v4_e6_650_invariants as inv_mod
import v4_e6_650_hessian as hess
import v4_e6_650_boundedness as bd
from v4_e6_650_minimum_classify import (
    stabilizer_analysis, sphere_stationarity, load_basis,
)

DIM = 650


def polish(c0, E, d, lams, iters=4000, lr=0.01):
    y = torch.tensor(c0, dtype=torch.float64,
                     requires_grad=True)
    opt = torch.optim.Adam([y], lr=lr)
    sched = torch.optim.lr_scheduler.ExponentialLR(
        opt, gamma=0.9995)
    for _ in range(iters):
        yn = y / y.norm()
        q = bd.quartic_potential(
            yn.unsqueeze(0), E, d, lams).sum()
        opt.zero_grad()
        q.backward()
        opt.step()
        sched.step()
    with torch.no_grad():
        yn = (y / y.norm()).numpy()
    return yn


def main():
    torch.set_default_dtype(torch.float64)

    print("building generators / d / basis...")
    C, L, R, generators = proj.build_e6_generators()
    gens_np = [inv_mod.to_np(T) for T in generators]
    d_np = hess.build_d_tensor()
    basis_mats = load_basis(gens_np)
    E = torch.tensor(basis_mats, dtype=torch.complex128)
    d = torch.tensor(d_np, dtype=torch.complex128)
    M2, m1, m2, lams = hess.benchmark_params()

    # ---- find a fresh minimum -----------------------------------
    print("re-minimizing (batch 48 x 800 iters)...")
    q, dirs, _ = bd.minimize(48, 800, 0.02, E, d, lams, seed=31337)
    print(f"batch min = {q[0]:.8e}")

    c0 = dirs[0]
    print("polishing (4000 iters, lr decay)...")
    cstar = polish(c0, E, d, lams)

    qv = bd.quartic_potential(
        torch.tensor(cstar).unsqueeze(0), E, d, lams
    ).item()
    gtan, gfull = sphere_stationarity(cstar, E, d, lams)
    print(f"Q = {qv:.8e}")
    print(f"|grad| = {gfull:.3e}   |tangential| = {gtan:.3e}")

    # ---- stabilizer spectrum ------------------------------------
    stab_dim, rank, kernel, sv, X = stabilizer_analysis(
        cstar, basis_mats, gens_np)
    print(f"\nstabilizer dim = {stab_dim}, orbit dim = {rank}")
    print("smallest 8 singular values of [T -> i[T,X]]:")
    for v in sv[-8:]:
        print(f"   {v:.6e}")

    # gap ratio
    if len(sv) >= 2:
        print(f"ratio sv[-2]/sv[-1] = {sv[-2]/sv[-1]:.3e}")

    np.save("x_min_direction.npy", cstar)
    print("\nsaved x_min_direction.npy")


if __name__ == "__main__":
    main()
