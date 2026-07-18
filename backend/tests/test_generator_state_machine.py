from tests.conftest import run_ticks

from app.config import get_settings
from app.services import generator as gen_service

# tick = 2 s simulated. Defaults: start 12 s (6 ticks), stabilize 10 s
# (5 ticks), transfer 4 s (2 ticks), grid-stable 10 s (5 ticks), cooldown 20 s.


def _gen(db):
    gen = gen_service.get_generator(db)
    db.refresh(gen)
    return gen


def test_startup_sequence_reaches_running_and_source_generator(db, client):
    run_ticks(db, "NORMAL", 2)
    run_ticks(db, "OUTAGE", 3)          # 6 s: STARTING
    assert _gen(db).status == "STARTING"

    run_ticks(db, "OUTAGE", 5)          # 16 s: past start delay -> STABILIZING
    assert _gen(db).status == "STABILIZING"

    run_ticks(db, "OUTAGE", 10)         # well past stabilization -> RUNNING
    gen = _gen(db)
    assert gen.status == "RUNNING"
    assert gen.last_started_at is not None

    source = client.get("/api/power/source").json()
    assert source["active_source"] == "GENERATOR"
    assert source["generator_state"] == "RUNNING"

    # supplying the bus -> emergency systems powered, GENERATOR_MODE event
    assert client.get("/api/power/current").json()["state"] == "GENERATOR_MODE"


def test_outage_shortly_after_start_is_still_outage(db, client):
    """Startup delay means the first ticks of an outage have no backup yet."""
    run_ticks(db, "OUTAGE", 5)
    assert _gen(db).status in ("STARTING", "STABILIZING")
    assert client.get("/api/power/current").json()["state"] == "OUTAGE"
    assert client.get("/api/power/source").json()["active_source"] == "NONE"


def test_startup_failure(db, client):
    run_ticks(db, "GENERATOR_START_FAILURE", 10)
    gen = _gen(db)
    assert gen.status == "FAULT"
    assert gen.last_failure_code == "STARTUP_FAILURE"

    health = client.get("/api/power-assets/generator-main/health").json()
    codes = [r["rule_code"] for r in health["rules"]]
    assert "GEN_STARTUP_FAILURE" in codes
    assert client.get("/api/power/source").json()["active_source"] == "NONE"


def test_generator_unavailable_state(db, client):
    run_ticks(db, "GENERATOR_UNAVAILABLE", 3)
    gen = _gen(db)
    assert gen.status == "UNAVAILABLE"
    assert gen.available is False
    source = client.get("/api/power/source").json()
    assert source["generator_available"] is False
    assert source["active_source"] == "NONE"


def test_overload_state_and_recovery(db):
    run_ticks(db, "OUTAGE", 20)
    assert _gen(db).status == "RUNNING"
    run_ticks(db, "GENERATOR_OVERLOAD", 3)
    gen = _gen(db)
    assert gen.status == "OVERLOADED"
    assert gen.current_load_kw > gen.rated_power_kw
    run_ticks(db, "OUTAGE", 3)  # load back to normal
    assert _gen(db).status == "RUNNING"


def test_stable_grid_transfer_back_and_cooldown(db, client):
    run_ticks(db, "OUTAGE", 20)
    assert client.get("/api/power/source").json()["active_source"] == "GENERATOR"

    # a brief blip of good voltage must NOT transfer back (needs 10 s stable)
    run_ticks(db, "POWER_RESTORED", 2)
    assert client.get("/api/power/source").json()["active_source"] == "GENERATOR"

    run_ticks(db, "POWER_RESTORED", 6)  # sustained stability -> TRANSFER_TO_GRID
    source = client.get("/api/power/source").json()
    assert source["active_source"] in ("TRANSFER_TO_GRID", "GRID")

    run_ticks(db, "POWER_RESTORED", 3)
    assert client.get("/api/power/source").json()["active_source"] == "GRID"

    gen = _gen(db)
    assert gen.stopping is True and gen.status == "RUNNING"  # cooldown

    cooldown_ticks = int(get_settings().generator.cooldown_s / 2) + 2
    run_ticks(db, "POWER_RESTORED", cooldown_ticks)
    assert _gen(db).status == "STANDBY"
