from tests.conftest import run_ticks

from app.models import Machine
from app.services import generator as gen_service
from app.services.generator_rules import evaluate_generator_rules


def _gen(db):
    gen = gen_service.get_generator(db)
    db.refresh(gen)
    return gen


def test_low_fuel_rules(db, client):
    run_ticks(db, "GENERATOR_LOW_FUEL", 25)  # starts at 16 %, drains fast
    gen = _gen(db)
    codes = {r.rule_code for r in evaluate_generator_rules(gen)}
    assert "GEN_FUEL_CRITICAL" in codes or "GEN_FUEL_LOW" in codes
    rule = next(r for r in evaluate_generator_rules(gen)
                if r.rule_code.startswith("GEN_FUEL"))
    assert rule.severity in ("MEDIUM", "CRITICAL")
    assert "fuel_level_percent" in rule.values
    assert rule.explanation_code.startswith("EXPLAIN_GEN_FUEL")


def test_unstable_output_rules(db, client):
    run_ticks(db, "OUTAGE", 20)              # bring generator to RUNNING
    run_ticks(db, "GENERATOR_UNSTABLE_OUTPUT", 12)
    health = client.get("/api/power-assets/generator-main/health").json()
    codes = [r["rule_code"] for r in health["rules"]]
    assert ("GEN_OUTPUT_VOLTAGE_UNSTABLE" in codes
            or "GEN_FREQUENCY_UNSTABLE" in codes)


def test_overheating_rule(db, client):
    run_ticks(db, "OUTAGE", 20)
    run_ticks(db, "GENERATOR_OVERHEATING", 60)
    gen = _gen(db)
    assert gen.coolant_temperature_c > 95
    codes = {r.rule_code for r in evaluate_generator_rules(gen)}
    assert "GEN_COOLANT_TEMPERATURE_HIGH" in codes


def test_auto_recovery_analysis_generates_advice_only(db, client):
    """OUTAGE -> generator up -> plan + PROPOSED recommendations, and no
    machine is flipped to RUNNING as though we controlled it."""
    run_ticks(db, "NORMAL", 5)
    run_ticks(db, "OUTAGE", 25)

    assert client.get("/api/power/source").json()["active_source"] == "GENERATOR"

    plan = client.get("/api/recovery/current").json()
    assert plan is not None, "auto analysis should have produced a plan"
    assert plan["status"] == "OK"
    assert plan["used_capacity_kw"] <= plan["generator_capacity_kw"]

    recs = client.get("/api/recommendations").json()
    assert recs
    assert all(r["status"] == "PROPOSED" for r in recs)

    # decision support only: non-emergency machines are not marked RUNNING
    machines = {m["id"]: m for m in client.get("/api/machines").json()}
    assert machines["packaging-line"]["status"] != "RUNNING"
    assert machines["compressor-a"]["status"] != "RUNNING"


def test_generator_unavailable_gives_emergency_plan(db, client):
    run_ticks(db, "GENERATOR_UNAVAILABLE", 5)
    plan = client.post("/api/recovery/calculate").json()
    assert plan["status"] == "NO_BACKUP_POWER_AVAILABLE"
    assert plan["selected"] == []
    assert "GENERATOR_UNAVAILABLE" in plan["reason_codes"]
    assert plan["emergency_action_codes"] == [
        "PROTECT_PERSONNEL", "PRESERVE_MONITORING_ON_BATTERY",
        "PREPARE_PRODUCT_TRANSFER", "CONTACT_ELECTRICAL_MAINTENANCE"]

    recs = client.get("/api/recommendations").json()
    actions = {r["action_code"] for r in recs}
    assert "PROTECT_PERSONNEL" in actions
    assert all(r["severity"] == "CRITICAL" for r in recs
               if r["decision_code"] == "EMERGENCY_ACTION")


def test_low_fuel_blocks_allocation(db, client):
    run_ticks(db, "GENERATOR_LOW_FUEL", 40)  # running but fuel far below 20 %
    gen = _gen(db)
    assert gen.fuel_level_percent < 20
    if gen.status in ("RUNNING", "OVERLOADED"):
        plan = client.post("/api/recovery/calculate").json()
        assert plan["status"] == "NO_BACKUP_POWER_AVAILABLE"
        assert "FUEL_BELOW_REQUIRED" in plan["reason_codes"]


def test_capacity_still_enforced_with_generator_gates(db, client):
    run_ticks(db, "OUTAGE", 25)  # RUNNING, healthy, fuelled
    plan = client.post("/api/recovery/calculate").json()
    assert plan["status"] == "OK"
    assert plan["used_capacity_kw"] <= plan["generator_capacity_kw"] == 180.0


def test_recommendation_status_endpoint(db, client):
    run_ticks(db, "OUTAGE", 25)
    recs = client.get("/api/recommendations").json()
    rec_id = recs[0]["id"]

    updated = client.post(f"/api/recommendations/{rec_id}/status",
                          json={"status": "APPLIED_EXTERNALLY"}).json()
    assert updated["status"] == "APPLIED_EXTERNALLY"
    assert updated["acknowledged"] is True

    res = client.post(f"/api/recommendations/{rec_id}/status",
                      json={"status": "TELEPORTED"})
    assert res.status_code == 422


def test_grid_up_allocation_is_unaffected_by_standby_generator(db, client):
    """With the grid available, Calculate remains a planning exercise."""
    run_ticks(db, "NORMAL", 5)
    assert _gen(db).status == "STANDBY"
    plan = client.post("/api/recovery/calculate").json()
    assert plan["status"] == "OK"
    assert len(plan["selected"]) > 0


def test_machine_essential_flag_drives_priority(db):
    assert db.get(Machine, "emergency-systems").essential is True
    assert db.get(Machine, "packaging-line").essential is False
