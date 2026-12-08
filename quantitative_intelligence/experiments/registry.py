"""Shared experiment registry: one manifest convention for both tracks.

Every research experiment gets a manifest like::

  {
    "experiment_id": "QI-0001",
    "track": "QUANTITATIVE_INTELLIGENCE",
    "code_commit": "git-commit",
    "dataset_version": "BTC-5M-001",
    "feature_version": "1.0",
    "model_version": "baseline-001",
    "random_seed": 42,
    "validation_method": "WALK_FORWARD",
    "results": {},
    "status": "RESEARCH"
  }

V4 experiments use the same structure with a different track identifier
and the mathematical status classification (see TRACK docs).
"""

import json
from datetime import datetime, timezone
from pathlib import Path

VALID_STATUS = {"RESEARCH", "VALIDATED", "SHADOW", "PRODUCTION_CANDIDATE"}

# V4-only result classifications (kept here so both tracks share schema).
V4_CLASSIFICATIONS = {
    "ANALYTICAL_PROOF",
    "NUMERICAL_VERIFICATION",
    "NUMERICAL_EVIDENCE",
    "HYPOTHESIS",
    "UNRESOLVED",
}


def create_manifest(experiment_id: str, track: str, **fields) -> dict:
    manifest = {
        "experiment_id": experiment_id,
        "track": track,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "random_seed": 42,
        "results": {},
        "status": "RESEARCH",
    }
    manifest.update(fields)
    return manifest


class ExperimentRegistry:
    """Append-only JSONL registry of experiment manifests."""

    def __init__(self, registry_path):
        self.path = Path(registry_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def register(self, manifest: dict) -> dict:
        if manifest.get("status") not in VALID_STATUS:
            raise ValueError(f"Invalid status: {manifest.get('status')}")
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(manifest, default=str) + "\n")
        return manifest

    def list(self):
        if not self.path.exists():
            return []
        out = []
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out

    def update_results(self, experiment_id: str, results: dict,
                       status: str = None):
        """Rewrite the latest manifest for experiment_id with results."""
        entries = self.list()
        target = None
        for i in range(len(entries) - 1, -1, -1):
            if entries[i].get("experiment_id") == experiment_id:
                target = i
                break
        if target is None:
            raise KeyError(f"Unknown experiment_id: {experiment_id}")
        entries[target].setdefault("results", {}).update(results)
        if status:
            entries[target]["status"] = status
        entries[target]["updated_utc"] = datetime.now(
            timezone.utc).isoformat()
        self.path.write_text(
            "\n".join(json.dumps(e, default=str) for e in entries) + "\n",
            encoding="utf-8")
        return entries[target]
