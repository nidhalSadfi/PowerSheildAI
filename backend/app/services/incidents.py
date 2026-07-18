"""AI incident engine — automated root-cause analysis, failure forecasting and
autonomous (simulated) actions.

This is decision support portrayed as an autonomous operator: in the simulation
the engine *acts* (isolates a failed machine, sheds load to protect the
generator) and always records why, from real sensor evidence + trends + the
Isolation-Forest anomaly score. No LLM, no hard-coded outcomes — every incident
is derived from computed values.

Three scenario families:
  POWER_OUTAGE          grid lost -> generator fallback; classify grid-loss vs
                        machine-induced, record the ATS/auto-start action.
  MACHINE_FAILURE       a running machine crosses a hard limit; diagnose the
                        dominant cause (over-temperature / over-cooling /
                        bearing vibration / pressure loss / electrical) and
                        autonomously isolate it.
  DEGRADATION_FORECAST  predict where/why/when a machine fails, the estimated
                        cost, and the priority action (keep / inspect / stop).
"""
from __future__ import annotations

from sqlalchemy import select

from app.config import get_settings
from app.models import Incident, Machine, PowerAsset
from app.services import generator as gen_service
from app.services import power_source, telemetry_store
from app.services.health import compute_machine_health
from app.services.restart_risk import assess_restart_risk
from app.services.trends import compute_trends
from app.utils import utcnow

PREVENTION = {
    "OVERTEMPERATURE": ["IMPROVE_MOTOR_COOLING", "SCHEDULE_BEARING_INSPECTION", "REDUCE_DUTY_CYCLE"],
    "OVERCOOLING": ["CHECK_THERMOSTAT_CALIBRATION", "VERIFY_REFRIGERANT_CHARGE"],
    "BEARING_VIBRATION": ["REPLACE_BEARING", "BALANCE_ROTOR", "CONTINUOUS_VIBRATION_MONITORING"],
    "PRESSURE_LOSS": ["INSPECT_REFRIGERANT_LEAK", "CHECK_COMPRESSOR_SEALS"],
    "ELECTRICAL_UNDERVOLTAGE": ["INSTALL_VOLTAGE_PROTECTION", "VERIFY_SUPPLY_STABILITY"],
}
CAUSE_TEXT = {
    "OVERTEMPERATURE": "motor temperature exceeded the critical limit",
    "OVERCOOLING": "motor temperature fell abnormally low (over-cooling / sensor fault)",
    "BEARING_VIBRATION": "bearing vibration exceeded the critical limit",
    "PRESSURE_LOSS": "cooling pressure dropped below the safe minimum",
    "ELECTRICAL_UNDERVOLTAGE": "supply voltage sagged into the undervoltage band",
}


def _ai_info():
    """Name + version of the AI model powering the analysis."""
    try:
        from app.ai.inference import get_model
        m = get_model()
        return "Isolation Forest (unsupervised, scikit-learn)", (m.version if m else "unavailable")
    except Exception:
        return "Isolation Forest (unsupervised, scikit-learn)", "unavailable"


def _ai_confidence(trend, anomaly: float) -> int:
    """Heuristic AI confidence (%) from how much evidence supports the prediction."""
    c = 55 + min(30, trend.consecutive_anomaly_count * 5)
    if trend.sustained_degradation:
        c += 8
    c += min(7, int(anomaly * 20))
    return max(50, min(96, c))


def _failure_mode(where: str, why: list) -> str:
    if "RISING_VIBRATION" in why:
        return "Progressive bearing degradation"
    if "RISING_TEMPERATURE" in why:
        return "Motor thermal stress"
    if "ABNORMAL_MULTIVARIATE_PATTERN" in why:
        return "Abnormal multivariable pattern"
    return "Nominal — no failure trend"


# --------------------------------------------------------------------------- io
def _open(db, factory_id, itype, machine_id=None):
    q = select(Incident).where(Incident.factory_id == factory_id,
                               Incident.incident_type == itype,
                               Incident.status == "OPEN")
    if machine_id is not None:
        q = q.where(Incident.machine_id == machine_id)
    return db.execute(q).scalars().first()


