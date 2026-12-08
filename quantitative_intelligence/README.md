# Quantitative Intelligence (Track A) — v0.1

Research pipeline for strategy decision intelligence: candidate events ->
causal features -> Triple-Barrier labels -> LightGBM baseline / causal
Transformer -> walk-forward & CPCV validation -> advisory shadow logs.

**Nothing here submits orders.** The strategy engine remains the sole
owner of execution and risk.

## Data flow

```
strategy_lab_manager.js                quantitative_intelligence/
─────────────────────                  ─────────────────────────
detectSignals() ──► QIEventRecorder ──► candles/events/outcomes .jsonl
processCandle() ──► actual outcomes        │
                                       exporter.py (validate)
                                       qi_data.py (features, labels,
                                                    sequences)
                                       models/ (lgbm, transformer)
                                       validation/ (walk-forward, CPCV,
                                                     PBO, forensics)
                                       deployment/ (inference, shadow,
                                                     drift)
```

## Usage

1. Export candidates from the running lab (or a fresh backtest):

```bash
curl -X POST http://localhost:3008/api/lab/qi/export \
  -H 'Content-Type: application/json' \
  -d '{"timeframe":"5m","strategy":"v1","limit":1500}'
```

Writes `qi_data/raw/<strategy>_<timeframe>_<ts>/{candles,events,outcomes}.jsonl`.

2. Build the research dataset:

```bash
python -m quantitative_intelligence.data.prepare_dataset \
  --export qi_data/raw/v1_5m_<ts> \
  --output qi_data/processed/v1_5m \
  --lookback 64 --cost-bps 4.0 \
  --passthrough atr,ema20,ema50,rsi,volma,vn,vp,an,hmm_p0,...,hmm_p9
```

3. Train/evaluate: see `models/lgbm_baseline.py`,
   `models/train_transformer.py`, `validation/walk_forward.py`.

## Contracts

- `data/contracts.py` mirrors `quantitative_intelligence_bridge.js`.
  Drift between them is a bug.
- Passthrough features must be causal and confirmed at/before the bar
  they describe (structural pivots shifted to confirmation time).
- `hmm_p0..hmm_p9` must be causal filtered probabilities (sum ≈ 1).
- `label_triple_barrier` is a fixed-barrier benchmark. For strategies
  with trailing exits use `labeling/execution_replay.py` and check
  `labeling/outcome_audit.py` parity before treating labels as
  authoritative.

## Tests

```bash
python -m pytest quantitative_intelligence/tests -q
```

Covers timestamp integrity, feature causality, HMM contract,
same-candle barrier ambiguity, transformer causality, walk-forward
purge/embargo.
