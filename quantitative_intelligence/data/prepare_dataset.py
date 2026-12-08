"""Dataset preparation runner.

  python -m quantitative_intelligence.data.prepare_dataset \
      --export qi_data/raw/v1_5m \
      --output qi_data/processed/v1_5m \
      --lookback 64 \
      --cost-bps 4.0 \
      --passthrough hmm_p0,...,hmm_p9,rsi,ema20,ema50,atr,volma,vn,vp,an
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .exporter import load_export
from .qi_data import (
    build_causal_features,
    build_event_sequences,
    label_triple_barrier,
)
from .storage import save_dataset


def main():
    parser = argparse.ArgumentParser(
        description="Build the QI v0.1 research dataset from a JS export.")
    parser.add_argument("--export", dest="export_dir", required=True,
                        help="Directory with candles/events/outcomes exports")
    parser.add_argument("--output", required=True,
                        help="Output dataset directory (parquet + manifest)")
    parser.add_argument("--lookback", type=int, default=64)
    parser.add_argument("--cost-bps", type=float, default=0.0)
    parser.add_argument("--atr-period", type=int, default=14)
    parser.add_argument("--symbol", default=None)
    parser.add_argument("--timeframe", default=None)
    parser.add_argument(
        "--passthrough", default="",
        help="Comma-separated precomputed causal feature columns.")
    parser.add_argument("--manifest-extra", default="{}",
                        help="JSON merged into the dataset manifest.")
    args = parser.parse_args()

    passthrough = [c.strip() for c in args.passthrough.split(",") if c.strip()]

    data = load_export(args.export_dir, symbol=args.symbol,
                       timeframe=args.timeframe)
    candles, events, outcomes = (data["candles"], data["events"],
                                 data["outcomes"])

    features = build_causal_features(
        candles, passthrough_cols=passthrough, atr_period=args.atr_period)

    labels = label_triple_barrier(events, candles,
                                  default_cost_bps=args.cost_bps)

    sequences = build_event_sequences(
        features, events, labels=labels, lookback=args.lookback)

    # Persist the sequence tensor inputs as parquet-friendly records:
    # event_features.parquet stores the flattened last-window context plus
    # sequence statistics; the full sequence tensor is stored as .npy.
    seq_dir = Path(args.output)
    seq_dir.mkdir(parents=True, exist_ok=True)
    np.save(seq_dir / "sequences_X.npy", sequences["X"])
    np.save(seq_dir / "sequences_ctx.npy",
            sequences.get("ctx", np.empty((0, 0), np.float32)))
    events_out = pd.DataFrame({
        "event_id": sequences["event_ids"],
        "event_bar_idx": sequences["event_bar_idx"],
        "strategy_id": sequences["strategy_id"],
        "side": sequences["side"],
    })
    labels_out = pd.DataFrame({
        f"label_{k}": v for k, v in sequences.items()
        if k.startswith("label_")
    })
    labels_out.insert(0, "event_id", sequences["event_ids"])

    manifest_extra = json.loads(args.manifest_extra)
    manifest = {
        "dataset_kind": "QI_v0.1",
        "feature_version": "1.0",
        "lookback": args.lookback,
        "cost_bps": args.cost_bps,
        "passthrough": passthrough,
        "n_candles": int(len(candles)),
        "n_events": int(len(events)),
        "n_sequences": int(len(sequences["event_ids"])),
        **manifest_extra,
    }

    save_dataset(
        candles=candles,
        events=events_out.merge(labels_out, on="event_id", how="left"),
        output_dir=args.output,
        outcomes=outcomes if not outcomes.empty else None,
        labels=labels,
        manifest=manifest,
    )

    print(f"[prepare_dataset] candles={len(candles)} "
          f"events={len(events)} sequences={len(sequences['event_ids'])}")
    print(f"[prepare_dataset] wrote {args.output}")


if __name__ == "__main__":
    main()
