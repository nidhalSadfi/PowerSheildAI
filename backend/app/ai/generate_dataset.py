"""Phase 5 — mock dataset generator for compressor telemetry.

Usage:
    python -m app.ai.generate_dataset [--samples 5000] [--out-dir backend/data]

Produces two CSVs (deterministic, seeded):
    compressor_normal.csv    — normal + noisy-normal samples (training data)
    compressor_labeled.csv   — all regimes with a `label` column (evaluation data)
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from app.config import get_settings

FEATURES = ["voltage_v", "current_a", "motor_temperature_c",
            "bearing_vibration_mm_s", "cooling_pressure_bar"]

SEED = 1234


def _normal(rng: np.random.Generator, n: int, noisy: bool = False) -> pd.DataFrame:
    scale = 2.0 if noisy else 1.0
    return pd.DataFrame({
        "voltage_v": rng.normal(400, 3.0 * scale, n).clip(388, 412),
        "current_a": rng.normal(41, 1.2 * scale, n).clip(37, 45),
        "motor_temperature_c": rng.normal(54, 1.6 * scale, n).clip(49, 60),
        "bearing_vibration_mm_s": rng.normal(2.15, 0.14 * scale, n).clip(1.7, 2.7),
        "cooling_pressure_bar": rng.normal(8.0, 0.08 * scale, n).clip(7.7, 8.3),
    })


def _early_degradation(rng: np.random.Generator, n: int) -> pd.DataFrame:
    df = _normal(rng, n)
    df["bearing_vibration_mm_s"] = rng.normal(4.2, 0.5, n).clip(3.0, 5.5)
    df["motor_temperature_c"] = rng.normal(66, 2.5, n).clip(60, 74)
    return df


def _advanced_degradation(rng: np.random.Generator, n: int) -> pd.DataFrame:
    df = _normal(rng, n)
    df["bearing_vibration_mm_s"] = rng.normal(7.8, 0.8, n).clip(6.0, 10.5)
    df["motor_temperature_c"] = rng.normal(86, 3.0, n).clip(78, 96)
    df["current_a"] = rng.normal(44, 1.5, n).clip(41, 49)
    return df


def _undervoltage(rng: np.random.Generator, n: int) -> pd.DataFrame:
    df = _normal(rng, n)
    df["voltage_v"] = rng.normal(315, 10, n).clip(280, 339)
    df["current_a"] = rng.normal(47, 1.5, n).clip(43, 52)
    return df


def _pressure_loss(rng: np.random.Generator, n: int) -> pd.DataFrame:
    df = _normal(rng, n)
    df["cooling_pressure_bar"] = rng.normal(5.2, 0.5, n).clip(3.5, 6.0)
    df["motor_temperature_c"] = rng.normal(62, 2.0, n).clip(57, 70)
    return df


def _outage(rng: np.random.Generator, n: int) -> pd.DataFrame:
    return pd.DataFrame({
        "voltage_v": rng.uniform(0, 5, n),
        "current_a": rng.uniform(0, 0.5, n),
        "motor_temperature_c": rng.normal(40, 4, n).clip(25, 55),
        "bearing_vibration_mm_s": rng.uniform(0, 0.2, n),
        "cooling_pressure_bar": rng.normal(7.0, 0.5, n).clip(5.5, 8.2),
    })


REGIMES = {
    "EARLY_DEGRADATION": _early_degradation,
    "ADVANCED_DEGRADATION": _advanced_degradation,
    "UNDERVOLTAGE": _undervoltage,
    "PRESSURE_LOSS": _pressure_loss,
    "OUTAGE": _outage,
}


def generate(samples: int = 5000, out_dir: Path | None = None,
             seed: int = SEED) -> tuple[Path, Path]:
    out_dir = out_dir or get_settings().dataset_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    clean = _normal(rng, samples).assign(label="NORMAL")
    noisy = _normal(rng, max(samples // 5, 200), noisy=True).assign(label="NORMAL_NOISY")
    normal_df = pd.concat([clean, noisy], ignore_index=True)

    abnormal_n = max(samples // 10, 100)
    abnormal = [fn(rng, abnormal_n).assign(label=name) for name, fn in REGIMES.items()]
    labeled_df = pd.concat([normal_df, *abnormal], ignore_index=True)

    normal_path = out_dir / "compressor_normal.csv"
    labeled_path = out_dir / "compressor_labeled.csv"
    normal_df.to_csv(normal_path, index=False)
    labeled_df.to_csv(labeled_path, index=False)
    return normal_path, labeled_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=5000)
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args()
    normal_path, labeled_path = generate(args.samples, args.out_dir)
    print(f"Wrote {normal_path}")
    print(f"Wrote {labeled_path}")


if __name__ == "__main__":
    main()
