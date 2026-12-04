"""Stage 20c — merge band results into transition network deliverables.

Inputs: stage20b_shards/shard*.json + *_paths.npz
Outputs:
  stage20_transition_network.json   (per-pair records)
  stage20_transition_paths.npz      (all band image paths)
  stage20_saddle_catalog.json       (ridge-top catalog: Vs, hessian index)
  stage20_barrier_matrix.npy        (directed barrier matrix)
  stage20_summary.txt               (human-readable report)
"""
import glob
import json
import numpy as np

OUT_DIR = "stage20b_shards"


def main():
    allres = []
    paths = {}
    for fn in sorted(glob.glob(f"{OUT_DIR}/shard*.json")):
        allres += json.load(open(fn))["results"]
    for fn in sorted(glob.glob(f"{OUT_DIR}/shard*_paths.npz")):
        pp = np.load(fn)
        for k in pp.files:
            a, b = k.replace("pair_", "").split("_")
            paths[(int(a), int(b))] = pp[k]
    allres.sort(key=lambda r: tuple(r["pair"]))

    # energies for 10 nodes
    rep = json.load(open("stage184_refined_vacua.json"))
    energies = {e["cluster"]: e["energy_refined"] for e in rep}
    v9 = np.load("stage20_vacuum9.npz")
    energies[9] = float(v9["energy"])
    NV = len(energies)

    # ---- transition network json ----
    with open("stage20_transition_network.json", "w") as f:
        json.dump({"method": "LBFGS band, 24 images, pinned ends",
                   "pairs": allres}, f, indent=2)

    # ---- paths npz ----
    np.savez_compressed(
        "stage20_transition_paths.npz",
        **{f"pair_{a}_{b}": paths[(a, b)]
           for (a, b) in sorted(paths)})

    # ---- ridge/saddle catalog ----
    cat = []
    for r in allres:
        i, j = r["pair"]
        cat.append({
            "pair": [i, j],
            "Vs_band": r["Vs_band"],
            "climb_idx": r["climb_idx"],
            "barrier_i_to_j": r["barrier_i_to_j"],
            "barrier_j_to_i": r["barrier_j_to_i"],
            "n_interior_maxima": r["n_interior_maxima"],
            "near_vacua": r["near_vacua"],
            "hessian_at_max": r["hessian_at_max"],
            "stationary_verified": False,
            "note": "band max image is not a verified stationary "
                    "saddle; Hessian index is indicative only"})
    with open("stage20_saddle_catalog.json", "w") as f:
        json.dump({"saddles": cat}, f, indent=2)

    # ---- directed barrier matrix ----
    B = np.full((NV, NV), np.nan)
    for r in allres:
        i, j = r["pair"]
        B[i, j] = r["barrier_i_to_j"]
        B[j, i] = r["barrier_j_to_i"]
    np.save("stage20_barrier_matrix.npy", B)

    # ---- summary ----
    lines = []
    lines.append("STAGE 20 — VACUUM TRANSITION NETWORK (band method)")
    lines.append("=" * 60)
    lines.append(f"pairs computed: {len(allres)} / 45")
    lines.append("")
    lines.append("Vacuum energies:")
    for k in sorted(energies):
        lines.append(f"  node {k}: V = {energies[k]:.6f}")
    lines.append("")
    lines.append("Per-pair band barriers (Vs_band - endpoint):")
    hdr = f"{'pair':>8} {'Vs_band':>10} {'bar_i->j':>10} " \
          f"{'bar_j->i':>10} {'#max':>4} {'nearVac':>8} {'neg':>4}"
    lines.append(hdr)
    for r in allres:
        i, j = r["pair"]
        neg = r["hessian_at_max"].get("neg", "?")
        lines.append(
            f"({i:>2},{j:>2}) {r['Vs_band']:>10.6f} "
            f"{r['barrier_i_to_j']:>10.5f} "
            f"{r['barrier_j_to_i']:>10.5f} "
            f"{r['n_interior_maxima']:>4} "
            f"{str(r['near_vacua']):>8} {str(neg):>4}")
    lines.append("")
    lines.append("CAVEATS:")
    lines.append("- Vs_band is the max along a 24-image LBFGS band;")
    lines.append("  it upper-bounds the true saddle energy and the")
    lines.append("  max image is NOT a verified stationary point.")
    lines.append("- Pairs with n_interior_maxima > 0 or near_vacua")
    lines.append("  nonempty likely route through intermediate vacua.")
    lines.append("- Cluster 6 retains its documented ~3e-8 gradient")
    lines.append("  floor from Stage 18.4.")
    with open("stage20_summary.txt", "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:8]))
    print(f"... wrote stage20_transition_network.json, "
          f"stage20_transition_paths.npz, "
          f"stage20_saddle_catalog.json, "
          f"stage20_barrier_matrix.npy, stage20_summary.txt")


if __name__ == "__main__":
    main()
