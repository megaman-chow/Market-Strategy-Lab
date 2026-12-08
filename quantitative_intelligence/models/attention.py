"""Causal multi-head self-attention with Rotary Position Embeddings."""

import math

import torch
import torch.nn as nn
import torch.nn.functional as F


def apply_rope(x: torch.Tensor) -> torch.Tensor:
    """Apply rotary position embeddings.

    x: [batch, heads, sequence, head_dim] -> same shape.
    Pairs adjacent dims (0,1), (2,3), ... as rotation planes.
    """
    batch, heads, length, dim = x.shape
    if dim % 2:
        raise ValueError("RoPE requires an even head dimension.")

    positions = torch.arange(length, device=x.device, dtype=torch.float32)
    inv_freq = 1.0 / (
        10000 ** (torch.arange(0, dim, 2, device=x.device).float() / dim)
    )
    angles = torch.outer(positions, inv_freq)  # [T, dim/2]
    cos = angles.cos().repeat_interleave(2, dim=-1)  # [T, dim]
    sin = angles.sin().repeat_interleave(2, dim=-1)
    cos = cos[None, None, :, :].to(dtype=x.dtype)
    sin = sin[None, None, :, :].to(dtype=x.dtype)

    even = x[..., 0::2]
    odd = x[..., 1::2]
    out_even = even * cos[..., 0::2] - odd * sin[..., 0::2]
    out_odd = even * sin[..., 0::2] + odd * cos[..., 0::2]
    # Interleave back to original dim order.
    out = torch.stack([out_even, out_odd], dim=-1).flatten(-2)
    return out


class CausalMultiHeadAttention(nn.Module):
    """Pre-norm-ready causal MHA. Caller applies LayerNorm beforehand."""

    def __init__(self, d_model: int, n_heads: int, dropout: float = 0.0):
        super().__init__()
        if d_model % n_heads:
            raise ValueError("d_model must be divisible by n_heads")
        self.n_heads = n_heads
        self.head_dim = d_model // n_heads
        self.qkv = nn.Linear(d_model, 3 * d_model, bias=False)
        self.out_proj = nn.Linear(d_model, d_model, bias=False)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b, t, d = x.shape
        qkv = self.qkv(x).chunk(3, dim=-1)
        q, k, v = (t_.view(b, t, self.n_heads, self.head_dim)
                   .transpose(1, 2) for t_ in qkv)

        q = apply_rope(q)
        k = apply_rope(k)

        # Causal mask: position i attends only to j <= i.
        mask = torch.triu(
            torch.ones(t, t, device=x.device, dtype=torch.bool), diagonal=1)
        attn = torch.matmul(q, k.transpose(-1, -2)) / math.sqrt(self.head_dim)
        attn = attn.masked_fill(mask, float("-inf"))
        attn = F.softmax(attn, dim=-1)
        attn = self.dropout(attn)

        y = torch.matmul(attn, v)  # [b, heads, t, head_dim]
        y = y.transpose(1, 2).contiguous().view(b, t, d)
        return self.out_proj(y)
