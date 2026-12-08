"""Inference: load a trained checkpoint and produce advisory predictions.

Predictions are (win_probability, mu_return, sigma_return) per candidate
event. They are advisory only — no sizing, no order control.
"""

import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quantitative_intelligence.models.causal_transformer import (  # noqa: E402
    CausalDecisionTransformer,
)


class QIInferencer:
    def __init__(self, checkpoint_path, device=None):
        ckpt = torch.load(checkpoint_path, map_location="cpu",
                          weights_only=False)
        self.device = torch.device(
            device or ("cuda" if torch.cuda.is_available() else "cpu"))
        cfg = ckpt["model_config"]
        self.model = CausalDecisionTransformer(
            n_features=cfg["n_features"], n_ctx=cfg.get("n_ctx", 0),
            n_strategies=cfg["n_strategies"], d_model=cfg["d_model"],
            n_heads=cfg["n_heads"], n_layers=cfg["n_layers"],
            d_ff=cfg["d_ff"], dropout=cfg.get("dropout", 0.0),
        ).to(self.device)
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()

        self.feature_mean = np.asarray(ckpt["feature_mean"], np.float32)
        self.feature_std = np.asarray(ckpt["feature_std"], np.float32)
        self.strategy_vocab = list(ckpt.get("strategy_vocab", []))
        self.strategy_lut = {s: i for i, s in enumerate(self.strategy_vocab)}
        self.n_ctx = cfg.get("n_ctx", 0)
        self.feature_names = ckpt.get("feature_names", [])
        self.ctx_names = ckpt.get("ctx_names", [])

    def _encode(self, strategy_ids, sides):
        codes = np.array(
            [self.strategy_lut.get(str(s), 0) for s in strategy_ids],
            dtype=np.int64)
        return codes, np.asarray(sides, dtype=np.int64)

    @torch.no_grad()
    def predict(self, X: np.ndarray, strategy_ids, sides,
                ctx: np.ndarray = None, batch_size: int = 64) -> dict:
        """X: [n, lookback, n_features] raw (unnormalized) features."""
        X = np.asarray(X, dtype=np.float32)
        n = X.shape[0]
        mean = self.feature_mean
        std = self.feature_std
        Xn = np.nan_to_num((X - mean) / std,
                           nan=0.0, posinf=0.0, neginf=0.0)

        strat_codes, side_arr = self._encode(strategy_ids, sides)
        use_ctx = ctx is not None and self.n_ctx > 0
        if use_ctx:
            ctx = np.nan_to_num(np.asarray(ctx, np.float32),
                                nan=0.0, posinf=0.0, neginf=0.0)

        probs, mus, sigmas = [], [], []
        for start in range(0, n, batch_size):
            sl = slice(start, min(start + batch_size, n))
            xb = torch.from_numpy(Xn[sl]).to(self.device)
            sb = torch.from_numpy(strat_codes[sl]).to(self.device)
            db = torch.from_numpy(side_arr[sl]).to(self.device)
            cb = (torch.from_numpy(ctx[sl]).to(self.device)
                  if use_ctx else None)
            logits, mu, ls = self.model(xb, sb, db, cb)
            probs.append(torch.sigmoid(logits).cpu().numpy())
            mus.append(mu.cpu().numpy())
            sigmas.append(np.exp(np.clip(ls.cpu().numpy(), -5, 5)))

        return {
            "win_probability": np.concatenate(probs),
            "mu_return": np.concatenate(mus),
            "sigma_return": np.concatenate(sigmas),
        }