def _record(db, factory_id, itype, *, machine_id=None, severity="WARNING", title="",
            root_cause=None, summary="", evidence=None, prediction=None,
            actions=None, prevention=None) -> Incident:
    inc = Incident(
        factory_id=factory_id, incident_type=itype, machine_id=machine_id,
        severity=severity, status="OPEN", title=title, root_cause_code=root_cause,
        summary=summary, evidence=evidence or {}, prediction=prediction,
        actions=actions or [], prevention=prevention or [], created_at=utcnow(),
    )
    db.add(inc)
    db.flush()
    if inc.severity in ("WARNING", "CRITICAL") and get_settings().alert_email_enabled:
        from app.services import mailer
        mailer.send_alert_async(
            "[PowerShield] %s: %s" % (inc.severity, inc.title),
            "%s\n\nType: %s\nMachine: %s\nRoot cause: %s\nActions: %s" % (
                inc.summary, inc.incident_type, inc.machine_id or "factory-wide",
                inc.root_cause_code or "-",
                ", ".join(a.get("code", "") for a in (inc.actions or [])) or "none"))
    return inc


# ------------------------------------------------------------------- diagnosis
def diagnose_failure(reading, trend):
    """Rank hard-limit breaches by how far past threshold they are."""
    th = get_settings().rules
    ev, causes = {}, []
    if reading.motor_temperature_c is not None:
        ev["motor_temperature_c"] = round(reading.motor_temperature_c, 1)
        if reading.motor_temperature_c >= th.critical_temperature_c:
            causes.append(("OVERTEMPERATURE", reading.motor_temperature_c - th.critical_temperature_c))
        elif reading.motor_temperature_c < 5.0:
            causes.append(("OVERCOOLING", 5.0 - reading.motor_temperature_c))
    if reading.bearing_vibration_mm_s is not None:
        ev["bearing_vibration_mm_s"] = round(reading.bearing_vibration_mm_s, 2)
        if reading.bearing_vibration_mm_s >= th.critical_vibration_mm_s:
            causes.append(("BEARING_VIBRATION", reading.bearing_vibration_mm_s - th.critical_vibration_mm_s))
    if reading.cooling_pressure_bar is not None:
        ev["cooling_pressure_bar"] = round(reading.cooling_pressure_bar, 2)
        if reading.cooling_pressure_bar < th.low_pressure_bar:
            causes.append(("PRESSURE_LOSS", th.low_pressure_bar - reading.cooling_pressure_bar))
    if reading.voltage_v is not None and 0 < reading.voltage_v < th.undervoltage_v:
        causes.append(("ELECTRICAL_UNDERVOLTAGE", th.undervoltage_v - reading.voltage_v))
    ev["vibration_slope_per_s"] = trend.vibration_slope_per_s
    ev["temperature_slope_per_s"] = trend.temperature_slope_per_s
    ev["sustained_degradation"] = trend.sustained_degradation
    if not causes:
        return None
    causes.sort(key=lambda c: c[1], reverse=True)
    return causes[0][0], [c[0] for c in causes], ev


def _is_hard_failure(reading):
    th = get_settings().rules
    if reading is None:
        return False
    t = reading.motor_temperature_c
    v = reading.bearing_vibration_mm_s
    return (t is not None and t >= th.critical_temperature_c) or \
           (v is not None and v >= th.critical_vibration_mm_s)


# ------------------------------------------------------------ scenario handlers
def _machine_failures(db, factory_id, sim):
    cfg = get_settings()
    machines = db.execute(select(Machine).where(Machine.machine_type == "compressor")).scalars()
    for m in machines:
        if m.status != "RUNNING":
            continue
        running = telemetry_store.recent_running_readings(db, m.id, 3)
        last = running[-1] if running else None
        if not _is_hard_failure(last):
            continue
        if _open(db, factory_id, "MACHINE_FAILURE", m.id):
            continue
        trend = compute_trends(db, m.id)
        diag = diagnose_failure(last, trend)
        if diag is None:
            continue
        root, all_causes, ev = diag
        combined = len(all_causes) >= 2
        summary = ("PowerShield AI detected a failure — " +
                   ("total failure suspected — " if combined else "") +
                   "AI diagnosed the dominant cause on %s: %s (%s)." % (
                       m.name, CAUSE_TEXT.get(root, root), ", ".join(all_causes)))
        actions = []
        if cfg.autonomous_actions:
            sim.locked_out.add(m.id)
            m.status = "OFFLINE"
            m.maintenance_state = "INSPECTION"
            actions.append({"code": "AUTO_ISOLATE_MACHINE", "machine_id": m.id,
                            "detail": "AI isolated the machine and flagged it for inspection."})
        prevention = PREVENTION.get(root, ["SCHEDULE_INSPECTION"])
        _record(db, factory_id, "MACHINE_FAILURE", machine_id=m.id, severity="CRITICAL",
                title="Machine failure: %s" % m.name, root_cause=root, summary=summary,
                evidence=ev, actions=actions, prevention=prevention)


