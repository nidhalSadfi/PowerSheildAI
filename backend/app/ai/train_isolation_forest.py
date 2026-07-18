"""Phase 6 — train the Isolation Forest on NORMAL-operation data only.

Usage:
    python -m app.ai.train_isolation_forest [--data backend/data/compressor_normal.csv]

The model detects abnormal multivariable behaviour; it does not identify the
exact failure type. Trained on synthetic data — results do not represent
production performance.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.config import get_settings

FEATURES = ["voltage_v", "current_a", "motor_temperature_c",
            "bearing_vibration_mm_s", "cooling_pressure_bar"]
MODEL_VERSION = "isolation-forest-v1"
RANDOM_STATE = 42


def train(data_path: Path | None = None, model_dir: Path | None = None,
          n_estimators: int = 200) -> Path:
    settings = get_settings()
    data_path = data_path or settings.dataset_dir / "compressor_normal.csv"
    model_dir = model_dir or settings.model_dir
    model_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(data_path)
    if "label" in df.columns:
        normal_labels = df["label"].str.startswith("NORMAL")
        df = df[normal_labels]
    X = df[FEATURES].to_numpy()

    # Feature scales differ by orders of magnitude (400 V vs 2 mm/s); scaling
    # makes deviations comparable so a large vibration shift is not drowned out.
    model = Pipeline([
        ("scaler", StandardScaler()),
        ("forest", IsolationForest(
            n_estimators=n_estimators,
            max_samples=1024,
            contamination=0.01,
            random_state=RANDOM_STATE,
        )),
    ])
    model.fit(X)

    # Normalization anchors for a 0..1 score: the median decision-function
    # value of the training (normal) data maps to 0, its 0.1th percentile
    # maps to 0.5, and anything twice as far maps toward 1.
    dfun = model.decision_function(X)
    median = float(np.median(dfun))
    low = float(np.percentile(dfun, 0.1))

    # Flag threshold: calibrated just above what clean normal operation ever
    # scores, so persistent flags mean genuinely abnormal behaviour.
    span = max(median - low, 1e-9)
    norm_scores = np.clip((median - dfun) / (2.0 * span), 0.0, 1.0)
    if "label" in df.columns and (df["label"] == "NORMAL").any():
        clean_scores = norm_scores[(df["label"] == "NORMAL").to_numpy()]
    else:
        clean_scores = norm_scores
    flag_threshold = float(np.quantile(clean_scores, 0.999) + 0.03)

    model_path = model_dir / "isolation_forest.joblib"
    meta_path = model_dir / "isolation_forest_meta.json"
    joblib.dump(model, model_path)
    meta = {
        "model_version": MODEL_VERSION,
        "features": FEATURES,
        "random_state": RANDOM_STATE,
        "n_estimators": n_estimators,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "training_rows": int(len(X)),
        "training_data": str(data_path),
        "norm_median": median,
        "norm_low": low,
        "flag_threshold": flag_threshold,
        "note": "Trained on synthetic normal-operation data. "
                "Detects abnormal behaviour only; does not identify failure type. "
                "Synthetic results do not represent production performance.",
    }
    meta_path.write_text(json.dumps(meta, indent=2))
    print(f"Trained on {len(X)} normal rows -> {model_path}")
    return model_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=None)
    parser.add_argument("--model-dir", type=Path, default=None)
    parser.add_argument("--n-estimators", type=int, default=200)
    args = parser.parse_args()
    train(args.data, args.model_dir, args.n_estimators)


if __name__ == "__main__":
    main()
