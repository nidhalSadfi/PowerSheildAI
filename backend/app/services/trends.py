"""Phase 7 — trend detection over recent running telemetry.

A single noisy reading never sets the sustained-degradation flag: it requires
consistent anomalies over a window plus either positive slopes or an elevated
vibration moving average.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import TelemetryReading
from app.services import telemetry_store
from app.utils import as_utc, utcnow

FEATURES = ("voltage_v", "current_a", "motor_temperature_c",
            "bearing_vibration_mm_s", "cooling_pressure_bar")


@dataclass
class TrendReport:
    machine_id: str
    window_size: int
    sample_count: int
    moving_averages: dict[str, float | None]
    vibration_slope_per_s: float | None
    temperature_slope_per_s: float | None
    consecutive_anomaly_count: int
    sustained_degradation: bool
    timestamp: datetime


def _slope(readings: list[TelemetryReading], attr: str, min_points: int) -> float | None:
    pairs = [(as_utc(r.timestamp).timestamp(), getattr(r, attr))
             for r in readings if getattr(r, attr) is not None]
    if len(pairs) < min_points:
        return None
    t = np.array([p[0] for p in pairs])
    y = np.array([p[1] for p in pairs])
    if np.ptp(t) <= 0:
        return None
    return float(np.polyfit(t - t[0], y, 1)[0])


def _moving_average(readings: list[TelemetryReading], attr: str, window: int) -> float | None:
    values = [getattr(r, attr) for r in readings[-window:] if getattr(r, attr) is not None]
    if not values:
        return None
    return float(np.mean(values))


def _consecutive_anomalies(readings: list[TelemetryReading]) -> int:
    """Count trailing consecutive anomalous readings using the trained model."""
    from app.ai.inference import get_model  # local import: model is optional

    model = get_model()
    if model is None or not readings:
        return 0
    flags = model.flags_for_readings(readings)
    count = 0
    for flag in reversed(flags):
        if not flag:
            break
        count += 1
    return count


def compute_trends(db: Session, machine_id: str) -> TrendReport:
    cfg = get_settings().trends
    readings = telemetry_store.recent_running_readings(db, machine_id, cfg.window_size)

    vib_slope = _slope(readings, "bearing_vibration_mm_s", cfg.min_points_for_slope)
    temp_slope = _slope(readings, "motor_temperature_c", cfg.min_points_for_slope)
    mas = {f: _moving_average(readings, f, cfg.moving_average_window) for f in FEATURES}
    consec = _consecutive_anomalies(readings)

    rules_cfg = get_settings().rules
    slopes_rising = (vib_slope is not None and temp_slope is not None
                     and vib_slope > rules_cfg.vibration_slope_warn
                     and temp_slope > rules_cfg.temperature_slope_warn)
    vib_ma = mas.get("bearing_vibration_mm_s")
    elevated = vib_ma is not None and vib_ma > cfg.sustained_vibration_level_mm_s

    sustained = (consec >= cfg.sustained_min_consecutive_anomalies
                 and (slopes_rising or elevated))

    return TrendReport(
        machine_id=machine_id,
        window_size=cfg.window_size,
        sample_count=len(readings),
        moving_averages=mas,
        vibration_slope_per_s=vib_slope,
        temperature_slope_per_s=temp_slope,
        consecutive_anomaly_count=consec,
        sustained_degradation=sustained,
        timestamp=utcnow(),
    )