def _power_outage(db, factory_id, sim, grid_ok, gen):
    if grid_ok:
        return
    if _open(db, factory_id, "POWER_OUTAGE"):
        return
    machine_fault = _open(db, factory_id, "MACHINE_FAILURE")
    if machine_fault is not None:
        root = "MACHINE_INDUCED_SUSPECTED"
        summary = ("PowerShield AI classified this as machine-induced-suspected: the utility grid "
                   "was lost while %s was in a failure state — a machine "
                   "fault may have contributed; verify the protection trip." % machine_fault.machine_id)
        prevention = ["CORRELATE_TRIP_LOGS", "ISOLATE_FAULTY_FEEDER", "INSTALL_UPS_BRIDGING"]
    else:
        root = "GRID_LOSS"
        summary = ("PowerShield AI classified this as a sudden utility grid loss (external). The AI "
                   "found no preceding machine fault "
                   "detected — treated as an upstream supply outage.")
        prevention = ["INSTALL_UPS_BRIDGING", "VERIFY_ATS_TRANSFER", "GENERATOR_FUEL_RESERVE_CHECK"]
    actions = []
    if gen is not None and (gen.status in ("STARTING", "STABILIZING") or gen_service.is_supplying(gen)):
        actions.append({"code": "AUTO_GENERATOR_START",
                        "detail": "ATS auto-started the backup generator (fallback to generator power)."})
    _record(db, factory_id, "POWER_OUTAGE", severity="CRITICAL",
            title="Power outage — generator fallback", root_cause=root, summary=summary,
            evidence={"bus_source": power_source.get_status_row(db).active_source},
            actions=actions, prevention=prevention)


def _low_fuel(db, factory_id, sim, gen):
    cfg = get_settings()
    if gen is None or not gen_service.is_supplying(gen):
        return
    if (gen.fuel_level_percent or 100.0) >= cfg.generator.fuel_critical_pct:
        return
    if _open(db, factory_id, "GENERATOR_LOW_FUEL"):
        return
    actions = []
    if cfg.autonomous_actions:
        running = list(db.execute(
            select(Machine).where(Machine.status == "RUNNING",
                                  Machine.machine_type != "emergency")).scalars())
        running.sort(key=lambda m: m.priority)   # lowest priority first
        if running:
            victim = running[0]
            sim.locked_out.add(victim.id)
            victim.status = "OFFLINE"
            actions.append({"code": "AUTO_LOAD_SHED", "machine_id": victim.id,
                            "detail": "AI shed %s (priority %d) to extend generator runtime."
                                      % (victim.name, victim.priority)})
    _record(db, factory_id, "GENERATOR_LOW_FUEL", severity="CRITICAL",
            title="Generator fuel critical", root_cause="LOW_FUEL",
            summary="Generator fuel below the critical threshold on backup power.",
            evidence={"fuel_level_percent": round(gen.fuel_level_percent or 0.0, 1)},
            actions=actions, prevention=["REFUEL_GENERATOR", "SHED_NONESSENTIAL_LOAD",
                                         "PRIORITISE_CRITICAL_COLD_STORAGE"])


