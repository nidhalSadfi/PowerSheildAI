import pandas as pd

from app.ai.generate_dataset import FEATURES, generate
from app.ai.inference import AnomalyModel
from app.config import get_settings


def test_dataset_generation(tmp_path):
    normal_path, labeled_path = generate(samples=500, out_dir=tmp_path)
    normal = pd.read_csv(normal_path)
    labeled = pd.read_csv(labeled_path)

    assert set(FEATURES).issubset(normal.columns)
    assert normal["label"].str.startswith("NORMAL").all()
    assert len(normal) >= 500
    expected = {"NORMAL", "NORMAL_NOISY", "EARLY_DEGRADATION", "ADVANCED_DEGRADATION",
                "UNDERVOLTAGE", "PRESSURE_LOSS", "OUTAGE"}
    assert set(labeled["label"].unique()) == expected

    normal_rows = labeled[labeled["label"] == "NORMAL"]
    assert normal_rows["bearing_vibration_mm_s"].between(1.7, 2.7).all()
    assert normal_rows["voltage_v"].between(388, 412).all()


def test_dataset_is_deterministic(tmp_path):
    a, _ = generate(samples=300, out_dir=tmp_path / "a")
    b, _ = generate(samples=300, out_dir=tmp_path / "b")
    assert pd.read_csv(a).equals(pd.read_csv(b))


def test_default_dataset_has_5000_normal_samples():
    """The committed CLI default must satisfy the >=5000 requirement."""
    import inspect

    from app.ai import generate_dataset

    sig = inspect.signature(generate_dataset.generate)
    assert sig.parameters["samples"].default >= 5000


def test_model_scores_normal_low_and_degraded_high():
    model = AnomalyModel.load(get_settings().model_dir)
    assert model is not None, "run python -m app.ai.train_isolation_forest first"
    assert model.version == "isolation-forest-v1"

    normal = pd.DataFrame([{
        "voltage_v": 400, "current_a": 41, "motor_temperature_c": 54,
        "bearing_vibration_mm_s": 2.1, "cooling_pressure_bar": 8.0}])
    degraded = pd.DataFrame([{
        "voltage_v": 400, "current_a": 43, "motor_temperature_c": 70,
        "bearing_vibration_mm_s": 5.0, "cooling_pressure_bar": 8.0}])

    n_flag, n_score = model.score_frame(normal)
    d_flag, d_score = model.score_frame(degraded)
    assert not n_flag[0]
    assert d_flag[0]
    assert 0.0 <= n_score[0] < d_score[0] <= 1.0


def test_model_unavailable_state(tmp_path, client, monkeypatch):
    assert AnomalyModel.load(tmp_path) is None

    import app.api.machines as machines_api
    monkeypatch.setattr(machines_api, "get_model", lambda: None)
    body = client.get("/api/machines/compressor-b/anomaly").json()
    assert body["model_available"] is False
    assert body["status"] == "MODEL_UNAVAILABLE"
    assert body["anomaly_score"] is None
