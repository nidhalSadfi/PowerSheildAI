"""End-to-end demo narrative:

NORMAL -> EARLY_BEARING_DEGRADATION -> anomaly -> reduced health
-> UNDERVOLTAGE -> OUTAGE -> POWER_RESTORED -> GENERATOR_MODE -> recovery plan.

The final plan must NOT select Compressor B for immediate restart.
"""
from tests.conftest import run_ticks


def test_full_demo_scenario(db, client):
    # 1-2. normal operation
    run_ticks(db, "NORMAL", 30)
    health0 = client.get("/api/machines/compressor-b/health").json()
    assert health0["status"] == "HEALTHY"
    baseline = health0["score"]

    # 3-4. bearing degradation develops; Isolation Forest notices
    run_ticks(db, "EARLY_BEARING_DEGRADATION", 80)
    anomaly = client.get("/api/machines/compressor-b/anomaly").json()
    assert anomaly["status"] == "OK"
    assert anomaly["is_anomaly"] is True
    assert anomaly["anomaly_score"] > 0.3
    assert anomaly["model_version"] == "isolation-forest-v1"

    trends = client.get("/api/machines/compressor-b/trends").json()
    assert trends["sustained_degradation"] is True

    # 5. machine health decreases
    health1 = client.get("/api/machines/compressor-b/health").json()
    assert health1["score"] < baseline - 15
    assert health1["status"] in ("MONITOR", "WARNING", "CRITICAL")

    # 6. undervoltage then outage
    run_ticks(db, "UNDERVOLTAGE", 20)
    assert client.get("/api/power/current").json()["state"] in ("VOLTAGE_SAG", "BROWNOUT")
    run_ticks(db, "OUTAGE", 10)
    assert client.get("/api/power/current").json()["state"] == "OUTAGE"

    run_ticks(db, "POWER_RESTORED", 2)
    # 7. limited generator capacity
    run_ticks(db, "GENERATOR_MODE", 5)
    assert client.get("/api/power/current").json()["state"] == "GENERATOR_MODE"

    # 8-9. recovery plan: safe machines start, Compressor B held for inspection
    plan = client.post("/api/recovery/calculate").json()
    selected_ids = [e["machine_id"] for e in plan["selected"]]
    assert "compressor-b" not in selected_ids
    assert plan["selected"][0]["machine_id"] == "emergency-systems"
    assert "cold-storage-a" in selected_ids
    assert "cold-storage-b" in selected_ids  # fed by Compressor A fallback
    assert plan["used_capacity_kw"] <= plan["generator_capacity_kw"]

    rejected = {e["machine_id"]: e for e in plan["rejected"]}
    assert "compressor-b" in rejected
    assert rejected["compressor-b"]["decision_code"] in ("INSPECTION_REQUIRED", "BLOCKED")

    risk = client.get("/api/machines/compressor-b/restart-risk").json()
    assert risk["decision_code"] == "INSPECTION_REQUIRED"

    # 10. dashboard-facing outputs: recommendation + avoided loss
    recs = client.get("/api/recommendations").json()
    assert any(r["machine_id"] == "compressor-b"
               and r["action_code"] == "SCHEDULE_BEARING_INSPECTION" for r in recs)

    impact = client.get("/api/recovery/financial-impact").json()
    assert impact["is_simulated_estimate"] is True
    assert impact["estimated_avoided_loss"] > 0
