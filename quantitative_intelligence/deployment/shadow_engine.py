"""Shadow inference: record advisory decisions without order control.

Every candidate event gets a logged decision with model confidence,
uncertainty and rejection reasons. This produces the evidence trail for
later shadow reconciliation against actual outcomes.
"""

import json
from datetime import datetime, timezone
from pathlib import Path


def record_shadow_decision(event, prediction, threshold,
                           log_path, minimum_expected_return=0.0):
    """Record an advisory decision. No exchange or broker interface exists
    in this module by design."""
    probability = float(prediction["win_probability"])
    expected_return = float(prediction["mu_return"])
    uncertainty = float(prediction["sigma_return"])

    if not 0.0 <= probability <= 1.0:
        raise ValueError("Invalid probability.")
    if uncertainty < 0:
        raise ValueError("Invalid uncertainty.")

    reasons = []
    if probability < threshold:
        reasons.append("PROBABILITY_BELOW_THRESHOLD")
    if expected_return <= minimum_expected_return:
        reasons.append("EXPECTED_RETURN_TOO_LOW")

    accepted = not reasons
    record = {
        "logged_utc": datetime.now(timezone.utc).isoformat(),
        "event_id": event.get("event_id"),
        "timestamp": event.get("timestamp"),
        "symbol": event.get("symbol"),
        "timeframe": event.get("timeframe"),
        "strategy_id": event.get("strategy_id"),
        "side": event.get("side"),
        "event_bar_idx": event.get("event_bar_idx"),
        "decision": "ACCEPT" if accepted else "REJECT",
        "reasons": reasons,
        "win_probability": probability,
        "mu_return": expected_return,
        "sigma_return": uncertainty,
        "threshold": float(threshold),
        "minimum_expected_return": float(minimum_expected_return),
        "feature_version": event.get("feature_version", "1.0"),
    }

    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, default=str) + "\n")
    return record


def read_shadow_log(log_path):
    path = Path(log_path)
    if not path.exists():
        return []
    records = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records
