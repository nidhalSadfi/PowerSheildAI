import os
import tempfile

_TEST_DIR = tempfile.mkdtemp(prefix="powershield-test-")
os.environ["POWERSHIELD_DATABASE_URL"] = f"sqlite:///{_TEST_DIR}/test.db"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402
from app.services.simulator import simulator  # noqa: E402


@pytest.fixture()
def db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    seed(session)
    simulator._reset_state()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    with TestClient(app) as c:
        yield c


def run_ticks(db, scenario, n: int) -> None:
    """Step the simulator synchronously through n ticks of a scenario."""
    from app.schemas import ScenarioName

    simulator.set_scenario(ScenarioName(scenario))
    for _ in range(n):
        simulator.tick(db)
