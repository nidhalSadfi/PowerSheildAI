from app.config import get_settings
from app.models import TelemetryReading
from app.services.rules import TrendInputs, evaluate_rules
from app.utils import utcnow

TH = get_settings().rules


def reading(**kwargs) -> TelemetryReading:
    defaults = dict(machine_id="compressor-b", timestamp=utcnow().replace(tzinfo=None),
                    voltage_v=400.0, current_a=41.0, motor_temperature_c=54.0,
                    bearing_vibration_mm_s=2.1, cooling_pressure_bar=8.0)
    defaults.update(kwargs)
    return TelemetryReading(**defaults)


def codes(r, trend=None):
    return {res.rule_code for res in evaluate_rules(r, TH, trend)}


def test_normal_reading_triggers_nothing():
    assert codes(reading()) == set()


def test_outage():
    results = evaluate_rules(reading(voltage_v=2.0, current_a=0.0), TH)
    assert results[0].rule_code == "OUTAGE_DETECTED"
    assert results[0].severity == "CRITICAL"
    assert results[0].explanation_code == "EXPLAIN_OUTAGE"
    assert results[0].values["voltage_v"] == 2.0


def test_undervoltage_band():
    assert "UNDERVOLTAGE" in codes(reading(voltage_v=320.0))
    assert "UNDERVOLTAGE" not in codes(reading(voltage_v=345.0))
    assert "UNDERVOLTAGE" not in codes(reading(voltage_v=5.0))  # that's an outage


def test_critical_temperature_and_vibration():
    assert "CRITICAL_TEMPERATURE" in codes(reading(motor_temperature_c=90.0))
    assert "CRITICAL_VIBRATION" in codes(reading(bearing_vibration_mm_s=7.5))


def test_pressure_loss():
    assert "PRESSURE_LOSS" in codes(reading(cooling_pressure_bar=5.0))
    assert "PRESSURE_LOSS" not in codes(reading(cooling_pressure_bar=6.5))


def test_bearing_degradation_needs_both_slopes():
    both = TrendInputs(vibration_slope_per_s=0.01, temperature_slope_per_s=0.02)
    only_vib = TrendInputs(vibration_slope_per_s=0.01, temperature_slope_per_s=0.0)
    assert "SUSPECTED_BEARING_DEGRADATION" in codes(reading(), both)
    assert "SUSPECTED_BEARING_DEGRADATION" not in codes(reading(), only_vib)
    assert "SUSPECTED_BEARING_DEGRADATION" not in codes(reading())


def test_electrical_stress():
    assert "ELECTRICAL_STRESS" in codes(reading(voltage_v=320.0, current_a=48.0))
    assert "ELECTRICAL_STRESS" not in codes(reading(voltage_v=400.0, current_a=48.0))


def test_none_features_skip_rules():
    r = reading(motor_temperature_c=None, bearing_vibration_mm_s=None,
                cooling_pressure_bar=None)
    assert codes(r) == set()