# ----------------------------------------------------------------- degradation
def forecast(db, machine_id, sim=None) -> Incident:
    """Scenario 3 — predict where/why/when a machine fails, cost and priority."""
    cfg = get_settings()
    th = cfg.rules
    m = db.get(Machine, machine_id)
    health = compute_machine_health(db, machine_id)
    trend = compute_trends(db, machine_id)
    risk = assess_restart_risk(db, machine_id, health)
    latest = telemetry_store.latest_reading(db, machine_id)

    why = []
    if trend.vibration_slope_per_s and trend.vibration_slope_per_s > th.vibration_slope_warn:
        why.append("RISING_VIBRATION")
    if trend.temperature_slope_per_s and trend.temperature_slope_per_s > th.temperature_slope_warn:
        why.append("RISING_TEMPERATURE")
    if risk.inputs.get("anomaly_score", 0.0) > 0.3:
        why.append("ABNORMAL_MULTIVARIATE_PATTERN")
    if not why:
        why = ["NOMINAL"]

    # time-to-critical from linear slope extrapolation (simulated seconds)
    etas = []
    if latest is not None:
        cv, ct = latest.bearing_vibration_mm_s, latest.motor_temperature_c
        if cv is not None and trend.vibration_slope_per_s and trend.vibration_slope_per_s > 1e-6 \
                and cv < th.critical_vibration_mm_s:
            etas.append((th.critical_vibration_mm_s - cv) / trend.vibration_slope_per_s)
        if ct is not None and trend.temperature_slope_per_s and trend.temperature_slope_per_s > 1e-6 \
                and ct < th.critical_temperature_c:
            etas.append((th.critical_temperature_c - ct) / trend.temperature_slope_per_s)
    eta_s = min(etas) if etas else None

    action = {"SAFE_TO_RESTART": "KEEP_RUNNING_MONITOR",
              "RESTART_WITH_MONITORING": "KEEP_RUNNING_MONITOR",
              "INSPECTION_REQUIRED": "SCHEDULE_INSPECTION",
              "BLOCKED": "STOP_NOW"}.get(risk.decision_code, "MONITOR")
    priority = "HIGH" if health.score < 45 else ("MEDIUM" if health.score < 75 else "LOW")
    fin = cfg.financial
    ai_name, ai_ver = _ai_info()
    prediction = {
        "ai_engine": "PowerShield AI",
        "ai_model": ai_name,
        "ai_model_version": ai_ver,
        "ai_method": "Isolation Forest anomaly detection fused with predictive trend extrapolation",
        "ai_confidence_pct": _ai_confidence(trend, risk.inputs.get("anomaly_score", 0.0)),
        "ai_anomaly_score": round(risk.inputs.get("anomaly_score", 0.0), 3),
        "predicted_failure_mode": _failure_mode(health.limiting_component or "BEARING", why),
        "where": health.limiting_component or "BEARING",
        "why": why,
        "eta_sim_seconds": None if eta_s is None else round(eta_s, 1),
        "eta_human": _human_eta(eta_s),
        "current_health": health.score,
        "bearing_health": round(risk.inputs.get("bearing_health", 0.0), 1),
        "anomaly_score": round(risk.inputs.get("anomaly_score", 0.0), 3),
        "risk_decision": risk.decision_code,
        "recommended_action": action,
        "priority": priority,
        "estimated_cost_if_run_to_failure_tnd": fin.catastrophic_repair_cost_tnd
            + fin.product_value_cold_storage_tnd * fin.spoilage_fraction_without,
        "estimated_cost_if_inspected_now_tnd": fin.planned_repair_cost_tnd + fin.inspection_cost_tnd,
    }
    actions = []
    if action == "STOP_NOW" and cfg.autonomous_actions and sim is not None:
        sim.locked_out.add(machine_id)
        if m is not None:
            m.status = "OFFLINE"
            m.maintenance_state = "INSPECTION"
        actions.append({"code": "AUTO_ISOLATE_MACHINE", "machine_id": machine_id,
                        "detail": "AI stopped the machine pre-emptively (predicted imminent failure)."})
    summary = ("PowerShield AI forecast — the AI predicts %s degradation of %s driven by "
               "%s. AI-recommended action: %s (priority %s). Method: Isolation Forest anomaly "
               "detection + predictive trend analytics."
               % (health.status, m.name if m else machine_id,
                  ", ".join(why), action, priority))
    existing = _open(db, factory_id_of(m), "DEGRADATION_FORECAST", machine_id)
    if existing is not None:                       # keep one live forecast per machine
        existing.summary = summary
        existing.prediction = prediction
        existing.actions = existing.actions + actions
        existing.created_at = utcnow()
        db.flush()
        return existing
    return _record(db, factory_id_of(m), "DEGRADATION_FORECAST", machine_id=machine_id,
                   severity="WARNING" if priority != "HIGH" else "CRITICAL",
                   title="AI Degradation Forecast: %s" % (m.name if m else machine_id),
                   root_cause=(health.limiting_component or "BEARING"),
                   summary=summary, prediction=prediction, actions=actions,
                   prevention=PREVENTION.get("BEARING_VIBRATION"))


def factory_id_of(m) -> str:
    return m.factory_id if m is not None else "factory-1"


def _human_eta(eta_s):
    if eta_s is None:
        return "not trending toward failure"
    mins = eta_s / 60.0
    if mins < 60:
        return "~%d simulated minutes" % round(mins)
    return "~%.1f simulated hours" % (mins / 60.0)


# ------------------------------------------------------------------- entrypoint
def evaluate(db, factory_id, sim, grid_ok: bool, gen: PowerAsset | None) -> None:
    """Called once per simulator tick (guarded by the caller)."""
    _machine_failures(db, factory_id, sim)
    _power_outage(db, factory_id, sim, grid_ok, gen)
    _low_fuel(db, factory_id, sim, gen)
    # auto-forecast the degradation target as it crosses meaningful levels
    tgt = getattr(sim, "degradation_target", "compressor-b")
    if sim.scenario.value in ("EARLY_BEARING_DEGRADATION", "ADVANCED_BEARING_DEGRADATION") \
            and sim.degradation_level >= 0.3 and sim.scenario_tick_count % 5 == 0:
        try:
            forecast(db, tgt, sim)
        except Exception:
            pass
