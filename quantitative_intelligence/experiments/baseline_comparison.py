"""Baseline comparison experiment: LightGBM vs causal Transformer.

Both models receive IDENTICAL event populations, labels and
chronological walk-forward splits — computed PER DATASET, because each
export has its own candle timeline (bar indices are not comparable
across timeframes/strategies). Out-of-sample predictions are then
pooled for reporting.

Usage:
  python -m quantitative_intelligence.experiments.baseline_comparison \
      --exports v1_5m=qi_data/raw/v1_5m_...,v2_5m=... \
      --output qi_data/experiments/QI-0001
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quantitative_intelligence.data.exporter import load_export  # noqa: E402
from quantitative_intelligence.data.qi_data import (  # noqa: E402
    build_causal_features,
    build_event_sequences,
    label_triple_barrier,
)
from quantitative_intelligence.labeling.actual_labels import (  # noqa: E402
    labels_from_outcomes,
    merge_label_sources,
)
from quantitative_intelligence.experiments.registry import (  # noqa: E402
    ExperimentRegistry,
    create_manifest,
)
from quantitative_intelligence.models.lgbm_baseline import (  # noqa: E402
    make_design_matrix,
    train_lgbm_baseline,
)
from quantitative_intelligence.models.train_transformer import (  # noqa: E402
    train_transformer,
)
from quantitative_intelligence.validation.performance import (  # noqa: E402
    decision_metrics,
    returns_metrics,
)
from quantitative_intelligence.validation.walk_forward import (  # noqa: E402
    chronological_walk_forward,
)

PASSTHROUGH_DEFAULT = "atr,ema20,ema50,rsi,volma,vn,vp,an"
THRESHOLDS = (0.55, 0.60)


def build_dataset_sequences(export_specs, lookback, cost_bps, passthrough,
                            label_source="benchmark"):
    """Return {name: sequence_dict} — one entry per export.

    label_source: 'benchmark' (fixed-barrier), 'actual' (real JS
    outcomes only), 'hybrid' (actual where the engine traded,
    benchmark for vetoed candidates).
    """
    datasets = {}
    for spec in export_specs:
        name, _, path = spec.partition("=")
        data = load_export(path)
        feats = build_causal_features(
            data["candles"], passthrough_cols=passthrough)

        if label_source == "benchmark":
            labels = label_triple_barrier(
                data["events"], data["candles"],
                default_cost_bps=cost_bps)
        else:
            bench = label_triple_barrier(
                data["events"], data["candles"],
                default_cost_bps=cost_bps)
            actual = labels_from_outcomes(
                data["events"], data["outcomes"], data["candles"],
                cost_bps=cost_bps)
            labels = merge_label_sources(actual, bench, mode=label_source)

        seq = build_event_sequences(
            feats, data["events"], labels=labels, lookback=lookback)

        # Drop events without usable labels (unfilled/open in 'actual'
        # mode, or missing label_end_idx needed for walk-forward purge).
        y = pd.to_numeric(pd.Series(seq["label_y_tp"]), errors="coerce")
        le = pd.to_numeric(pd.Series(seq["label_end_idx"]), errors="coerce")
        keep = (y.notna() & le.notna()).to_numpy()
        if keep.sum() < len(keep):
            for key, val in list(seq.items()):
                if isinstance(val, np.ndarray) and len(val) == len(keep):
                    seq[key] = val[keep]
            print(f"[data] {name}: dropped {int((~keep).sum())} "
                  f"unlabeled events", flush=True)
        datasets[name] = seq
        print(f"[data] {name}: {len(seq['event_ids'])} sequences "
              f"({label_source} labels)", flush=True)
    return datasets


def dataset_splits(seq, n_splits, embargo_bars, min_train):
    meta = pd.DataFrame({
        "event_bar_idx": seq["event_bar_idx"],
        "label_end_idx": seq["label_end_idx"],
    })
    return chronological_walk_forward(
        meta, n_splits=n_splits, embargo_bars=embargo_bars,
        minimum_train_events=min_train)


def lgbm_predict(bundle, seq, val_idx, mode):
    Xv = make_design_matrix(seq, val_idx, mode=mode)
    prob = bundle["classifier"].predict_proba(Xv)[:, 1]
    return prob


def transformer_predict(model, stats, seq, val_idx):
    import torch
    device = next(model.parameters()).device
    Xv = seq["X"][val_idx]
    mean = stats["feature_mean"]
    std = stats["feature_std"]
    Xn = np.nan_to_num((Xv - mean) / std,
                       nan=0.0, posinf=0.0, neginf=0.0)
    strat = seq.get("strategy", seq.get("strategy_id"))
    lut = {s: j for j, s in enumerate(stats["strategy_vocab"])}
    sc = np.array([lut.get(str(x), 0) for x in strat[val_idx]])
    sd = seq["side"][val_idx]
    ctx = seq.get("ctx")
    c = (np.nan_to_num(ctx[val_idx].astype(np.float32), nan=0.0)
         if ctx is not None else None)
    model.eval()
    with torch.no_grad():
        logits, mu, ls = model(
            torch.from_numpy(Xn).to(device),
            torch.from_numpy(sc).to(device),
            torch.from_numpy(sd).to(device),
            torch.from_numpy(c).to(device) if c is not None else None)
        return torch.sigmoid(logits).cpu().numpy()


def run_experiment(datasets, splits_by_name, model_fns,
                   ckpt_dir=None, transformer_epochs=15):
    """model_fns: {name: callable(seq, train_idx, val_idx, tag) ->
    (predict_fn(seq, val_idx) -> probs)}. Returns pooled OOS results."""
    oos = {name: {"p": [], "y": [], "r": []} for name in model_fns}
    oos["all_candidates"] = {"p": [], "y": [], "r": []}

    for ds_name, seq in datasets.items():
        splits = splits_by_name.get(ds_name, [])
        if not splits:
            print(f"[split] {ds_name}: no valid splits", flush=True)
            continue
        print(f"[split] {ds_name}: {len(splits)} splits", flush=True)

        for sp in splits:
            tr, va = sp["train_idx"], sp["val_idx"]
            y_va = seq["label_y_tp"][va].astype(int)
            r_va = seq["label_net_return_r"][va]
            oos["all_candidates"]["y"].append(y_va)
            oos["all_candidates"]["r"].append(r_va)

            for mname, mfn in model_fns.items():
                predict_fn = mfn(seq, tr, va, f"{ds_name}_s{sp['split']}")
                oos[mname]["p"].append(predict_fn(seq, va))
                oos[mname]["y"].append(y_va)
                oos[mname]["r"].append(r_va)

    results = {}
    for name, acc in oos.items():
        if not acc["y"]:
            continue
        y = np.concatenate(acc["y"])
        r = np.concatenate(acc["r"])
        entry = {"n_oos": int(len(y)),
                 "all_candidates": returns_metrics(r)}
        if name != "all_candidates":
            p = np.concatenate(acc["p"])
            for t in THRESHOLDS:
                entry[f"metrics@{t}"] = decision_metrics(y, p, r,
                                                          threshold=t)
        results[name] = entry
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exports", required=True,
                    help="Comma-separated name=path pairs")
    ap.add_argument("--output", required=True)
    ap.add_argument("--lookback", type=int, default=64)
    ap.add_argument("--cost-bps", type=float, default=4.0)
    ap.add_argument("--n-splits", type=int, default=5)
    ap.add_argument("--embargo-bars", type=int, default=0)
    ap.add_argument("--min-train", type=int, default=20)
    ap.add_argument("--passthrough", default=PASSTHROUGH_DEFAULT)
    ap.add_argument("--label-source", default="benchmark",
                    choices=["benchmark", "actual", "hybrid"])
    ap.add_argument("--transformer-epochs", type=int, default=15)
    ap.add_argument("--skip-transformer", action="store_true")
    ap.add_argument("--skip-lgbm-agg", action="store_true")
    ap.add_argument("--experiment-id", default="QI-0001")
    args = ap.parse_args()

    passthrough = [c.strip() for c in args.passthrough.split(",")
                   if c.strip()]
    export_specs = [s.strip() for s in args.exports.split(",")
                    if s.strip()]

    datasets = build_dataset_sequences(export_specs, args.lookback,
                                       args.cost_bps, passthrough,
                                       label_source=args.label_source)
    total = sum(len(s["event_ids"]) for s in datasets.values())
    print(f"[data] pooled sequences: {total}", flush=True)

    splits_by_name = {}
    for name, seq in datasets.items():
        try:
            splits_by_name[name] = dataset_splits(
                seq, args.n_splits, args.embargo_bars, args.min_train)
        except ValueError as e:
            print(f"[split] {name}: {e}", flush=True)
            splits_by_name[name] = []

    ckpt_dir = Path(args.output) / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    model_fns = {}

    def make_lgbm(mode):
        def fn(seq, tr, va, tag):
            bundle = train_lgbm_baseline(seq, tr, va, mode=mode)
            return lambda s, v: lgbm_predict(bundle, s, v, mode)
        return fn

    model_fns["lgbm_last"] = make_lgbm("last")
    if not args.skip_lgbm_agg:
        model_fns["lgbm_agg"] = make_lgbm("agg")

    if not args.skip_transformer:
        def t_fn(seq, tr, va, tag):
            ckpt = ckpt_dir / f"transformer_{tag}.pt"
            model, stats = train_transformer(
                seq, tr, va, str(ckpt),
                epochs=args.transformer_epochs, batch_size=16)
            return lambda s, v: transformer_predict(model, stats, s, v)
        model_fns["transformer"] = t_fn

    results = run_experiment(datasets, splits_by_name, model_fns)

    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    (out / "comparison_results.json").write_text(
        json.dumps(results, indent=2, default=str), encoding="utf-8")

    manifest = create_manifest(
        experiment_id=args.experiment_id,
        track="QUANTITATIVE_INTELLIGENCE",
        code_commit="worktree",
        dataset_version="v1v2_5m15m1h_1500bars",
        feature_version="1.0",
        model_version="lgbm+transformer-v0.1",
        random_seed=42,
        validation_method="WALK_FORWARD_PER_DATASET",
        label_source=args.label_source,
        n_datasets=len(datasets),
        n_sequences=total,
        results=results,
        status="RESEARCH",
    )
    ExperimentRegistry(out / "registry.jsonl").register(manifest)

    for name, res in results.items():
        line = f"[result] {name}: n={res['n_oos']}"
        if "metrics@0.6" in res:
            m = res["metrics@0.6"]
            line += (f" accepted={m['accepted']} "
                     f"meanR={m['accepted_mean_r']:.3f} "
                     f"totR={m['accepted_total_r']:.2f}")
        print(line, flush=True)
    print(f"[done] wrote {out}", flush=True)


if __name__ == "__main__":
    main()
