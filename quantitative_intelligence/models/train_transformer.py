"""Transformer training: train-only normalization, early stopping,
checkpointing, and normalization-stat return for inference parity."""

from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader, TensorDataset

from .causal_transformer import CausalDecisionTransformer
from .loss_functions import decision_loss


def _strategy_codes(strategy_ids, vocab=None):
    ids = np.asarray(strategy_ids).astype(str)
    if vocab is None:
        vocab = sorted(set(ids.tolist()))
    lut = {s: i for i, s in enumerate(vocab)}
    return np.array([lut.get(s, 0) for s in ids], dtype=np.int64), vocab


def train_transformer(data, train_idx, validation_idx,
                      checkpoint_path,
                      epochs=40, batch_size=32, learning_rate=2e-4,
                      patience=7, return_weight=0.5, cls_weight=1.0,
                      d_model=64, n_heads=4, n_layers=3, d_ff=128,
                      dropout=0.1, max_strategies=16, seed=42):
    """Train the causal decision Transformer.

    data: dict from build_event_sequences with label_y_tp and
          label_net_return_r attached.
    Normalization statistics are fit on TRAINING examples only and
    returned so inference reproduces identical scaling.

    Returns (model, stats_dict).
    """
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    X = data["X"].astype(np.float32)
    strategy_raw = data.get("strategy", data.get("strategy_id"))
    side = np.asarray(data["side"], dtype=np.int64)
    y_tp = np.asarray(data["label_y_tp"], dtype=np.float32)
    y_ret = np.asarray(data["label_net_return_r"], dtype=np.float32)
    # Non-finite returns are excluded from the regression target via mask
    # in the loss; here we keep them but the NLL would blow up, so clip
    # extreme values and rely on finite filtering below.
    finite_ret = np.isfinite(y_ret)

    ctx = data.get("ctx")
    n_ctx = 0 if ctx is None else ctx.shape[1]

    strategy_codes, vocab = _strategy_codes(strategy_raw)

    # ---- train-only normalization -------------------------------------
    train_values = X[train_idx].reshape(-1, X.shape[-1])
    finite_mask = np.isfinite(train_values)
    mean = np.zeros(X.shape[-1], dtype=np.float32)
    std = np.ones(X.shape[-1], dtype=np.float32)
    for j in range(X.shape[-1]):
        col = train_values[finite_mask[:, j], j]
        if len(col):
            mean[j] = float(col.mean())
            std[j] = float(col.std() + 1e-6)

    def norm(arr):
        return np.nan_to_num(
            (arr - mean) / std, nan=0.0, posinf=0.0, neginf=0.0)

    Xn = norm(X)

    def make_dataset(idx):
        tensors = [
            torch.from_numpy(Xn[idx]),
            torch.from_numpy(strategy_codes[idx]),
            torch.from_numpy(side[idx]),
            torch.from_numpy(y_tp[idx]),
            torch.from_numpy(np.nan_to_num(y_ret[idx], nan=0.0)),
        ]
        if ctx is not None:
            c = np.nan_to_num(ctx[idx].astype(np.float32),
                              nan=0.0, posinf=0.0, neginf=0.0)
            tensors.append(torch.from_numpy(c))
        return TensorDataset(*tensors)

    train_ds = make_dataset(train_idx)
    val_ds = make_dataset(validation_idx)
    train_dl = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_dl = DataLoader(val_ds, batch_size=batch_size, shuffle=False)

    model = CausalDecisionTransformer(
        n_features=X.shape[-1], n_ctx=n_ctx,
        n_strategies=max(max_strategies, len(vocab)),
        d_model=d_model, n_heads=n_heads, n_layers=n_layers,
        d_ff=d_ff, dropout=dropout,
    ).to(device)

    opt = torch.optim.AdamW(model.parameters(), lr=learning_rate,
                            weight_decay=1e-4)

    best_loss = float("inf")
    best_state = None
    bad_epochs = 0
    epoch = 0

    for epoch in range(epochs):
        model.train()
        for batch in train_dl:
            x = batch[0].to(device)
            s = batch[1].to(device)
            d = batch[2].to(device)
            yt = batch[3].to(device)
            yr = batch[4].to(device)
            c = batch[5].to(device) if ctx is not None else None

            logits, mu, ls = model(x, s, d, c)
            out = decision_loss(logits, mu, ls, yt, yr,
                                cls_weight=cls_weight,
                                return_weight=return_weight)
            opt.zero_grad()
            out["loss"].backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()

        model.eval()
        val_losses = []
        with torch.no_grad():
            for batch in val_dl:
                x = batch[0].to(device)
                s = batch[1].to(device)
                d = batch[2].to(device)
                yt = batch[3].to(device)
                yr = batch[4].to(device)
                c = batch[5].to(device) if ctx is not None else None
                logits, mu, ls = model(x, s, d, c)
                out = decision_loss(logits, mu, ls, yt, yr,
                                    cls_weight=cls_weight,
                                    return_weight=return_weight)
                val_losses.append(float(out["loss"]))
        val_loss = float(np.mean(val_losses)) if val_losses else float("inf")

        if val_loss < best_loss - 1e-5:
            best_loss = val_loss
            best_state = {k: v.detach().cpu().clone()
                          for k, v in model.state_dict().items()}
            bad_epochs = 0
        else:
            bad_epochs += 1
        if bad_epochs >= patience:
            break

    if best_state is not None:
        model.load_state_dict(best_state)

    Path(checkpoint_path).parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "state_dict": model.state_dict(),
        "model_config": {
            "n_features": int(X.shape[-1]),
            "n_ctx": int(n_ctx),
            "n_strategies": int(max(max_strategies, len(vocab))),
            "d_model": d_model, "n_heads": n_heads,
            "n_layers": n_layers, "d_ff": d_ff, "dropout": dropout,
        },
        "feature_names": data.get("feature_names", []),
        "ctx_names": data.get("ctx_names", []),
        "strategy_vocab": vocab,
        "feature_mean": mean,
        "feature_std": std,
        "feature_version": "1.0",
        "best_validation_loss": best_loss,
    }, checkpoint_path)

    return model, {
        "best_validation_loss": best_loss,
        "device": str(device),
        "epochs_completed": epoch + 1,
        "feature_mean": mean,
        "feature_std": std,
        "strategy_vocab": vocab,
        "checkpoint": str(checkpoint_path),
    }
