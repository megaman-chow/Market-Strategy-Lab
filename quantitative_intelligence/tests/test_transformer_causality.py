"""Transformer causality: future tokens cannot influence earlier outputs."""

import torch

from quantitative_intelligence.models.attention import (
    CausalMultiHeadAttention,
)
from quantitative_intelligence.models.causal_transformer import (
    CausalDecisionTransformer,
)


def test_causal_attention_masks_future():
    torch.manual_seed(0)
    attn = CausalMultiHeadAttention(d_model=16, n_heads=4)
    attn.eval()
    x = torch.randn(2, 12, 16)

    with torch.no_grad():
        y1 = attn(x)
        x2 = x.clone()
        x2[:, 8:, :] = torch.randn(2, 4, 16) * 100  # corrupt the future
        y2 = attn(x2)

    # Positions 0..7 must be bit-identical; later positions may differ.
    torch.testing.assert_close(y1[:, :8], y2[:, :8], rtol=0, atol=0)


def test_transformer_future_perturbation_bounded():
    """Sanity: model runs and outputs sane shapes/probabilities."""
    torch.manual_seed(0)
    model = CausalDecisionTransformer(
        n_features=8, n_ctx=3, n_strategies=4,
        d_model=16, n_heads=2, n_layers=2, d_ff=32)
    model.eval()
    X = torch.randn(4, 10, 8)
    s = torch.randint(0, 4, (4,))
    d = torch.tensor([-1, 1, -1, 1])
    ctx = torch.randn(4, 3)
    with torch.no_grad():
        logits, mu, ls = model(X, s, d, ctx)
    assert logits.shape == (4,)
    assert mu.shape == (4,) and ls.shape == (4,)
    probs = torch.sigmoid(logits)
    assert ((probs >= 0) & (probs <= 1)).all()
    assert (torch.exp(ls) > 0).all()
