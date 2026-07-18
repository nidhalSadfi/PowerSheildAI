"""Isolation Forest inference wrapper with an explicit model-unavailable state.

The API never returns random scores: if no trained artifact exists, callers
receive None and endpoints report MODEL_UNAVAILABLE.
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app.config import get_settings
from app.models import TelemetryReading

FEATURES = ["voltage_v", "current_a", "motor_temperature_c",
            "bearing_vibration_mm_s", "cooling_pressure_bar"]


class AnomalyModel:
    def __init__(self, model, meta: dict):
        self._model = model
        self.meta = meta
        self.version: str = meta["model_version"]
        self._median: float = meta["norm_median"]
        self._low: float = meta["norm_low"]
        self._flag_threshold: float = meta.get("flag_threshold", 0.5)

    @classmethod
    def load(cls, model_dir: Path | None = None) -> "AnomalyModel | None":
        model_dir = model_dir or get_settings().model_dir
        model_path = model_dir / "isolation_forest.joblib"
        meta_path = model_dir / "isolation_forest_meta.json"
        if not model_path.exists() or not meta_path.exists():
            return None
        return cls(joblib.load(model_path), json.loads(meta_path.read_text()))

    def _normalize(self, dfun: np.ndarray) -> np.ndarray:
        span = max(self._median - self._low, 1e-9)
        # median (typical normal) -> 0; training 0.1th percentile -> 0.5;
        # twice that distance -> 1.0
        return np.clip((self._median - dfun) / (2.0 * span), 0.0, 1.0)

    def score_frame(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        X = df[FEATURES].to_numpy()
        scores = self._normalize(self._model.decision_function(X))
        flags = (self._model.predict(X) == -1) | (scores >= self._flag_threshold)
        return flags, scores

    def score_reading(self, reading: TelemetryReading) -> tuple[bool, float]:
        df = pd.DataFrame([{f: getattr(reading, f) for f in FEATURES}]).fillna(0.0)
        flags, scores = self.score_frame(df)
        return bool(flags[0]), float(scores[0])

    def flags_for_readings(self, readings: list[TelemetryReading]) -> list[bool]:
        if not readings:
            return []
        df = pd.DataFrame([{f: getattr(r, f) for f in FEATURES} for r in readings]).fillna(0.0)
        flags, _ = self.score_frame(df)
        return [bool(f) for f in flags]


_cached: AnomalyModel | None = None
_cache_checked = False


def get_model() -> AnomalyModel | None:
    global _cached, _cache_checked
    if not _cache_checked:
        _cached = AnomalyModel.load()
        _cache_checked = True
    return _cached


def reset_model_cache() -> None:
    global _cached, _cache_checked
    _cached = None
    _cache_checked = False
