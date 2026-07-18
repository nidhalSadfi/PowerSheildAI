"""Phase 6 — evaluate the trained Isolation Forest against the labeled dataset.

Usage:
    python -m app.ai.evaluate_isolation_forest

Reports the anomaly-flag rate and mean normalized score per regime.
These numbers describe behaviour on SYNTHETIC data only and must not be
presented as production accuracy.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from app.ai.inference import AnomalyModel
from app.config import get_settings


def evaluate(data_path: Path | None = None, model_dir: Path | None = None) -> pd.DataFrame:
    settings = get_settings()
    data_path = data_path or settings.dataset_dir / "compressor_labeled.csv"
    model = AnomalyModel.load(model_dir or settings.model_dir)
    if model is None:
        raise SystemExit("Model unavailable — run: python -m app.ai.train_isolation_forest")

    df = pd.read_csv(data_path)
    flags, scores = model.score_frame(df)
    df = df.assign(is_anomaly=flags, anomaly_score=scores)
    report = (df.groupby("label")
                .agg(rows=("label", "size"),
                     anomaly_rate=("is_anomaly", "mean"),
                     mean_score=("anomaly_score", "mean"))
                .round(3)
                .sort_values("mean_score"))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=None)
    args = parser.parse_args()
    report = evaluate(args.data)
    print(report.to_string())
    print("\nNote: synthetic-data behaviour only — not production accuracy.")


if __name__ == "__main__":
    main()
