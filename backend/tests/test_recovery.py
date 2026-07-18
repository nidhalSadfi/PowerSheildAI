from tests.conftest import run_ticks

from app.services.allocation import calculate_recovery_plan
from app.services.financial import compute_financial_impact
from app.services.restart_risk import RestartRisk


def _fake_risk(machine_id: str, decision: str) -> RestartRisk:
    return RestartRisk(machine_id=machine_id, risk_score=0.0, decision_code=decision,
                       reason_codes=[], required_action_code="START_NORMALLY",
                       inputs={}, timestamp=None)


def _risks(**overrides) -> dict:
    ids = ["emergency-systems", "compressor-a", "compressor-b",
           "cold-storage-a", "cold-storage-b", "packaging-line"]
    return {i: _fake_risk(i, overrides.get(i, "SAFE_TO_RESTART")) for i in ids}


def test_capacity_never_exceeded_and_emergency_first(db):
    plan = calculate_recovery_plan(db, risks=_risks(), persist=False)
    assert plan.used_capacity_kw <= plan.generator_capacity_kw == 180.0
    assert plan.selected[0].machine_id == "emergency-systems"
    assert plan.selected[0].start_order == 1


def test_unsafe_compressor_b_rejected_with_fallback_dependency(db):
    plan = calculate_recovery_plan(
        db, risks=_risks(**{"compressor-b": "INSPECTION_REQUIRED"}), persist=False)

    rejected_ids = [e.machine_id for e in plan.rejected]
    assert rejected_ids == ["compressor-b"]
    assert "SAFETY_OVERRIDES_PRIORITY" in plan.rejected[0].reason_codes

    selected_ids = [e.machine_id for e in plan.selected]
    assert selected_ids == ["emergency-systems", "compressor-a",
                            "cold-storage-a", "cold-storage-b"]
    storage_b = next(e for e in plan.selected if e.machine_id == "cold-storage-b")
    assert "DEPENDENCY_FALLBACK_ACTIVE" in storage_b.dependency_warnings
    assert "REDUCED_COOLING_CAPACITY" in storage_b.dependency_warnings

    delayed_ids = [e.machine_id for e in plan.delayed]
    assert delayed_ids == ["packaging-line"]
    assert plan.delayed[0].reason_codes == ["INSUFFICIENT_GENERATOR_CAPACITY"]
    assert plan.used_capacity_kw == 180.0
    assert plan.remaining_capacity_kw == 0.0


def test_dependency_unavailable_delays_dependent(db):
    plan = calculate_recovery_plan(
        db, risks=_risks(**{"compressor-b": "BLOCKED", "compressor-a": "BLOCKED"}),
        persist=False)
    delayed = {e.machine_id: e for e in plan.delayed}
    assert "cold-storage-a" in delayed
    assert delayed["cold-storage-a"].reason_codes == ["DEPENDENCY_UNAVAILABLE"]
    assert "cold-storage-b" in delayed


def test_recovery_endpoints_and_recommendations(db, client):
    run_ticks(db, "NORMAL", 20)
    run_ticks(db, "EARLY_BEARING_DEGRADATION", 80)
    run_ticks(db, "OUTAGE", 5)
    run_ticks(db, "GENERATOR_MODE", 5)

    plan = client.post("/api/recovery/calculate").json()
    assert plan["used_capacity_kw"] <= 180.0
    current = client.get("/api/recovery/current").json()
    assert current["timestamp"] == plan["timestamp"]

    recs = client.get("/api/recommendations").json()
    assert recs, "recommendations must be generated from the plan"
    comp_b_recs = [r for r in recs if r["machine_id"] == "compressor-b"]
    assert comp_b_recs
    assert comp_b_recs[0]["decision_code"] in ("INSPECTION_REQUIRED", "BLOCKED")

    rec_id = recs[0]["id"]
    acked = client.post(f"/api/recommendations/{rec_id}/acknowledge").json()
    assert acked["acknowledged"] is True
    remaining = client.get("/api/recommendations").json()
    assert rec_id not in [r["id"] for r in remaining]


def test_financial_impact(db):
    impact = compute_financial_impact(
        db, risks=_risks(**{"compressor-b": "INSPECTION_REQUIRED"}))
    assert impact.is_simulated_estimate is True
    assert impact.currency == "TND"
    assert impact.loss_without_powershield > impact.loss_with_powershield
    assert impact.estimated_avoided_loss == round(
        impact.loss_without_powershield - impact.loss_with_powershield, 1)
    assert "product_loss" in impact.breakdown_without
    assert "inspection_cost" in impact.breakdown_with
    assert "SIMULATED_VALUES" in impact.assumption_codes


def test_financial_impact_zero_when_all_safe(db):
    impact = compute_financial_impact(db, risks=_risks())
    assert impact.loss_without_powershield == 0.0
    assert impact.estimated_avoided_loss == 0.0
