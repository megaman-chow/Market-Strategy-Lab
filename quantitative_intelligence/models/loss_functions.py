"""Decision losses: TP classification + probabilistic return regression."""

import torch
import torch.nn.functional as F


def gaussian_nll(mu: torch.Tensor, log_sigma: torch.Tensor,
                 target: torch.Tensor) -> torch.Tensor:
    """Gaussian negative log-likelihood up to the constant term.

    NLL = log_sigma + 0.5 * ((y - mu) / sigma)^2  (const dropped)
    """
    sigma = torch.exp(log_sigma.clamp(max=5.0))
    z = (target - mu) / sigma
    return (log_sigma + 0.5 * z * z).mean()


def decision_loss(logits: torch.Tensor,
                  mu: torch.Tensor,
                  log_sigma: torch.Tensor,
                  y_tp: torch.Tensor,
                  y_return: torch.Tensor,
                  cls_weight: float = 1.0,
                  return_weight: float = 0.5) -> dict:
    """Combined loss for the dual-head decision model.

    logits:   [B] raw classification scores for P(TP first)
    mu:       [B] predicted net return in R
    log_sigma:[B] log of predicted return uncertainty
    y_tp:     [B] binary TP-first labels
    y_return: [B] realized net return in R
    """
    cls = F.binary_cross_entropy_with_logits(logits, y_tp)
    reg = gaussian_nll(mu, log_sigma, y_return)
    total = cls_weight * cls + return_weight * reg
    return {
        "loss": total,
        "cls_loss": cls.detach(),
        "reg_loss": reg.detach(),
    }
