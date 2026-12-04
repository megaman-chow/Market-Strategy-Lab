#!/usr/bin/env python3
"""Stage 23: compute full 650x650 Hessians for all 10 vacua."""
import numpy as np
import torch

import v4_e6_650_vacuum_search as vs
import v4_e6_650_vacuum_classify as vc
from v4_e6_650_refine import hessian_np


def main():
    torch.set_default_dtype(torch.float64)
    device = torch.device("cpu")
    E_np, d_np = vs.load_artifacts()
    gens_np = vc.load_generators()
    _, _, potential = vs.make_potential(E_np, d_np, device)

    d184 = np.load("stage184_refined_vacua.npz")
    phis = [d184[f"phi_cluster{i}"] for i in range(9)]
    phis.append(np.load("stage20_vacuum9_polished.npy"))

    out = {}
    for k, phi in enumerate(phis):
        print(f"vacuum {k}: Hessian...", flush=True)
        H = hessian_np(potential, phi, device)
        H = 0.5 * (H + H.T)
        out[f"H{k}"] = H
        np.savez("stage23_hessians.npz", **out)
        print(f"  saved ({k+1}/10)", flush=True)
    print("DONE")


if __name__ == "__main__":
    main()
