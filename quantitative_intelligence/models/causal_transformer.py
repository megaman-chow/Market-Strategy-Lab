"""Causal financial Transformer with dual decision heads.

Architecture (deliberately modest):
  - input projection + causal Conv1d smoothing
  - strategy-id and direction embeddings added per position
  - Pre-LayerNorm transformer blocks with causal RoPE attention
  - binary classification head -> P(TP first | X)
  - probabilistic regression head -> (mu_R, sigma_R)

The model is advisory only: it does not size positions or alter exits.
"""

import torch
import torch.nn as nn

from .attention import CausalMultiHeadAttention, apply_rope  # noqa: F401


class CausalConv1d(nn.Module):
    """Conv1d that pads only on the left — output at t sees <= t."""

    def __init__(self, channels: int, kernel_size: int = 3):
        super().__init__()
        self.pad_left = kernel_size - 1
        self.conv = nn.Conv1d(
            channels, channels, kernel_size, padding=0)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: [B, T, C] -> conv over time
        xt = x.transpose(1, 2)  # [B, C, T]
        xt = torch.cat(
            [xt[:, :, :1].expand(-1, -1, self.pad_left), xt], dim=2)
        xt = self.conv(xt)
        return xt.transpose(1, 2)


class TransformerBlock(nn.Module):
    def __init__(self, d_model: int, n_heads: int, d_ff: int,
                 dropout: float):
        super().__init__()
        self.ln1 = nn.LayerNorm(d_model)
        self.attn = CausalMultiHeadAttention(d_model, n_heads, dropout)
        self.ln2 = nn.LayerNorm(d_model)
        self.ff = nn.Sequential(
            nn.Linear(d_model, d_ff), nn.GELU(), nn.Dropout(dropout),
            nn.Linear(d_ff, d_model), nn.Dropout(dropout),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x + self.attn(self.ln1(x))
        x = x + self.ff(self.ln2(x))
        return x


class CausalDecisionTransformer(nn.Module):
    def __init__(self, n_features: int, n_ctx: int = 0,
                 n_strategies: int = 16, d_model: int = 64,
                 n_heads: int = 4, n_layers: int = 3, d_ff: int = 128,
                 dropout: float = 0.1):
        super().__init__()
        self.n_features = n_features
        self.n_ctx = n_ctx
        self.n_strategies = n_strategies

        self.input_proj = nn.Sequential(
            nn.Linear(n_features, d_model),
            nn.GELU(),
            CausalConv1d(d_model, kernel_size=3),
        )
        self.strategy_emb = nn.Embedding(n_strategies, d_model)
        self.side_emb = nn.Embedding(2, d_model)
        if n_ctx > 0:
            self.ctx_proj = nn.Sequential(
                nn.Linear(n_ctx, d_model), nn.GELU())
        else:
            self.ctx_proj = None

        self.blocks = nn.ModuleList([
            TransformerBlock(d_model, n_heads, d_ff, dropout)
            for _ in range(n_layers)
        ])
        self.ln_final = nn.LayerNorm(d_model)

        self.cls_head = nn.Linear(d_model, 1)
        self.reg_head = nn.Linear(d_model, 2)  # mu, log_sigma

    def _embed_ids(self, strategy_idx, side, batch, device):
        strategy_idx = strategy_idx.to(device).clamp(0, self.n_strategies - 1)
        side_idx = (side.to(device) > 0).long()  # -1->0, +1->1
        emb = (self.strategy_emb(strategy_idx)
               + self.side_emb(side_idx))
        return emb[:, None, :].expand(batch, -1, -1)

    def forward(self, X: torch.Tensor, strategy_idx: torch.Tensor,
                side: torch.Tensor, ctx: torch.Tensor = None):
        """X: [B, T, F]; returns logits[B], mu[B], log_sigma[B]."""
        b = X.shape[0]
        h = self.input_proj(X)
        h = h + self._embed_ids(strategy_idx, side, b, X.device)
        if self.ctx_proj is not None and ctx is not None:
            # Event context conditions the final (most recent) position.
            h = h.clone()
            h[:, -1, :] = h[:, -1, :] + self.ctx_proj(ctx)
        for block in self.blocks:
            h = block(h)
        h = self.ln_final(h)
        last = h[:, -1, :]
        logits = self.cls_head(last).squeeze(-1)
        reg = self.reg_head(last)
        return logits, reg[:, 0], reg[:, 1]
